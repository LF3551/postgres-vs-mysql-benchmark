-- One script, both databases. Server-side prepared statements, uniform random keys.
sysbench.cmdline.options = { case = {"workload", "pk"} }
local N_C, N_O = 200000, 5000000
local Q = {
  pk     = "SELECT id, customer_id, created_at, status, amount, note FROM orders WHERE id = ?",
  range  = "SELECT id, customer_id, created_at, status, amount, note FROM orders WHERE id BETWEEN ? AND ?",
  latest = "SELECT id, customer_id, created_at, status, amount, note FROM orders WHERE customer_id = ? ORDER BY created_at DESC LIMIT 20",
  cust   = "SELECT id, email, country, balance FROM customers WHERE id = ?",
  insert = "INSERT INTO orders (customer_id, created_at, status, amount, note) VALUES (?, CURRENT_TIMESTAMP, 'new', 19.99, ?)",
  update = "UPDATE customers SET balance = balance + 1 WHERE id = ?",
}
local need = { pk = {"pk"}, range = {"range"}, latest = {"latest"}, insert = {"insert"}, update = {"update"},
               checkout = {"cust", "latest", "insert", "update"}, connect = {} }
local NOTE = string.rep("x", 80)
function thread_init()
  drv = sysbench.sql.driver(); I = sysbench.sql.type.INT
  case = sysbench.opt.case
  if case == "connect" then return end
  con = drv:connect(); st, p = {}, {}
  for _, k in ipairs(need[case]) do
    st[k] = con:prepare(Q[k]); p[k] = { st[k]:bind_create(I) }
    if k == "range" then p[k][2] = st[k]:bind_create(I) end
    if k == "insert" then p[k][2] = st[k]:bind_create(sysbench.sql.type.CHAR, 80) end
    st[k]:bind_param(unpack(p[k]))
  end
end
local function run(k, a, b)
  p[k][1]:set(a); if b then p[k][2]:set(b) end
  local rs = st[k]:execute()
  if rs and k ~= "insert" and k ~= "update" then rs:free() end
end
function event()
  local c, o = sysbench.rand.uniform(1, N_C), sysbench.rand.uniform(1, N_O - 100)
  if case == "connect" then
    local x = drv:connect(); x:query("SELECT balance FROM customers WHERE id = " .. c); x:disconnect()
  elseif case == "range" then run("range", o, o + 99)
  elseif case == "pk" then run("pk", o)
  elseif case == "insert" then run("insert", c, NOTE)
  elseif case == "checkout" then
    con:query("BEGIN"); run("cust", c); run("latest", c); run("insert", c, NOTE); run("update", c); con:query("COMMIT")
  else run(case, c) end
end
function thread_done() if con then con:disconnect() end end
