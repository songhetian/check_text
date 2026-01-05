-- 屏幕监控系统 数据库初始化脚本
-- 适用数据库: MySQL 8.0+

CREATE DATABASE IF NOT EXISTS screen_monitor CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE screen_monitor;

-- 禁用外键检查以允许删除表
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS monitor_texts;
DROP TABLE IF EXISTS match_records;
DROP TABLE IF EXISTS client_status;
DROP TABLE IF EXISTS sound_files;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS system_config;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. 部门表
CREATE TABLE IF NOT EXISTS departments (
    dept_id VARCHAR(50) PRIMARY KEY,
    dept_name VARCHAR(100) NOT NULL UNIQUE,
    parent_id VARCHAR(50),
    manager_id VARCHAR(50),
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_id) REFERENCES departments(dept_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. 用户表
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(50) PRIMARY KEY,
    user_name VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user', -- admin (超级管理员), dept_admin (部门管理员), user (普通用户)
    display_name VARCHAR(100),
    dept_id VARCHAR(50), -- 所属部门
    allowed_depts JSON, -- 该用户(管理员)有权限查看的部门ID列表 ["dept1", "dept2"]
    email VARCHAR(255),
    last_login DATETIME,
    is_active BOOLEAN DEFAULT TRUE,
    preferences JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_user_dept FOREIGN KEY (dept_id) REFERENCES departments(dept_id) ON DELETE SET NULL,
    INDEX idx_user_name (user_name),
    INDEX idx_dept (dept_id)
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

-- 6. 提示音管理表
CREATE TABLE IF NOT EXISTS sound_files (
    sound_id VARCHAR(50) PRIMARY KEY,
    sound_name VARCHAR(100) NOT NULL,
    file_path TEXT NOT NULL,
    is_default BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 预置默认部门
INSERT INTO departments (dept_id, dept_name, description)
VALUES ('dept_001', '通用部门', '系统自动创建的默认部门')
ON DUPLICATE KEY UPDATE dept_name=VALUES(dept_name);

-- 预置管理员账号 (密码: 123456)
-- Hash: 8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0a24492f0417329440621f62c51fb93908b3a
INSERT INTO users (user_id, user_name, password_hash, role, display_name, dept_id)
VALUES ('admin_01', 'admin', '8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0a24492f0417329440621f62c51fb93908b3a', 'admin', '超级管理员', 'dept_001')
ON DUPLICATE KEY UPDATE password_hash='8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0a24492f0417329440621f62c51fb93908b3a', role='admin';
