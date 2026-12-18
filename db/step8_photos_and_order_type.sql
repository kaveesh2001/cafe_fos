-- Step 8: a photo for each menu item, and Dine-in / Takeaway + customer name on each order.
-- Run this once in MySQL Workbench.

USE cafe_pos;

ALTER TABLE menu_items
    ADD COLUMN image         MEDIUMBLOB  NULL,
    ADD COLUMN image_type    VARCHAR(20) NULL,
    ADD COLUMN image_version INT         NOT NULL DEFAULT 0;

ALTER TABLE orders
    ADD COLUMN order_type    VARCHAR(10) NOT NULL DEFAULT 'takeaway',
    ADD COLUMN customer_name VARCHAR(60) NOT NULL DEFAULT '';