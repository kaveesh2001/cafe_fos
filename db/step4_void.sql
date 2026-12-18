-- Step 4: orders are voided, never deleted.
-- Run this once in MySQL Workbench, on the cafe_pos database.

USE cafe_pos;

ALTER TABLE orders
    ADD COLUMN status      VARCHAR(10)  NOT NULL DEFAULT 'paid',
    ADD COLUMN voided_at   DATETIME     NULL,
    ADD COLUMN voided_by   VARCHAR(40)  NULL,
    ADD COLUMN void_reason VARCHAR(200) NULL;