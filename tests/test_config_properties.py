"""
配置管理属性测试
**Feature: screen-monitoring-system, Property 6: 输入验证保护**
**验证需求: 需求 3.4, 8.3**
"""

import pytest
import tempfile
import shutil
from hypothesis import given, strategies as st, assume
from shared.config import ConfigManager


class TestConfigManagerProperties:
    """配置管理器属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_manager = ConfigManager(self.temp_dir)

    def teardown_method(self):
        """测试后清理"""
        shutil.rmtree(self.temp_dir)

    @given(
        port=st.one_of(
            st.integers(min_value=-1000, max_value=0),  # 负数和0
            st.integers(min_value=65536, max_value=100000),  # 超出范围
            st.text(),  # 非数字类型
            st.none(),  # None值
        )
    )
    def test_invalid_port_rejection(self, port):
        """
        **Feature: screen-monitoring-system, Property 6: 输入验证保护**
        *对于任何*无效端口配置输入，系统应当拒绝输入并保持当前有效配置不变
        **验证需求: 需求 3.4, 8.3**
        """
        # 获取当前有效配置
        original_config = self.config_manager.load_config("test_invalid_port")
        original_port = original_config["server"]["port"]

        # 创建包含无效端口的配置
        invalid_config = original_config.copy()
        invalid_config["server"]["port"] = port

        # 验证配置应该被拒绝
        is_valid = self.config_manager.validate_config(invalid_config)
        assert is_valid is False

        # 验证原配置保持不变
        current_config = self.config_manager.load_config("test_invalid_port")
        assert current_config["server"]["port"] == original_port

    @given(
        scan_interval=st.one_of(
            st.integers(min_value=-10, max_value=0),  # 负数和0
            st.integers(min_value=11, max_value=100),  # 超出范围
            st.floats(),  # 浮点数
            st.text(),  # 非数字类型
        )
    )
    def test_invalid_scan_interval_rejection(self, scan_interval):
        """
        **Feature: screen-monitoring-system, Property 6: 输入验证保护**
        *对于任何*无效扫描间隔配置输入，系统应当拒绝输入并保持当前有效配置不变
        **验证需求: 需求 3.4, 8.3**
        """
        # 跳过有效的扫描间隔值
        if isinstance(scan_interval, int) and 1 <= scan_interval <= 10:
            assume(False)

        # 获取当前有效配置
        original_config = self.config_manager.load_config("test_invalid_interval")
        original_interval = original_config["client"]["scan_interval"]

        # 创建包含无效扫描间隔的配置
        invalid_config = original_config.copy()
        invalid_config["client"]["scan_interval"] = scan_interval

        # 验证配置应该被拒绝
        is_valid = self.config_manager.validate_config(invalid_config)
        assert is_valid is False

        # 验证原配置保持不变
        current_config = self.config_manager.load_config("test_invalid_interval")
        assert current_config["client"]["scan_interval"] == original_interval

    @given(
        volume=st.one_of(
            st.integers(min_value=-100, max_value=-1),  # 负数
            st.integers(min_value=101, max_value=1000),  # 超出范围
            st.floats(),  # 浮点数
            st.text(),  # 非数字类型
        )
    )
    def test_invalid_volume_rejection(self, volume):
        """
        **Feature: screen-monitoring-system, Property 6: 输入验证保护**
        *对于任何*无效音量配置输入，系统应当拒绝输入并保持当前有效配置不变
        **验证需求: 需求 3.4, 8.3**
        """
        # 跳过有效的音量值
        if isinstance(volume, int) and 0 <= volume <= 100:
            assume(False)

        # 获取当前有效配置
        original_config = self.config_manager.load_config("test_invalid_volume")
        original_volume = original_config["audio"]["volume"]

        # 创建包含无效音量的配置
        invalid_config = original_config.copy()
        invalid_config["audio"]["volume"] = volume

        # 验证配置应该被拒绝
        is_valid = self.config_manager.validate_config(invalid_config)
        assert is_valid is False

        # 验证原配置保持不变
        current_config = self.config_manager.load_config("test_invalid_volume")
        assert current_config["audio"]["volume"] == original_volume

    @given(
        missing_keys=st.lists(
            st.sampled_from(["server", "client", "monitor", "audio", "logging"]),
            min_size=1,
            max_size=5,
            unique=True,
        )
    )
    def test_missing_required_keys_rejection(self, missing_keys):
        """
        **Feature: screen-monitoring-system, Property 6: 输入验证保护**
        *对于任何*缺少必需键的配置输入，系统应当拒绝输入并保持当前有效配置不变
        **验证需求: 需求 3.4, 8.3**
        """
        # 获取当前有效配置
        original_config = self.config_manager.load_config("test_missing_keys")

        # 创建缺少必需键的配置
        incomplete_config = original_config.copy()
        for key in missing_keys:
            if key in incomplete_config:
                del incomplete_config[key]

        # 验证配置应该被拒绝
        is_valid = self.config_manager.validate_config(incomplete_config)
        assert is_valid is False

        # 验证原配置保持不变
        current_config = self.config_manager.load_config("test_missing_keys")
        for key in ["server", "client", "monitor", "audio", "logging"]:
            assert key in current_config

    @given(
        valid_port=st.integers(min_value=1, max_value=65535),
        valid_interval=st.integers(min_value=1, max_value=10),
        valid_volume=st.integers(min_value=0, max_value=100),
    )
    def test_valid_config_acceptance(self, valid_port, valid_interval, valid_volume):
        """
        **Feature: screen-monitoring-system, Property 6: 输入验证保护**
        *对于任何*有效配置输入，系统应当接受输入并正确保存配置
        **验证需求: 需求 3.4, 8.3**
        """
        # 创建有效配置
        valid_config = {
            "server": {"host": "0.0.0.0", "port": valid_port, "max_clients": 50},
            "client": {
                "scan_interval": valid_interval,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains", "exact", "regex"]},
            "audio": {
                "enabled": True,
                "volume": valid_volume,
                "notification_interval": 5,
            },
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5,
            },
        }

        # 验证配置应该被接受
        is_valid = self.config_manager.validate_config(valid_config)
        assert is_valid is True

        # 保存并重新加载配置
        save_success = self.config_manager.save_config(valid_config, "test_valid")
        assert save_success is True

        loaded_config = self.config_manager.load_config("test_valid")
        assert loaded_config["server"]["port"] == valid_port
        assert loaded_config["client"]["scan_interval"] == valid_interval
        assert loaded_config["audio"]["volume"] == valid_volume
