"""
监控客户端测试
"""

import pytest
from unittest.mock import Mock, patch
from PIL import Image

from client.monitoring_client import MonitoringClient
from shared.models import MonitorConfig, MonitorText, Region


class TestMonitoringClient:
    """监控客户端测试"""

    def setup_method(self):
        self.client = MonitoringClient("test_client", "测试用户")

    def test_initialization(self):
        """测试初始化"""
        assert self.client.client_id == "test_client"
        assert self.client.user_name == "测试用户"
        assert self.client.is_monitoring is False
        assert self.client.config is None

    def test_update_config(self):
        """测试更新配置"""
        monitor_texts = [
            MonitorText("1", "错误", "contains", True),
            MonitorText("2", "成功", "exact", True),
        ]

        config = MonitorConfig(
            monitor_texts=monitor_texts,
            scan_interval=3,
            scan_region=Region(0, 0, 800, 600),
            match_modes=["contains", "exact"],
        )

        self.client.update_config(config)

        assert self.client.config == config
        assert self.client.text_matcher.get_pattern_count() == 2
        assert self.client.screen_capture.get_capture_region() is not None

    def test_start_monitoring_without_config(self):
        """测试没有配置时启动监控"""
        result = self.client.start_monitoring()
        assert result is False
        assert self.client.is_monitoring is False

    def test_start_monitoring_with_config(self):
        """测试有配置时启动监控"""
        # 设置配置
        config = MonitorConfig(
            monitor_texts=[],
            scan_interval=5,
            scan_region=None,
            match_modes=["contains"],
        )
        self.client.update_config(config)

        # 启动监控
        result = self.client.start_monitoring()
        assert result is True
        assert self.client.is_monitoring is True

        # 停止监控
        self.client.stop_monitoring()
        assert self.client.is_monitoring is False

    def test_get_status(self):
        """测试获取状态"""
        status = self.client.get_status()

        assert isinstance(status, dict)
        assert status["client_id"] == "test_client"
        assert status["user_name"] == "测试用户"
        assert status["is_monitoring"] is False
        assert status["config_loaded"] is False

    @patch("client.monitoring_client.ScreenCapture.capture_screen")
    def test_test_capture(self, mock_capture):
        """测试屏幕捕获测试功能"""
        # 模拟屏幕捕获
        mock_image = Image.new("RGB", (100, 100), color="white")
        mock_capture.return_value = mock_image

        # 模拟capture_to_bytes方法
        with patch.object(
            self.client.screen_capture, "capture_to_bytes"
        ) as mock_capture_bytes:
            mock_capture_bytes.return_value = b"test_image_data"

            result = self.client.test_capture()
            assert result == b"test_image_data"

    def test_test_ocr(self):
        """测试OCR测试功能"""
        # 由于我们使用的是模拟OCR，这个测试应该能正常工作
        with patch.object(self.client.screen_capture, "capture_screen") as mock_capture:
            mock_image = Image.new("RGB", (200, 100), color="white")
            mock_capture.return_value = mock_image

            result = self.client.test_ocr()
            assert isinstance(result, list)

    def test_match_callback(self):
        """测试匹配回调功能"""
        callback_called = False
        match_event = None

        def test_callback(event):
            nonlocal callback_called, match_event
            callback_called = True
            match_event = event

        self.client.on_match_found = test_callback

        # 模拟匹配处理
        from shared.models import MatchEvent
        from datetime import datetime

        test_event = MatchEvent(
            client_id="test_client",
            user_name="测试用户",
            matched_text="测试匹配",
            original_text="这是测试匹配文字",
            timestamp=datetime.now(),
            screen_region=None,
            match_type="contains",
        )

        # 直接调用回调
        self.client.on_match_found(test_event)

        assert callback_called is True
        assert match_event == test_event
