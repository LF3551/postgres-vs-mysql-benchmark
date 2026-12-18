DROP TABLE IF EXISTS orders, customers;
CREATE TABLE customers (id int PRIMARY KEY, email varchar(100) NOT NULL, country char(2) NOT NULL, balance decimal(12,2) NOT NULL);
CREATE TABLE orders (id bigint AUTO_INCREMENT PRIMARY KEY, customer_id int NOT NULL, created_at datetime NOT NULL,
  status varchar(16) NOT NULL, amount decimal(10,2) NOT NULL, note varchar(120) NOT NULL);
LOAD DATA INFILE '/data/customers.tsv' INTO TABLE customers;
LOAD DATA INFILE '/data/orders.tsv' INTO TABLE orders;
CREATE INDEX orders_customer ON orders (customer_id, created_at);
CREATE INDEX orders_created ON orders (created_at);
ANALYZE TABLE customers, orders;
