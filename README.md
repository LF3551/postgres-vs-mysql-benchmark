# PostgreSQL vs MySQL benchmark

Runs PostgreSQL 19.0 and MySQL 9.7.4 one at a time on identical data (200,000 customers, 5 million orders) with the same CPU and memory limits and full durability. Written for [Postgres vs MySQL](https://www.alekseialeinikov.com/en/blog/topics/data/postgres-vs-mysql-2026).

## Run

Needs Docker, Python 3 and about 10 GB of free disk space.

```bash
docker compose build client
docker compose up -d client
docker compose exec -T client python3 generate.py
python3 bench.py load analytics oltp
docker compose down -v
```

Extra checks: `python3 bench.py trust` (Postgres connections without password checking), `binlog` (MySQL writes without the binary log), `memory` (1,000 active connections).

## What it measures

- **analytics**: five reporting queries, three alternating rounds, three timed runs each after a warm-up. The answers of both databases must match. MySQL runs with its default planner and with `hypergraph_optimizer=on`; Postgres runs with defaults and without parallel workers.
- **oltp**: sysbench with server-side prepared statements, 20 seconds per workload, three alternating rounds. The data is reloaded before every round.

## Settings

- Both flush every commit: `fsync` and `synchronous_commit` in Postgres, `innodb_flush_log_at_trx_commit=1` and `sync_binlog=1` in MySQL. The binary log stays on, as in a default MySQL install.
- Memory follows each project's own advice: `shared_buffers=1GB` for Postgres, which also uses the system cache, and a 2.5 GB InnoDB buffer pool for MySQL, which does not. The data fits in memory on both sides.
- Client and server share one machine, so network latency is not part of the result.

Add your own queries to `Q` in `bench.py`, or your own workload to `lua/oltp.lua`.
