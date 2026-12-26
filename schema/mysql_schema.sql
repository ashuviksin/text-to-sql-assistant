-- Example MySQL DDL matching the synthetic portfolio demo schema.
-- Always create a dedicated READ-ONLY user for Text-to-SQL assistants.

CREATE DATABASE IF NOT EXISTS food_delivery_demo;
USE food_delivery_demo;

CREATE TABLE clusters (
    cluster_id INT PRIMARY KEY,
    cluster_name VARCHAR(80) NOT NULL,
    city VARCHAR(60) NOT NULL,
    zone_tier VARCHAR(20) NOT NULL
);

CREATE TABLE vendors (
    vendor_id INT PRIMARY KEY,
    vendor_name VARCHAR(120) NOT NULL,
    cluster_id INT NOT NULL,
    cuisine_type VARCHAR(40) NOT NULL,
    avg_prep_mins DECIMAL(5,2) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE delivery_partners (
    partner_id INT PRIMARY KEY,
    cluster_id INT NOT NULL,
    shift_type VARCHAR(20) NOT NULL,
    active_status VARCHAR(20) NOT NULL,
    tenure_months INT NOT NULL,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE orders (
    order_id INT PRIMARY KEY,
    customer_id INT NOT NULL,
    vendor_id INT NOT NULL,
    partner_id INT NULL,
    cluster_id INT NOT NULL,
    order_date DATE NOT NULL,
    order_status VARCHAR(20) NOT NULL,
    order_value_inr DECIMAL(8,2) NOT NULL,
    discount_inr DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    prep_time_mins DECIMAL(5,2) NULL,
    delivery_time_mins DECIMAL(5,2) NULL,
    sla_breached TINYINT(1) NOT NULL DEFAULT 0,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (partner_id) REFERENCES delivery_partners(partner_id),
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE funnel_sessions (
    session_id INT PRIMARY KEY,
    customer_id INT NOT NULL,
    cluster_id INT NOT NULL,
    session_date DATE NOT NULL,
    viewed_menu TINYINT(1) NOT NULL,
    added_to_cart TINYINT(1) NOT NULL,
    reached_checkout TINYINT(1) NOT NULL,
    completed_order TINYINT(1) NOT NULL,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

-- Least-privilege read-only user (enforced at the database layer)
-- CREATE USER 'analytics_ro'@'%' IDENTIFIED BY 'STRONG_PASSWORD';
-- GRANT SELECT ON food_delivery_demo.* TO 'analytics_ro'@'%';
-- FLUSH PRIVILEGES;
