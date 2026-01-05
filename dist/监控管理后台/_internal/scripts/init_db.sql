-- 屏幕监控系统 数据库初始化脚本
-- 适用数据库: MySQL 8.0+

CREATE DATABASE IF NOT EXISTS screen_monitor CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE screen_monitor;

-- 禁用外键检查以允许删除表
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS match_records;
DROP TABLE IF EXISTS client_status;
DROP TABLE IF EXISTS monitor_texts;
DROP TABLE IF EXISTS system_config;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. 用户表
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(50) PRIMARY KEY,
    user_name VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    display_name VARCHAR(100),
    email VARCHAR(255),
    last_login DATETIME,
    is_active BOOLEAN DEFAULT TRUE,
    preferences JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_name (user_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. 客户端状态表
CREATE TABLE IF NOT EXISTS client_status (
    client_id VARCHAR(50) PRIMARY KEY,
    user_id VARCHAR(50),
    user_name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(45) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'disconnected',
    last_activity DATETIME NOT NULL,
    connection_time DATETIME,
    disconnect_time DATETIME,
    client_info JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_client_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL,
    INDEX idx_status (status),
    INDEX idx_last_activity (last_activity)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. 匹配记录表
CREATE TABLE IF NOT EXISTS match_records (
    record_id VARCHAR(50) PRIMARY KEY,
    user_id VARCHAR(50),
    user_name VARCHAR(100) NOT NULL,
    matched_text TEXT NOT NULL,
    original_text TEXT NOT NULL,
    match_type VARCHAR(20) NOT NULL,
    timestamp DATETIME NOT NULL,
    screenshot_path TEXT,
    screenshot_thumbnail LONGBLOB,
    client_id VARCHAR(50) NOT NULL,
    ip_address VARCHAR(45) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_record_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL,
    INDEX idx_user_id (user_id),
    INDEX idx_timestamp (timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. 系统配置表
CREATE TABLE IF NOT EXISTS system_config (
    config_key VARCHAR(100) PRIMARY KEY,
    config_value JSON NOT NULL,
    config_type VARCHAR(50) NOT NULL DEFAULT 'system',
    description TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. 监控文字表
CREATE TABLE IF NOT EXISTS monitor_texts (
    text_id VARCHAR(50) PRIMARY KEY,
    text_content TEXT NOT NULL,
    match_type VARCHAR(20) NOT NULL DEFAULT 'contains',
    is_enabled BOOLEAN DEFAULT TRUE,
    alert_sound VARCHAR(255),
    created_by VARCHAR(50),
    priority INT DEFAULT 0,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_text_creator FOREIGN KEY (created_by) REFERENCES users(user_id) ON DELETE SET NULL,
    INDEX idx_enabled (is_enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 预置管理员账号 (密码: 123456)
-- Hash: 8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0aa24492f0417329440621f62c51fb93908b3a
INSERT INTO users (user_id, user_name, password_hash, role, display_name)
VALUES ('admin_01', 'admin', '8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0aa24492f0417329440621f62c51fb93908b3a', 'admin', 'Administrator')
ON DUPLICATE KEY UPDATE user_name=user_name;
