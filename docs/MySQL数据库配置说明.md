# MySQL数据库配置说明

## 概述

屏幕监控系统现在支持MySQL数据库来存储所有数据，包括：
- **历史记录**: 匹配事件和截图
- **系统配置**: 服务器、客户端、音频等配置
- **用户管理**: 用户信息和偏好设置
- **客户端状态**: 实时连接状态和活动记录
- **监控文字**: 集中管理的监控规则

## 数据库优势

### 1. 集中管理
- 所有配置存储在数据库中，无需JSON文件
- 客户端和服务器都从数据库获取最新配置
- 实时配置同步，无需重启

### 2. 数据一致性
- 用户信息统一管理
- 客户端状态实时跟踪
- 监控文字集中配置

### 3. 扩展性
- 支持多服务器部署
- 数据库集群支持
- 更好的并发处理

## 数据库配置

### 1. 安装MySQL依赖

```bash
pip install pymysql mysqlclient
```

### 2. 数据库配置文件

配置文件位置：`config/database.json`

```json
{
    "type": "mysql",
    "host": "192.168.2.3",
    "port": 3306,
    "user": "tian",
    "password": "root",
    "database": "screen_monitor"
}
```

### 3. 初始化数据库

运行增强初始化脚本：

```bash
python scripts/init_enhanced_database.py
```

这将创建以下表结构：
- `match_records`: 匹配事件历史记录
- `system_config`: 系统配置信息
- `users`: 用户信息管理
- `client_status`: 客户端状态跟踪
- `monitor_texts`: 监控文字管理

### 4. 测试数据库功能

```bash
python scripts/test_enhanced_database.py
```

## 数据库表结构

### match_records (匹配记录表)
- `record_id`: 记录唯一ID
- `user_name`: 用户名
- `matched_text`: 匹配的文字
- `original_text`: 原始文字内容
- `match_type`: 匹配类型
- `timestamp`: 匹配时间
- `screenshot_path`: 截图文件路径
- `screenshot_thumbnail`: 缩略图数据
- `client_id`: 客户端ID
- `ip_address`: 客户端IP地址

### system_config (系统配置表)
- `config_key`: 配置键名
- `config_value`: 配置值(JSON格式)
- `config_type`: 配置类型
- `description`: 配置描述

### users (用户表)
- `user_id`: 用户唯一ID
- `user_name`: 用户名
- `display_name`: 显示名称
- `email`: 邮箱地址
- `last_login`: 最后登录时间
- `is_active`: 是否激活
- `preferences`: 用户偏好设置(JSON格式)

### client_status (客户端状态表)
- `client_id`: 客户端唯一ID
- `user_name`: 用户名
- `ip_address`: IP地址
- `status`: 连接状态
- `last_activity`: 最后活动时间
- `connection_time`: 连接时间
- `disconnect_time`: 断开时间
- `client_info`: 客户端信息(JSON格式)

### monitor_texts (监控文字表)
- `text_id`: 文字规则唯一ID
- `text_content`: 监控文字内容
- `match_type`: 匹配类型(contains/exact/regex)
- `is_enabled`: 是否启用
- `created_by`: 创建者
- `priority`: 优先级
- `description`: 描述

## 使用方法

### 1. 配置管理
```python
from shared.database_manager import DatabaseManager
from shared.database_config_manager import DatabaseConfigManager

# 创建管理器
db_manager = DatabaseManager(db_config)
config_manager = DatabaseConfigManager(db_manager)

# 加载配置
config = config_manager.load_config()

# 更新配置
config_manager.update_audio_config({"volume": 75})
```

### 2. 用户管理
```python
# 创建用户
user_id = db_manager.save_user("username", "显示名", "email@example.com")

# 查询用户
user_info = db_manager.get_user("username")

# 更新登录时间
db_manager.update_user_login("username")
```

### 3. 监控文字管理
```python
# 添加监控文字
text_id = config_manager.add_monitor_text("错误", "contains", 10, "错误监控")

# 获取监控文字
texts = config_manager.get_monitor_texts()

# 删除监控文字
config_manager.remove_monitor_text(text_id)
```

### 4. 客户端状态管理
```python
# 更新客户端状态
db_manager.update_client_status("client_id", "username", "192.168.1.100", "connected")

# 获取活跃客户端
active_clients = db_manager.get_active_clients()
```

## 回退到SQLite

如果MySQL不可用，系统会自动回退到SQLite数据库，保证系统正常运行。

## 故障排除

1. **连接失败**: 检查MySQL服务器是否运行
2. **权限错误**: 验证用户权限和密码
3. **网络问题**: 检查防火墙设置
4. **表不存在**: 运行初始化脚本创建表结构

## 性能优化

1. **索引优化**: 已为常用查询字段创建索引
2. **连接池**: 使用连接池提高并发性能
3. **数据清理**: 定期清理旧的历史记录
4. **备份策略**: 建议定期备份数据库
