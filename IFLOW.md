# 屏幕监控系统 - 项目上下文

## 项目概述

这是一个基于 Python 的实时屏幕文字监控与预警系统，采用 C/S 架构（客户端/服务器），支持多客户端连接、实时 OCR 文字识别、关键词报警、远程控制等功能。系统使用 MySQL 作为主数据库，支持 SQLite 作为备用数据库，实现了集中化的配置管理和数据存储。

### 主要功能

**客户端功能：**
- 实时屏幕 OCR 识别（使用 EasyOCR 引擎）
- 自定义监控关键词，支持包含匹配、精确匹配、正则表达式匹配
- 智能网络发现，自动搜索局域网内的监控服务器
- WebSocket 实时通信，支持断线重连
- 可配置扫描频率（1-10秒）和扫描区域
- 用户身份管理和登录认证
- 截图处理和缩略图生成

**服务器功能：**
- 多客户端并发连接管理
- 实时声音提醒（支持自定义音频文件，支持拖拽上传）
- 匹配事件记录和历史查询（含截图缩略图）
- 集中数据库配置管理（MySQL/SQLite）
- 实时配置同步到所有客户端
- 用户身份管理和部门管理
- 客户端远程控制（启用/停用监控）
- 音频文件管理

---

## 技术栈

### 核心技术
- **Python 3.11**：主要编程语言
- **Tkinter**：GUI 界面框架
- **EasyOCR**：文字识别引擎（支持中英文）
- **WebSocket**：实时通信协议（websockets 库）
- **PIL/Pillow**：图像处理
- **PyMySQL/MySQLClient**：MySQL 数据库驱动

### 数据库
- **MySQL 8.0+**：主数据库（推荐）
- **SQLite**：备用数据库（自动回退）

### 测试框架
- **Pytest**：单元测试和集成测试框架
- **Hypothesis**：基于属性的测试框架

### 打包工具
- **PyInstaller**：打包为 Windows 可执行文件

### GUI 增强
- **windnd**：支持文件拖拽功能

---

## 项目结构

```
jiankong01/
├── client/                    # 客户端模块
│   ├── client_gui.py         # 客户端 GUI 界面
│   ├── main.py               # 客户端入口
│   ├── monitoring_client.py  # 监控客户端核心类
│   ├── ocr_processor.py      # OCR 处理器
│   ├── screen_capture.py     # 屏幕截图
│   ├── screenshot_processor.py # 截图处理器（缩略图等）
│   ├── text_matcher.py       # 文字匹配器
│   ├── websocket_client.py   # WebSocket 客户端
│   ├── server_discovery.py   # 服务器发现
│   ├── user_identity_manager.py # 用户身份管理器
│   ├── patch_gui.py          # GUI 补丁
│   ├── patch_gui_login.py    # 登录 GUI 补丁
│   └── assets/               # 客户端资源
│       └── sounds/           # 音频文件
├── server/                    # 服务器模块
│   ├── server_gui.py         # 服务器 GUI 界面
│   ├── main.py               # 服务器入口
│   ├── server_app.py         # 服务器应用程序
│   ├── websocket_server.py   # WebSocket 服务器
│   ├── audio_notifier.py     # 音频通知器
│   └── assets/               # 服务器资源
│       └── sounds/           # 音频文件
├── shared/                    # 共享模块
│   ├── database_manager.py   # 数据库管理器（MySQL/SQLite）
│   ├── database_config_manager.py  # 数据库配置管理器
│   ├── config.py             # 配置管理器
│   ├── models.py             # 数据模型定义
│   ├── logging_config.py     # 日志配置
│   ├── auth_utils.py         # 认证工具
│   ├── utils.py              # 工具函数
│   ├── error_recovery.py     # 错误恢复机制
│   └── history_manager.py    # 历史记录管理器
├── config/                    # 配置文件目录
│   ├── database.json         # 数据库连接配置
│   ├── main.json             # 主配置文件
│   ├── gui_preferences.json  # GUI 偏好设置
│   └── user.json             # 用户身份信息
├── scripts/                   # 脚本目录
│   ├── init_db.sql           # 数据库初始化 SQL
│   └── setup_db.py           # 数据库初始化脚本
├── tests/                     # 测试目录
│   ├── test_*.py            # 各模块测试文件
│   └── pytest.ini           # Pytest 配置
├── logs/                      # 日志目录
├── data/                      # 数据目录（截图等）
│   └── screenshots/          # 截图存储
└── docs/                      # 文档目录
```

---

## 构建和运行

### 环境准备

1. **安装 Python 依赖：**
```bash
pip install -r requirements.txt
```

2. **配置数据库：**
- 编辑 `config/database.json`，填入 MySQL 连接信息
- 运行数据库初始化脚本：
```bash
python scripts/setup_db.py
```

### 运行服务器

```bash
python server/server_gui.py
```

- 默认管理员账号：`admin`
- 默认密码：`123456`

### 运行客户端

```bash
python client/monitoring_client.py
```

首次运行需要输入服务器 IP 和用户凭据。

### 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定类型的测试
pytest tests/ -v -m unit        # 单元测试
pytest tests/ -v -m integration # 集成测试
pytest tests/ -v -m property    # 属性测试
```

---

## 打包为可执行文件

### 清理缓存（重要）
在重新打包前，删除 `build/` 和 `dist/` 目录以及 `.spec` 文件。

### 打包服务端

```bash
pyinstaller 监控管理后台.spec
```

或使用命令行：

```bash
pyinstaller --noconfirm --onedir --windowed --name "监控管理后台" \
  --add-data "shared;shared" \
  --add-data "server;server" \
  --add-data "config;config" \
  --add-data "scripts/init_db.sql;scripts" \
  server/server_gui.py
```

### 打包客户端

```bash
pyinstaller --noconfirm --onedir --windowed --name "屏幕监控客户端" \
  --add-data "shared;shared" \
  --add-data "client;client" \
  --add-data "config;config" \
  client/monitoring_client.py
```

### 运行打包后的程序

- 服务端：进入 `dist/监控管理后台/` 目录，运行 `监控管理后台.exe`
- 客户端：进入 `dist/屏幕监控客户端/` 目录，运行 `屏幕监控客户端.exe`

**注意：** 必须在 `dist/` 目录下运行，不要在 `build/` 目录运行。

---

## 数据库架构

### 核心表结构

1. **departments** - 部门管理表
2. **users** - 用户信息管理（支持角色：admin、dept_admin、user）
3. **client_status** - 客户端状态跟踪
4. **match_records** - 匹配事件历史记录（含截图缩略图）
5. **system_config** - 系统配置信息（JSON 格式存储）
6. **monitor_texts** - 监控文字规则管理
7. **sound_files** - 音频文件管理

### 数据库配置

配置文件：`config/database.json`

```json
{
    "type": "mysql",
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "screen_monitor"
}
```

---

## 开发约定

### 代码风格

- **命名约定**：
  - 类名：大驼峰（PascalCase），如 `MonitoringClient`
  - 函数/变量名：小写下划线（snake_case），如 `get_user_name`
  - 常量：全大写下划线，如 `MAX_CLIENTS`

- **导入顺序**：
  1. 标准库
  2. 第三方库
  3. 本地模块

- **文档字符串**：使用 Google 风格的 docstring

### 测试约定

- 测试文件命名：`test_*.py`
- 测试类命名：`Test*`
- 测试函数命名：`test_*`
- 使用 Pytest 作为测试框架
- 支持 unit、integration、property 三种测试标记
- 使用 Hypothesis 进行基于属性的测试

### 日志规范

- 使用 `shared/logging_config.py` 中的 `LogManager` 统一管理日志
- 日志级别：DEBUG、INFO、WARNING、ERROR、CRITICAL
- 日志文件存储在 `logs/` 目录

### 错误处理

- 所有数据库操作都有异常处理
- WebSocket 连接有重连机制
- 关键操作有日志记录
- 使用 `shared/error_recovery.py` 实现错误恢复机制

### 配置管理

- 服务器配置存储在数据库 `system_config` 表中
- 客户端配置存储在 `config/` 目录的 JSON 文件中
- 支持配置热更新（服务器端）

---

## 关键组件说明

### MonitoringClient（监控客户端）
- 位置：`client/monitoring_client.py`
- 职责：屏幕截图、OCR 识别、文字匹配、WebSocket 通信
- 核心方法：`start_monitoring()`、`stop_monitoring()`、`connect_to_server()`

### ServerApplication（服务器应用）
- 位置：`server/server_app.py`
- 职责：管理 WebSocket 服务器、数据库、音频通知
- 核心方法：`start()`、`stop()`、`broadcast_config()`

### DatabaseManager（数据库管理器）
- 位置：`shared/database_manager.py`
- 职责：统一管理所有数据库操作（MySQL/SQLite）
- 核心方法：`save_match_record()`、`get_match_records()`、`save_user()`

### DatabaseConfigManager（配置管理器）
- 位置：`shared/database_config_manager.py`
- 职责：基于数据库的配置管理
- 核心方法：`load_config()`、`update_audio_config()`、`add_monitor_text()`

### UserIdentityManager（用户身份管理器）
- 位置：`client/user_identity_manager.py`
- 职责：管理用户身份信息和登录状态
- 核心方法：`save_identity()`、`load_identity()`、`clear_identity()`

### ScreenshotProcessor（截图处理器）
- 位置：`client/screenshot_processor.py`
- 职责：处理截图，生成缩略图
- 核心方法：`process_screenshot()`、`create_thumbnail()`

### HistoryManager（历史记录管理器）
- 位置：`shared/history_manager.py`
- 职责：管理历史记录的查询和导出
- 核心方法：`get_records()`、`export_records()`

---

## 常见问题

### 1. 无法连接服务器
- 检查防火墙设置，确保端口 8765 开放
- 检查 `config/database.json` 中的数据库配置是否正确
- 查看服务器日志 `logs/server.log`
- 确认 MySQL 服务是否运行

### 2. OCR 识别慢
- 首次运行会下载 EasyOCR 模型，请耐心等待
- 可以手动下载模型包放入 `.EasyOCR` 目录
- 调整扫描频率和扫描区域以优化性能

### 3. 打包后程序闪退
- 从命令行运行程序查看错误信息
- 去掉 `--windowed` 参数重新打包以显示控制台
- 检查资源文件是否正确打包
- 确认所有依赖都已包含

### 4. 数据库连接失败
- 检查 MySQL 服务是否运行
- 验证用户名和密码
- 系统会自动回退到 SQLite 数据库
- 查看 `logs/server.log` 获取详细错误信息

### 5. 客户端状态显示"待登录"
- 确保客户端已成功登录
- 检查 WebSocket 连接是否正常
- 查看服务器日志确认登录信息是否正确传递
- 重启客户端和服务器

### 6. 创建监控规则后规则表被清空
- 这是已知问题，已在最新版本中修复
- 更新到最新代码版本
- 检查 `database_config_manager.py` 中的 `_update_monitor_texts` 方法

---

## 维护和监控

### 定期维护任务

1. **数据库备份**：定期备份 MySQL 数据库
2. **日志清理**：定期清理 `logs/` 目录中的旧日志
3. **数据清理**：定期清理过期的历史记录
4. **性能监控**：监控数据库性能和客户端连接状态
5. **截图清理**：定期清理 `data/screenshots/` 中的旧截图

### 系统监控指标

- 客户端连接数量
- 匹配事件频率
- 数据库查询性能
- WebSocket 连接稳定性
- OCR 识别延迟
- 磁盘空间使用（截图和日志）

---

## 扩展和定制

### 添加新的匹配模式
1. 在 `shared/models.py` 中更新 `MonitorText` 的 `match_type`
2. 在 `client/text_matcher.py` 中实现新的匹配逻辑
3. 在服务器 GUI 中添加相应的配置选项

### 添加新的通知方式
1. 创建新的通知器类（参考 `server/audio_notifier.py`）
2. 在 `ServerApplication` 中集成新通知器
3. 在 GUI 中添加配置选项

### 数据库表扩展
1. 在 `scripts/init_db.sql` 中添加新表定义
2. 在 `shared/database_manager.py` 中添加对应的 CRUD 方法
3. 更新数据模型 `shared/models.py`

### 添加新的用户角色
1. 在 `scripts/init_db.sql` 中更新 `users` 表的 `role` 字段说明
2. 在 `shared/auth_utils.py` 中添加角色验证逻辑
3. 在 GUI 中实现角色权限管理

---

## 最近更新和修复

### v2.1.0 (2026-01-06)

**新增功能：**
- ✅ 截图缩略图功能，提升历史记录浏览体验
- ✅ 音频文件拖拽上传功能
- ✅ 部门管理系统
- ✅ 用户角色系统（admin、dept_admin、user）
- ✅ 用户身份管理器
- ✅ 错误恢复机制
- ✅ 历史记录管理器

**问题修复：**
- ✅ 修复客户端状态显示"待登录"问题（添加 `user_id` 字段）
- ✅ 修复创建监控规则时清空规则表的问题
- ✅ 优化 WebSocket 登录处理逻辑
- ✅ 改进 GUI 客户端状态刷新机制

**技术改进：**
- ✅ 添加 Hypothesis 基于属性测试
- ✅ 优化数据库查询性能
- ✅ 改进错误处理和日志记录
- ✅ 增强配置管理功能

---

## 联系和支持

- 项目文档：查看 `docs/` 目录
- 使用说明：`使用说明.md`
- 功能简介：`功能简介.md`
- 打包指南：`打包.md`
- 集中数据库架构报告：`docs/集中数据库架构完成报告.md`
- MySQL 配置说明：`docs/MySQL数据库配置说明.md`

---

**版本**: v2.1.0
**最后更新**: 2026年1月6日
**状态**: ✅ 生产就绪