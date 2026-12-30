USE coursework_bookstore;
-- 基础查询、多表连接、视图
SELECT * FROM v_book_catalog ORDER BY id;
SELECT b.title,c.name AS category,p.name AS publisher FROM books b JOIN categories c ON b.category_id=c.id JOIN publishers p ON b.publisher_id=p.id;
SELECT c.name, COUNT(*) AS book_count, SUM(b.stock) AS total_stock FROM books b JOIN categories c ON b.category_id=c.id GROUP BY c.id,c.name;
-- 检索（通过 EXPLAIN 观察访问路径）
EXPLAIN SELECT * FROM books WHERE category_id=1 AND active=1;
SHOW INDEX FROM books;
-- 订单金额与库存变化（先通过网页完成下单/取消，再观察）
SELECT id,user_id,status,total,total_quantity FROM v_order_summary;
SELECT b.title,l.old_stock,l.new_stock,l.changed_at FROM inventory_log l JOIN books b ON b.id=l.book_id ORDER BY l.id;
CALL sp_sales_by_category('2020-01-01','2099-01-01');
-- 结构、约束、权限（针对当前登录账号）
SHOW CREATE TABLE order_items;
SHOW CREATE TABLE books;
SHOW CREATE TRIGGER trg_stock_audit;
SHOW GRANTS;
