USE coursework_bookstore;
INSERT IGNORE INTO categories(id,name) VALUES(1,'计算机'),(2,'文学'),(3,'经济管理');
INSERT IGNORE INTO publishers(id,name) VALUES(1,'知识出版社'),(2,'青禾出版社'),(3,'启明出版社');
INSERT IGNORE INTO authors(id,name) VALUES(1,'李明'),(2,'陈晓'),(3,'周宁'),(4,'王安');
INSERT IGNORE INTO books(id,isbn,title,category_id,publisher_id,price,stock,description) VALUES
(1,'DEMO-001','数据库系统基础',1,1,59.00,20,'关系模型、SQL与事务'),
(2,'DEMO-002','Python 程序设计',1,1,49.00,30,'Python 编程入门'),
(3,'DEMO-003','计算机网络导论',1,1,68.00,10,'网络体系结构'),
(4,'DEMO-004','山间读书笔记',2,2,35.00,12,'散文与阅读'),
(5,'DEMO-005','管理学入门',3,3,54.00,15,'基础管理理论'),
(6,'DEMO-006','月下故事',2,2,42.00,18,'短篇故事合集');
INSERT IGNORE INTO book_authors VALUES(1,1),(2,2),(3,1),(3,3),(4,4),(5,3),(6,4);
