# AGENTS.md - 屏幕监控系统开发指南

## 项目概述

这是一个基于Python的实时屏幕文字监控系统，采用C/S架构，支持多客户端连接、OCR文字识别、关键词报警和远程管理。

- **架构**: 客户端-服务器架构
- **GUI框架**: tkinter + ttk
- **通信协议**: WebSocket
- **OCR引擎**: EasyOCR
- **数据库**: MySQL 8.0+
- **测试框架**: pytest
- **打包工具**: PyInstaller

---

## 🚀 构建和测试命令

### 环境准备
```bash
# 安装依赖
pip install -r requirements.txt

# 初始化数据库
python scripts/setup_db.py
```

### 开发运行
```bash
# 启动服务器
python server/server_gui.py
# 或
python server/main.py

# 启动客户端
python client/client_gui.py
# 或
python client/main.py
```

### 测试命令
```bash
# 运行所有测试
python -m pytest

# 运行特定测试文件
python -m pytest tests/test_config.py

# 运行单个测试方法
python -m pytest tests/test_monitoring_client.py::TestMonitoringClient::test_initialization

# 运行特定标记的测试
python -m pytest -m unit          # 单元测试
python -m pytest -m integration   # 集成测试
python -m pytest -m property      # 属性测试

# 详细输出
python -m pytest -v

# 显示简短的错误回溯
python -m pytest --tb=short

# 生成覆盖率报告 (如果安装了 pytest-cov)
python -m pytest --cov=shared --cov=client --cov=server
```

### 打包命令
```bash
# 打包服务端
pyinstaller --noconfirm --onedir --windowed --name "监控管理后台" ^
--add-data "shared;shared" --add-data "server;server" --add-data "config;config" ^
--add-data "scripts/init_db.sql;scripts" server/server_gui.py

# 打包客户端
pyinstaller --noconfirm --onedir --windowed --name "屏幕监控客户端" ^
--add-data "shared;shared" --add-data "client;client" --add-data "config;config" ^
client/client_gui.py
```

---

## 📋 代码风格指南

### 导入顺序和格式
```python
# 标准库导入
import sys
import os
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

# 第三方库导入
import pytest
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import ttk

# 本地模块导入
from shared.models import MonitorConfig, MatchEvent
from shared.utils import get_app_dir, generate_id
from client.monitoring_client import MonitoringClient
```

### 类型注解规范
- 所有函数参数和返回值必须使用类型注解
- 使用 `Optional[T]` 表示可选类型
- 使用 `List[T]`, `Dict[K, V]` 表示容器类型
- 使用 `Union[T1, T2]` 表示联合类型

```python
from typing import Optional, List, Dict, Any, Union

def process_data(
    data: List[str], 
    config: Dict[str, Any], 
    retry_count: int = 3
) -> Optional[bool]:
    """处理数据并返回结果"""
    pass
```

### 命名约定

#### 文件和目录命名
- 使用小写字母和下划线: `monitoring_client.py`
- 测试文件以 `test_` 开头: `test_config.py`
- 配置文件以 `_config.py` 或 `.json` 结尾

#### 变量和函数命名
```python
# 变量和函数: snake_case
scan_interval = 3
def get_capture_region() -> Optional[Region]:
    pass

# 类名: PascalCase  
class MonitoringClient:
    pass

# 常量: UPPER_CASE
DEFAULT_PORT = 8765
MAX_CLIENTS = 50

# 私有成员: 单下划线前缀
class ServerGUI:
    def __init__(self):
        self._logger = logging.getLogger(__name__)
        self._is_running = False
```

### 类定义规范
```python
"""模块文档字符串"""

import logging
from typing import Optional, List
from dataclasses import dataclass

class MonitoringClient:
    """监控客户端类
    
    负责屏幕截图、OCR识别和文字匹配
    """
    
    def __init__(self, client_id: str, user_name: str):
        """初始化监控客户端
        
        Args:
            client_id: 客户端唯一标识
            user_name: 用户名
        """
        self.client_id = client_id
        self.user_name = user_name
        self.logger = logging.getLogger(__name__)
    
    def start_monitoring(self) -> bool:
        """开始监控
        
        Returns:
            启动是否成功
        """
        pass
```

### 错误处理规范

#### 异常处理模式
```python
def load_config(self, config_name: str) -> Dict[str, Any]:
    """加载配置文件，带错误恢复机制"""
    config_file = self.config_dir / f"{config_name}.json"
    
    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config = json.load(f)
        self.logger.info(f"成功加载配置文件: {config_file}")
        return config
        
    except FileNotFoundError:
        self.logger.warning(f"配置文件不存在: {config_file}")
        return self.default_config.copy()
        
    except json.JSONDecodeError as e:
        self.logger.error(f"配置文件JSON格式错误: {e}")
        raise ConfigError(f"Invalid JSON in {config_file}: {e}")
        
    except (IOError, OSError, PermissionError) as e:
        self.logger.error(f"读取配置文件失败: {e}")
        raise
```

#### 自定义异常
```python
class ConfigError(Exception):
    """配置相关异常"""
    pass

class MonitoringError(Exception):
    """监控相关异常"""
    pass
```

### 日志记录规范
```python
import logging

class MyClass:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def some_method(self):
        self.logger.debug("调试信息")
        self.logger.info("一般信息")
        self.logger.warning("警告信息")
        self.logger.error("错误信息")
        self.logger.critical("严重错误信息")
```

### 测试编写规范

#### 测试类结构
```python
class TestMonitoringClient:
    """监控客户端测试"""
    
    def setup_method(self):
        """每个测试方法前的设置"""
        self.client = MonitoringClient("test_client", "测试用户")
    
    def teardown_method(self):
        """每个测试方法后的清理"""
        pass
    
    def test_initialization(self):
        """测试初始化"""
        assert self.client.client_id == "test_client"
        assert self.client.user_name == "测试用户"
        assert self.client.is_monitoring is False
```

#### 测试方法命名
- 使用描述性的方法名: `test_config_save_and_load`
- 测试边界条件: `test_invalid_port_number_raises_error`
- 测试异常情况: `test_missing_config_file_uses_default`

#### Mock使用规范
```python
from unittest.mock import Mock, patch, MagicMock

@patch('client.monitoring_client.ScreenCapture')
def test_screen_capture_integration(self, mock_screen_capture):
    """测试屏幕截图集成"""
    mock_capture_instance = Mock()
    mock_screen_capture.return_value = mock_capture_instance
    
    client = MonitoringClient("test", "user")
    client.start_monitoring()
    
    mock_capture_instance.capture_screen.assert_called_once()
```

### 数据模型规范

#### 使用dataclass
```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List

@dataclass
class MatchEvent:
    """匹配事件"""
    client_id: str
    user_name: str
    matched_text: str
    original_text: str
    timestamp: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return asdict(self)
```

### 配置管理规范
- 使用JSON格式存储配置
- 配置验证和自动修复
- 支持配置文件热重载
- 错误恢复机制

### 数据库操作规范
- 使用参数化查询防止SQL注入
- 事务处理确保数据一致性
- 连接池管理
- 错误处理和重试机制

### 安全编码规范
- 输入验证和清理
- 敏感信息不记录到日志
- 文件路径验证
- 权限检查

### 性能优化指南
- OCR操作异步执行
- 图片缓存和压缩
- WebSocket消息批处理
- 数据库查询优化

---

## 🎯 开发最佳实践

1. **先写测试，再实现功能** (TDD)
2. **保持函数单一职责**，每个函数不超过50行
3. **使用类型注解**提高代码可读性
4. **异常处理要具体**，避免裸露的except
5. **日志信息要详细**，便于问题排查
6. **配置要可验证**，支持自动修复
7. **资源要及时释放**，使用上下文管理器
8. **代码重复要抽象**，提取公共函数

---

## 🔧 开发工具配置

### VSCode推荐插件
- Python
- Pylance
- Python Docstring Generator
- GitLens

### Git提交规范
```
feat: 新功能
fix: 修复bug
docs: 文档更新
style: 代码格式调整
refactor: 代码重构
test: 测试相关
chore: 构建过程或辅助工具的变动
```

---

## 📝 注意事项

1. **测试隔离**: 每个测试应该是独立的，不依赖其他测试的状态
2. **Mock边界**: 只mock外部依赖，不mock被测试的对象
3. **异常测试**: 确保测试所有异常路径
4. **性能测试**: 关键功能要包含性能测试
5. **集成测试**: 确保组件间的集成正常工作