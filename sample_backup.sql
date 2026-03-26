-- Sample SQL Backup
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

INSERT INTO users (name, email) VALUES ('João Silva', 'joao@example.com');
INSERT INTO users (name, email) VALUES ('Maria Oliveira', 'maria@example.com');
INSERT INTO users (name, email) VALUES ('Carlos Souza', 'carlos@example.com');

CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    title TEXT,
    price REAL
);

INSERT INTO products (title, price) VALUES ('Laptop Pro', 1200.50);
INSERT INTO products (title, price) VALUES ('Smartphone X', 899.99);
INSERT INTO products (title, price) VALUES ('Monitor 4K', 450.00);
