-- 在数据库客户端中连接新库后执行，独立核对导入结果。
SELECT current_database() AS database_name;
SELECT 'customers' AS table_name, COUNT(*) AS row_count FROM sales.customers
UNION ALL SELECT 'products', COUNT(*) FROM sales.products
UNION ALL SELECT 'orders', COUNT(*) FROM sales.orders
UNION ALL SELECT 'order_items', COUNT(*) FROM sales.order_items;
SELECT SUM(i.quantity * i.unit_price - i.discount_amount) AS total_revenue,
       COUNT(DISTINCT o.order_id) AS completed_orders
FROM sales.order_items i JOIN sales.orders o USING (order_id)
WHERE o.status = 'completed' AND o.order_date >= DATE '2026-11-01'
  AND o.order_date < DATE '2026-12-01';
SELECT c.region, SUM(i.quantity * i.unit_price - i.discount_amount) AS revenue
FROM sales.order_items i JOIN sales.orders o USING (order_id)
JOIN sales.customers c USING (customer_id)
WHERE o.status = 'completed' AND o.order_date >= DATE '2026-11-01'
  AND o.order_date < DATE '2026-12-01'
GROUP BY c.region ORDER BY revenue DESC;
SELECT p.product_name, SUM(i.quantity * i.unit_price - i.discount_amount) AS revenue
FROM sales.order_items i JOIN sales.orders o USING (order_id)
JOIN sales.products p USING (product_id)
WHERE o.status = 'completed' AND o.order_date >= DATE '2026-11-01'
  AND o.order_date < DATE '2026-12-01'
GROUP BY p.product_name ORDER BY revenue DESC;
