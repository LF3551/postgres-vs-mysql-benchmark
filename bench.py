#!/usr/bin/env python3
"""load | analytics | oltp | memory  - one database at a time, rounds alternate. Results go to results/*.json"""
import hashlib, json, os, re, statistics as st, subprocess, sys, time
os.chdir(os.path.dirname(os.path.abspath(__file__))); os.makedirs("results", exist_ok=True)
DBS = ["postgres", "mysql"]
SB = {"postgres": "--db-driver=pgsql --pgsql-host=postgres --pgsql-user=bench --pgsql-password=bench --pgsql-db=bench",
      "mysql": "--db-driver=mysql --mysql-host=mysql --mysql-user=bench --mysql-password=bench --mysql-db=bench"}
CLI = {"postgres": "PGPASSWORD=bench psql -h postgres -U bench -d bench -v ON_ERROR_STOP=1 -qAt -F '|'",
       "mysql": "mariadb --skip-ssl -h mysql -uroot -pbench bench -N -B"}

def sh(cmd, **k): return subprocess.run(cmd, shell=True, capture_output=True, text=True, **k)
def client(cmd, inp=None):
    r = sh(f"docker compose exec -T client sh -c {json.dumps(cmd).replace('$', chr(92) + '$')}", input=inp)
    if r.returncode: sys.exit(f"FAILED {cmd}\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    return r.stdout
def only(db):
    sh("docker compose stop " + " ".join(d for d in DBS if d != db)); sh(f"docker compose up -d {db}")
    for _ in range(90):
        if "1" in sh(f"docker compose exec -T client sh -c \"{CLI[db]} {'-c' if db == 'postgres' else '-e'} 'SELECT 1'\"").stdout: time.sleep(3); return
        time.sleep(2)
    sys.exit(db + " did not start")

Q = {  # name: (postgres, mysql)
  "Revenue per month": ["SELECT {m} AS m, count(*), sum(amount) FROM orders GROUP BY 1 ORDER BY 1"] ,
  "Join: revenue per country, one year": ["SELECT c.country, o.status, count(*), sum(o.amount) FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.created_at >= '2024-01-01' AND o.created_at < '2025-01-01' GROUP BY 1, 2 ORDER BY 1, 2"],
  "Top 10 customers by revenue": ["SELECT customer_id, sum(amount) AS s FROM orders GROUP BY 1 ORDER BY s DESC, customer_id LIMIT 10"],
  "Last order of every customer": ["SELECT status, count(*), sum(amount) FROM (SELECT status, amount, row_number() OVER (PARTITION BY customer_id ORDER BY created_at DESC, id DESC) AS n FROM orders) t WHERE n = 1 GROUP BY 1 ORDER BY 1"],
  "Orders above the customer's average": ["SELECT count(*) FROM orders o JOIN (SELECT customer_id, avg(amount) AS a FROM orders GROUP BY 1) x ON x.customer_id = o.customer_id WHERE o.amount > x.a"],
}
MONTH = {"postgres": "to_char(created_at, 'YYYY-MM')", "mysql": "DATE_FORMAT(created_at, '%Y-%m')"}

def load():
    for db in DBS:
        only(db); t = time.time()
        print(db, client(f"{CLI[db]} < /work/schema.{db}.sql")[-200:], f"load {time.time() - t:.0f}s", flush=True)
        size = {"postgres": "SELECT pg_table_size('orders')/1048576, pg_indexes_size('orders')/1048576",
                "mysql": "SELECT data_length DIV 1048576, index_length DIV 1048576 FROM information_schema.tables WHERE table_name = 'orders'"}[db]
        print(db, "orders MB table|indexes", client(CLI[db], size + ";").strip(), flush=True)

def timed(db, sql, pre=""):
    if db == "postgres":
        o = client(CLI[db], f"{pre}\n\\timing on\n{sql};\n"); ms = float(re.findall(r"Time: ([\d.]+) ms", o)[-1]); rows = re.sub(r"Time:.*", "", o)
    else:
        o = client(CLI[db], f"{pre}\nSET @t = NOW(6);\n{sql};\nSELECT CONCAT('Time: ', TIMESTAMPDIFF(MICROSECOND, @t, NOW(6)) / 1000);\n")
        ms = float(re.findall(r"Time: ([\d.]+)", o)[-1]); rows = re.sub(r"Time:.*", "", o)
    return ms, hashlib.md5(re.sub(r"[|\t ]+", ",", rows.strip()).encode()).hexdigest()[:8]

HYPER = "SET SESSION optimizer_switch='hypergraph_optimizer=on';"
MODES = {"postgres": [("postgres", ""), ("postgres, no parallel", "SET max_parallel_workers_per_gather = 0;")],
         "mysql": [("mysql", ""), ("mysql, hypergraph optimizer", HYPER)]}
def analytics(rounds=3):
    ms, ans = {}, {}
    for i in range(rounds):
        for db in (DBS if i % 2 == 0 else DBS[::-1]):
            only(db); client(f"{CLI[db]} >/dev/null", "SELECT count(note), max(amount) FROM orders; SELECT count(email) FROM customers;")
            for n, (sql,) in Q.items():
                for label, pre in MODES[db]:
                    r = [timed(db, sql.replace("{m}", MONTH[db]), pre) for _ in range(4)]
                    ms.setdefault(n, {}).setdefault(label, []).extend(x[0] for x in r[1:]); ans.setdefault(n, set()).update(x[1] for x in r)
    for n, r in ms.items():
        assert len(ans[n]) == 1, n
        for label, v in r.items(): print(f"{n} | {label} | median {st.median(v):.0f} ms | {min(v):.0f}-{max(v):.0f}")
    print("all answers identical"); json.dump(ms, open("results/analytics.json", "w"), indent=1)

CASES = [("pk", 1), ("pk", 32), ("pk", 128), ("pk", 512), ("range", 32), ("latest", 32), ("connect", 32), ("update", 32),
         ("insert", 1), ("insert", 32), ("checkout", 1), ("checkout", 32), ("checkout", 128), ("checkout", 512)]
def sysb(db, case, threads, secs):
    o = client(f"sysbench /work/lua/oltp.lua {SB[db]} --case={case} --threads={threads} --time={secs} --percentile=95 --rand-seed=0 run")
    tps = float(re.search(r"transactions:.*\(([\d.]+) per sec", o)[1]) if "transactions:" in o else 0
    ev = int(re.search(r"total number of events:\s+(\d+)", o)[1]); tot = float(re.search(r"total time:\s+([\d.]+)s", o)[1])
    return round(ev / tot, 1), float(re.search(r"95th percentile:\s+([\d.]+)", o)[1])
def oltp(rounds=3, secs=20, tag="oltp", cases=CASES, dbs=DBS):
    res = {}
    for i in range(rounds):
        for db in (dbs if i % 2 == 0 else dbs[::-1]):
            only(db); client(f"{CLI[db]} < /work/schema.{db}.sql"); client(f"{CLI[db]} >/dev/null", "SELECT count(note), max(amount) FROM orders; SELECT count(email) FROM customers;"); sysb(db, "latest", 32, 10); sysb(db, "pk", 32, 10)
            for case, th in cases:
                v = sysb(db, case, th, secs); res.setdefault(f"{case}/{th}", {}).setdefault(db, []).append(v)
                print(i + 1, db, case, th, v, flush=True)
            json.dump(res, open(f"results/{tag}.json", "w"), indent=1)

def binlog():
    """Writes again with MySQL's binary log switched off: how much of the gap is replication logging?"""
    os.environ["MYSQL_EXTRA"] = "--skip-log-bin"
    oltp(3, 20, "oltp-no-binlog", [("insert", 1), ("insert", 32), ("update", 32), ("checkout", 32)], ["mysql"])
    del os.environ["MYSQL_EXTRA"]

def trust():
    """New Postgres connections without password hashing: what is left is the cost of starting a process."""
    only("postgres"); hba = "/var/lib/postgresql/19/docker/pg_hba.conf"
    ex = lambda c: sh(f"docker compose exec -T postgres sh -c \"{c}\"")
    print(ex(f"cp {hba} /tmp/hba && sed -i 's/scram-sha-256/trust/' {hba} && psql -U bench -c 'SELECT pg_reload_conf()'").stdout.strip()[-12:])
    time.sleep(2); print("postgres connect/32 trust", [sysb("postgres", "connect", 32, 15) for _ in range(3)], flush=True)
    ex(f"cat /tmp/hba > {hba} && psql -U bench -c 'SELECT pg_reload_conf()'")

def memory():
    for db in DBS:
        only(db); sysb(db, "pk", 32, 10); time.sleep(5)
        cg = lambda: {a: int(b) / 1048576 for a, b in (l.split() for l in sh(f"docker compose exec -T {db} cat /sys/fs/cgroup/memory.stat").stdout.splitlines())}
        a = cg(); p = subprocess.Popen(f"docker compose exec -T client sysbench /work/lua/oltp.lua {SB[db]} --case=pk --threads=1000 --rate=1000 --time=25 run", shell=True, stdout=subprocess.DEVNULL)
        time.sleep(18); b = cg(); p.wait()
        print(db, "1000 connections, extra MB:", {k: round(b[k] - a[k]) for k in ("anon", "pagetables", "kernel", "shmem")}, flush=True)

if __name__ == "__main__":
    for f in sys.argv[1:]: globals()[f]()
