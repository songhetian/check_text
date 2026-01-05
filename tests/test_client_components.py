"""
客户端组件单元测试
"""

import pytest
from PIL import Image
import io
from unittest.mock import Mock, patch

from client.screen_capture import ScreenCapture
from client.text_matcher import TextMatcher, Match
from client.screenshot_processor import ScreenshotProcessor
from shared.models import Region, MonitorText


class TestScreenCapture:
    """屏幕捕获器测试"""

    def setup_method(self):
        self.screen_capture = ScreenCapture()

    def test_set_capture_region(self):
        """测试设置捕获区域"""
        self.screen_capture.set_capture_region(100, 200, 300, 400)

        region = self.screen_capture.get_capture_region()
        assert region is not None
        assert region.x == 100
        assert region.y == 200
        assert region.width == 300
        assert region.height == 400

    def test_clear_capture_region(self):
        """测试清除捕获区域"""
        self.screen_capture.set_capture_region(100, 200, 300, 400)
        self.screen_capture.clear_capture_region()

        region = self.screen_capture.get_capture_region()
        assert region is None

    @patch("client.screen_capture.ImageGrab.grab")
    def test_capture_screen_full(self, mock_grab):
        """测试全屏捕获"""
        # 模拟屏幕捕获
        mock_image = Image.new("RGB", (1920, 1080), color="white")
        mock_grab.return_value = mock_image

        result = self.screen_capture.capture_screen()

        assert result == mock_image
        mock_grab.assert_called_once_with()

    @patch("client.screen_capture.ImageGrab.grab")
    def test_capture_screen_region(self, mock_grab):
        """测试区域捕获"""
        # 设置捕获区域
        self.screen_capture.set_capture_region(100, 200, 300, 400)

        # 模拟屏幕捕获
        mock_image = Image.new("RGB", (300, 400), color="white")
        mock_grab.return_value = mock_image

        result = self.screen_capture.capture_screen()

        assert result == mock_image
        # 验证调用参数
        expected_bbox = (100, 200, 400, 600)  # x, y, x+width, y+height
        mock_grab.assert_called_once_with(bbox=expected_bbox)

    @patch("client.screen_capture.ImageGrab.grab")
    def test_capture_to_bytes(self, mock_grab):
        """测试捕获为字节数据"""
        # 模拟屏幕捕获
        mock_image = Image.new("RGB", (100, 100), color="red")
        mock_grab.return_value = mock_image

        result = self.screen_capture.capture_to_bytes()

        assert isinstance(result, bytes)
        assert len(result) > 0


class TestTextMatcher:
    """文字匹配器测试"""

    def setup_method(self):
        self.text_matcher = TextMatcher()

    def test_add_pattern(self):
        """测试添加模式"""
        monitor_text = MonitorText(
            id="test1", text="测试文字", match_type="contains", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        assert self.text_matcher.get_pattern_count() == 1

    def test_remove_pattern(self):
        """测试移除模式"""
        monitor_text = MonitorText(
            id="test1", text="测试文字", match_type="contains", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        assert self.text_matcher.remove_pattern("test1") is True
        assert self.text_matcher.get_pattern_count() == 0
        assert self.text_matcher.remove_pattern("nonexistent") is False

    def test_contains_match(self):
        """测试包含匹配"""
        monitor_text = MonitorText(
            id="test1", text="错误", match_type="contains", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches("系统出现错误提示")

        assert len(matches) == 1
        assert matches[0].matched_content == "错误"
        assert matches[0].start_position == 4
        assert matches[0].end_position == 6

    def test_exact_match(self):
        """测试精确匹配"""
        monitor_text = MonitorText(
            id="test1", text="登录成功", match_type="exact", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)

        # 精确匹配
        matches = self.text_matcher.find_matches("登录成功")
        assert len(matches) == 1

        # 不匹配
        matches = self.text_matcher.find_matches("用户登录成功")
        assert len(matches) == 0

    def test_regex_match(self):
        """测试正则表达式匹配"""
        monitor_text = MonitorText(
            id="test1", text=r"\d+%", match_type="regex", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches("进度: 85% 完成")

        assert len(matches) == 1
        assert matches[0].matched_content == "85%"

    def test_validate_pattern(self):
        """测试模式验证"""
        # 有效模式
        assert self.text_matcher.validate_pattern("测试", "contains") is True
        assert self.text_matcher.validate_pattern("测试", "exact") is True
        assert self.text_matcher.validate_pattern(r"\d+", "regex") is True

        # 无效模式
        assert self.text_matcher.validate_pattern("", "contains") is False
        assert self.text_matcher.validate_pattern("测试", "invalid") is False
        assert self.text_matcher.validate_pattern("[", "regex") is False

    def test_update_patterns(self):
        """测试批量更新模式"""
        monitor_texts = [
            MonitorText("1", "文字1", "contains", True),
            MonitorText("2", "文字2", "exact", True),
        ]

        self.text_matcher.update_patterns(monitor_texts)
        assert self.text_matcher.get_pattern_count() == 2
        assert self.text_matcher.get_enabled_pattern_count() == 2

    def test_disabled_pattern(self):
        """测试禁用的模式"""
        monitor_text = MonitorText(
            id="test1", text="测试", match_type="contains", enabled=False
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches("这是测试文字")

        assert len(matches) == 0  # 禁用的模式不应该匹配


class TestScreenshotProcessor:
    """截图处理器测试"""

    def setup_method(self):
        self.screenshot_processor = ScreenshotProcessor()

    def test_capture_match_screenshot(self):
        """测试捕获匹配截图"""
        # 创建测试图像
        test_image = Image.new("RGB", (200, 100), color="blue")

        # 捕获整个图像
        screenshot_data = self.screenshot_processor.capture_match_screenshot(test_image)
        assert isinstance(screenshot_data, bytes)
        assert len(screenshot_data) > 0

    def test_capture_match_screenshot_with_region(self):
        """测试捕获指定区域截图"""
        # 创建测试图像
        test_image = Image.new("RGB", (200, 100), color="green")
        region = Region(x=50, y=25, width=100, height=50)

        # 捕获指定区域
        screenshot_data = self.screenshot_processor.capture_match_screenshot(
            test_image, region
        )
        assert isinstance(screenshot_data, bytes)
        assert len(screenshot_data) > 0

    def test_compress_screenshot(self):
        """测试截图压缩"""
        # 创建测试图像并转换为字节
        test_image = Image.new("RGB", (400, 300), color="red")
        buffer = io.BytesIO()
        test_image.save(buffer, format="PNG")
        original_data = buffer.getvalue()

        # 压缩截图
        compressed_data = self.screenshot_processor.compress_screenshot(
            original_data, quality=50
        )

        assert isinstance(compressed_data, bytes)
        assert len(compressed_data) > 0
        # 压缩后的数据通常应该更小（但不总是如此）

    def test_base64_encoding(self):
        """测试Base64编码解码"""
        # 创建测试数据
        test_data = b"test image data"

        # 编码
        encoded = self.screenshot_processor.encode_screenshot_base64(test_data)
        assert isinstance(encoded, str)
        assert len(encoded) > 0

        # 解码
        decoded = self.screenshot_processor.decode_screenshot_base64(encoded)
        assert decoded == test_data

    def test_create_thumbnail(self):
        """测试创建缩略图"""
        # 创建测试图像并转换为字节
        test_image = Image.new("RGB", (400, 300), color="yellow")
        buffer = io.BytesIO()
        test_image.save(buffer, format="PNG")
        original_data = buffer.getvalue()

        # 创建缩略图
        thumbnail_data = self.screenshot_processor.create_thumbnail(
            original_data, (100, 100)
        )

        assert isinstance(thumbnail_data, bytes)
        assert len(thumbnail_data) > 0

    def test_get_image_info(self):
        """测试获取图像信息"""
        # 创建测试图像并转换为字节
        test_image = Image.new("RGB", (300, 200), color="purple")
        buffer = io.BytesIO()
        test_image.save(buffer, format="PNG")
        image_data = buffer.getvalue()

        # 获取图像信息
        info = self.screenshot_processor.get_image_info(image_data)

        assert isinstance(info, dict)
        assert info["size"] == (300, 200)
        assert info["mode"] == "RGB"
        assert info["data_size"] == len(image_data)
