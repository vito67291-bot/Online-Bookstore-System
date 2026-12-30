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
