"""
配置管理单元测试
"""

import pytest
import json
import tempfile
import shutil
from pathlib import Path
from shared.config import ConfigManager


class TestConfigManager:
    """配置管理器测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_manager = ConfigManager(self.temp_dir)

    def teardown_method(self):
        """测试后清理"""
        shutil.rmtree(self.temp_dir)

    def test_default_config_creation(self):
        """测试默认配置创建"""
        config = self.config_manager.load_config("test")

        assert "server" in config
        assert "client" in config
        assert "monitor" in config
        assert "audio" in config
        assert "logging" in config

        # 验证默认值
        assert config["server"]["port"] == 8765
        assert config["client"]["scan_interval"] == 3
        assert config["audio"]["volume"] == 50

    def test_config_save_and_load(self):
        """测试配置保存和加载"""
        test_config = {
            "server": {"host": "localhost", "port": 9999, "max_clients": 10},
            "client": {
                "scan_interval": 5,
                "auto_discover": False,
                "port_range": [8000, 8500],
            },
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {"enabled": False, "volume": 30, "notification_interval": 3},
            "logging": {
                "level": "DEBUG",
                "max_file_size": 10485760,
                "max_backup_count": 3,
            },
        }

        # 保存配置
        success = self.config_manager.save_config(test_config, "test_save")
        assert success is True

        # 加载配置
        loaded_config = self.config_manager.load_config("test_save")

        assert loaded_config["server"]["port"] == 9999
        assert loaded_config["client"]["scan_interval"] == 5
        assert loaded_config["audio"]["volume"] == 30

    def test_config_validation_valid(self):
        """测试有效配置验证"""
        valid_config = {
            "server": {"host": "0.0.0.0", "port": 8080, "max_clients": 50},
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains", "exact"]},
            "audio": {"enabled": True, "volume": 75, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
        }

        assert self.config_manager.validate_config(valid_config) is True

    def test_config_validation_invalid_port(self):
        """测试无效端口配置验证"""
        invalid_config = {
            "server": {"host": "0.0.0.0", "port": 70000, "max_clients": 50},  # 无效端口
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {"enabled": True, "volume": 50, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
        }

        assert self.config_manager.validate_config(invalid_config) is False

    def test_config_validation_invalid_scan_interval(self):
        """测试无效扫描间隔配置验证"""
        invalid_config = {
            "server": {"host": "0.0.0.0", "port": 8080, "max_clients": 50},
            "client": {
                "scan_interval": 15,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },  # 无效间隔
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {"enabled": True, "volume": 50, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
        }

        assert self.config_manager.validate_config(invalid_config) is False

    def test_config_validation_invalid_volume(self):
        """测试无效音量配置验证"""
        invalid_config = {
            "server": {"host": "0.0.0.0", "port": 8080, "max_clients": 50},
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {
                "enabled": True,
                "volume": 150,
                "notification_interval": 5,
            },  # 无效音量
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
        }

        assert self.config_manager.validate_config(invalid_config) is False

    def test_config_validation_missing_keys(self):
        """测试缺少必需键的配置验证"""
        incomplete_config = {
            "server": {"host": "0.0.0.0", "port": 8080},
            "client": {"scan_interval": 3},
            # 缺少 monitor, audio, logging
        }

        assert self.config_manager.validate_config(incomplete_config) is False

    def test_user_config_operations(self):
        """测试用户配置操作"""
        user_config = {
            "user_name": "测试用户",
            "last_login": "2024-01-01T12:00:00",
            "preferences": {"theme": "dark", "language": "zh-CN"},
        }

        # 保存用户配置
        success = self.config_manager.save_user_config(user_config)
        assert success is True

        # 加载用户配置
        loaded_user_config = self.config_manager.load_user_config()

        assert loaded_user_config["user_name"] == "测试用户"
        assert loaded_user_config["preferences"]["theme"] == "dark"

    def test_config_backup_on_save(self):
        """测试保存时创建备份"""
        # 首次保存 - 使用有效的配置结构
        config1 = {
            "server": {"host": "localhost", "port": 8080, "max_clients": 50},
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {"enabled": True, "volume": 50, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
            "test": "config1",
        }
        self.config_manager.save_config(config1, "backup_test")

        # 再次保存，应该创建备份
        config2 = {
            "server": {"host": "localhost", "port": 8080, "max_clients": 50},
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains"]},
            "audio": {"enabled": True, "volume": 50, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
            "test": "config2",
        }
        self.config_manager.save_config(config2, "backup_test")

        # 检查备份文件是否存在
        backup_file = Path(self.temp_dir) / "backup_test.json.bak"
        assert backup_file.exists()

        # 验证当前配置
        current_config = self.config_manager.load_config("backup_test")
        assert current_config["test"] == "config2"

    def test_load_nonexistent_config(self):
        """测试加载不存在的配置文件"""
        config = self.config_manager.load_config("nonexistent")

        # 应该返回默认配置
        assert config == self.config_manager.default_config

    def test_corrupted_config_file(self):
        """测试损坏的配置文件处理"""
        # 创建损坏的JSON文件
        corrupted_file = Path(self.temp_dir) / "corrupted.json"
        with open(corrupted_file, "w") as f:
            f.write("{ invalid json content")

        # 尝试加载损坏的配置
        config = self.config_manager.load_config("corrupted")

        # 应该返回默认配置
        assert config == self.config_manager.default_config
