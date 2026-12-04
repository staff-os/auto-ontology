-- 销售分析验收数据：仅用于独立 sales_demo 数据库。
-- 使用事务和主键去重，重复执行不会叠加订单。
BEGIN;
CREATE SCHEMA IF NOT EXISTS sales;
CREATE TABLE IF NOT EXISTS sales.customers (
    customer_id integer PRIMARY KEY,
    customer_name text NOT NULL,
    region text NOT NULL
);
CREATE TABLE IF NOT EXISTS sales.products (
    product_id integer PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL
);
CREATE TABLE IF NOT EXISTS sales.orders (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES sales.customers(customer_id),
    order_date date NOT NULL,
    status text NOT NULL CHECK (status IN ('completed', 'cancelled', 'refunded'))
);
CREATE TABLE IF NOT EXISTS sales.order_items (
    item_id integer PRIMARY KEY,
    order_id integer NOT NULL REFERENCES sales.orders(order_id),
    product_id integer NOT NULL REFERENCES sales.products(product_id),
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12,2) NOT NULL,
    discount_amount numeric(12,2) NOT NULL DEFAULT 0
);
COMMENT ON TABLE sales.orders IS '销售订单。确认收入只计入 completed 状态的订单，排除 cancelled 和 refunded。业务日期为 order_date。';
COMMENT ON TABLE sales.order_items IS '每行是一条订单明细。人民币净销售额为 quantity * unit_price - discount_amount。discount_amount 为整行折扣，不是每件折扣。关联 orders 后只统计 completed 订单。';
COMMENT ON COLUMN sales.order_items.discount_amount IS '整条订单明细的人民币折扣金额，每行只扣减一次。';
COMMENT ON COLUMN sales.customers.region IS '客户所属销售区域：East、North 或 South。';
INSERT INTO sales.customers VALUES (1,'Harbor Retail','East'),(2,'Pine Retail','North'),(3,'Lake Retail','East'),(4,'Hill Retail','South') ON CONFLICT DO NOTHING;
INSERT INTO sales.products VALUES (101,'Laptop','Electronics'),(102,'Mouse','Electronics'),(103,'Desk','Furniture') ON CONFLICT DO NOTHING;
INSERT INTO sales.orders VALUES
 (1001,1,'2026-11-01','completed'),(1002,2,'2026-11-05','completed'),
 (1003,3,'2026-11-15','completed'),(1004,1,'2026-11-20','cancelled'),
 (1005,4,'2026-11-25','completed'),(1006,1,'2026-12-01','completed'),
 (1007,1,'2026-10-31','completed'),(1008,3,'2026-11-28','refunded')
ON CONFLICT DO NOTHING;
INSERT INTO sales.order_items VALUES
 (1,1001,101,2,5000,500),(2,1001,102,3,100,0),
 (3,1002,101,1,5000,0),(4,1002,103,2,800,100),
 (5,1003,102,10,100,100),(6,1003,103,1,800,0),
 (7,1004,101,10,5000,0),(8,1005,103,3,800,0),
 (9,1006,101,1,5000,0),(10,1007,102,1,100,0),
 (11,1008,101,1,5000,0)
ON CONFLICT DO NOTHING;
COMMIT;
