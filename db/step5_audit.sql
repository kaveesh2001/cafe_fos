-- Step 5: the activity log (audit log). Rows are only ever added, never changed.
-- Run this once in MySQL Workbench.

USE cafe_pos;

CREATE TABLE audit_log (
    audit_id INT AUTO_INCREMENT PRIMARY KEY,
    at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    username VARCHAR(40)  NOT NULL,
    action   VARCHAR(40)  NOT NULL,
    target   VARCHAR(80)  NOT NULL DEFAULT '',
    details  VARCHAR(500) NOT NULL DEFAULT '',
    INDEX idx_audit_at (at)
);