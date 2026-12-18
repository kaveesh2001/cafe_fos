-- Step 6: logins are kept in the database, not in the server's memory.
-- Run this once in MySQL Workbench.

USE cafe_pos;

CREATE TABLE sessions (
    token_hash CHAR(64) PRIMARY KEY,
    user_id    INT      NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    INDEX idx_sessions_user (user_id),
    INDEX idx_sessions_expires (expires_at)
);

CREATE TABLE login_failures (
    failure_id INT AUTO_INCREMENT PRIMARY KEY,
    username   VARCHAR(40) NOT NULL,
    failed_at  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_failures_user_time (username, failed_at)
);