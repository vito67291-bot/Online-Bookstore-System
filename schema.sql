-- 网上书店课程设计：独立数据库，不覆盖已有实验数据库。
CREATE DATABASE IF NOT EXISTS coursework_bookstore CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE coursework_bookstore;
CREATE TABLE IF NOT EXISTS users (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('customer','admin') NOT NULL DEFAULT 'customer',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS categories (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(60) NOT NULL UNIQUE
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS publishers (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS authors (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS books (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  isbn VARCHAR(20) NOT NULL UNIQUE,
  title VARCHAR(150) NOT NULL,
  category_id INT NOT NULL,
  publisher_id INT NOT NULL,
  price DECIMAL(10,2) NOT NULL CHECK (price >= 0),
  stock INT NOT NULL DEFAULT 0 CHECK (stock >= 0),
  description TEXT,
  active BOOLEAN NOT NULL DEFAULT TRUE,
  FOREIGN KEY (category_id) REFERENCES categories(id),
  FOREIGN KEY (publisher_id) REFERENCES publishers(id),
  INDEX idx_books_title(title), INDEX idx_books_category(category_id,active)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS book_authors (
  book_id BIGINT NOT NULL, author_id INT NOT NULL,
  PRIMARY KEY (book_id,author_id),
  FOREIGN KEY (book_id) REFERENCES books(id),
  FOREIGN KEY (author_id) REFERENCES authors(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS cart_items (
  user_id BIGINT NOT NULL, book_id BIGINT NOT NULL,
  quantity INT NOT NULL CHECK(quantity > 0),
  PRIMARY KEY(user_id,book_id),
  FOREIGN KEY(user_id) REFERENCES users(id),
  FOREIGN KEY(book_id) REFERENCES books(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS orders (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  status ENUM('placed','shipped','completed','cancelled') NOT NULL DEFAULT 'placed',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  recipient VARCHAR(100) NOT NULL, shipping_address VARCHAR(255) NOT NULL,
  FOREIGN KEY(user_id) REFERENCES users(id),
  INDEX idx_order_user_date(user_id,created_at)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS order_items (
  order_id BIGINT NOT NULL, book_id BIGINT NOT NULL,
  quantity INT NOT NULL CHECK(quantity > 0),
  unit_price DECIMAL(10,2) NOT NULL CHECK(unit_price >= 0),
  PRIMARY KEY(order_id,book_id),
  FOREIGN KEY(order_id) REFERENCES orders(id),
  FOREIGN KEY(book_id) REFERENCES books(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS inventory_log (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  book_id BIGINT NOT NULL, old_stock INT NOT NULL,new_stock INT NOT NULL,
  changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(book_id) REFERENCES books(id)
) ENGINE=InnoDB;
CREATE OR REPLACE VIEW v_book_catalog AS
SELECT b.id,b.isbn,b.title,c.name AS category,p.name AS publisher,b.price,b.stock,b.description,b.active,
       COALESCE((SELECT GROUP_CONCAT(a.name ORDER BY a.name SEPARATOR '、') FROM book_authors ba JOIN authors a ON a.id=ba.author_id WHERE ba.book_id=b.id),'') AS authors
FROM books b JOIN categories c ON b.category_id=c.id JOIN publishers p ON b.publisher_id=p.id;
CREATE OR REPLACE VIEW v_order_summary AS
SELECT o.id,o.user_id,o.status,o.created_at,o.recipient,o.shipping_address,
       COALESCE(SUM(i.quantity*i.unit_price),0) AS total,
       COALESCE(SUM(i.quantity),0) AS total_quantity
FROM orders o LEFT JOIN order_items i ON i.order_id=o.id
GROUP BY o.id,o.user_id,o.status,o.created_at,o.recipient,o.shipping_address;
DELIMITER //
CREATE TRIGGER trg_stock_audit AFTER UPDATE ON books FOR EACH ROW
BEGIN
  IF OLD.stock <> NEW.stock THEN
    INSERT INTO inventory_log(book_id,old_stock,new_stock) VALUES(NEW.id,OLD.stock,NEW.stock);
  END IF;
END//
CREATE PROCEDURE sp_sales_by_category(IN p_start DATETIME, IN p_end DATETIME)
BEGIN
  SELECT c.name, SUM(i.quantity) AS sold, SUM(i.quantity*i.unit_price) AS revenue
  FROM order_items i JOIN orders o ON i.order_id=o.id JOIN books b ON b.id=i.book_id
  JOIN categories c ON c.id=b.category_id
  WHERE o.status IN ('placed','shipped','completed') AND o.created_at>=p_start AND o.created_at<p_end
  GROUP BY c.id,c.name ORDER BY revenue DESC;
END//
DELIMITER ;
