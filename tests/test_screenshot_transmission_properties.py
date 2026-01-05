"""
截图传输属性测试
**Feature: screen-monitoring-system, Property 12: 截图传输完整性**
**验证需求: 需求 10.1, 10.2, 10.4**
"""

import pytest
import io
from PIL import Image
from hypothesis import given, strategies as st, assume, settings
from client.screenshot_processor import ScreenshotProcessor
from shared.models import Region


class TestScreenshotTransmissionProperties:
    """截图传输属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.screenshot_processor = ScreenshotProcessor()

    def _create_test_image(self, width: int, height: int, color: str = "red") -> bytes:
        """创建测试图像并返回字节数据"""
        image = Image.new("RGB", (width, height), color=color)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    @given(
        width=st.integers(min_value=10, max_value=1000),
        height=st.integers(min_value=10, max_value=1000),
        color=st.sampled_from(["red", "green", "blue", "white", "black"]),
    )
    @settings(max_examples=50)
    def test_screenshot_capture_integrity(self, width, height, color):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*图像尺寸和颜色，系统应当正确捕获和处理截图数据
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 创建测试图像
        test_image = Image.new("RGB", (width, height), color=color)

        # 捕获截图
        screenshot_data = self.screenshot_processor.capture_match_screenshot(test_image)

        # 验证截图数据不为空
        assert screenshot_data is not None
        assert len(screenshot_data) > 0

        # 验证截图数据是有效的图像
        try:
            captured_image = Image.open(io.BytesIO(screenshot_data))
            assert captured_image.size == (width, height)
            assert captured_image.mode == "RGB"
        except Exception as e:
            pytest.fail(f"截图数据无效: {e}")

    @given(
        image_width=st.integers(min_value=100, max_value=500),
        image_height=st.integers(min_value=100, max_value=500),
        region_x=st.integers(min_value=0, max_value=50),
        region_y=st.integers(min_value=0, max_value=50),
        region_width=st.integers(min_value=10, max_value=100),
        region_height=st.integers(min_value=10, max_value=100),
    )
    @settings(max_examples=30)
    def test_region_capture_accuracy(
        self, image_width, image_height, region_x, region_y, region_width, region_height
    ):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*图像和区域参数，系统应当准确捕获指定区域的截图
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 确保区域在图像范围内
        assume(region_x + region_width <= image_width)
        assume(region_y + region_height <= image_height)

        # 创建测试图像
        test_image = Image.new("RGB", (image_width, image_height), color="blue")

        # 定义捕获区域
        region = Region(
            x=region_x, y=region_y, width=region_width, height=region_height
        )

        # 捕获区域截图
        screenshot_data = self.screenshot_processor.capture_match_screenshot(
            test_image, region
        )

        # 验证截图数据
        assert screenshot_data is not None
        assert len(screenshot_data) > 0

        # 验证捕获的区域尺寸正确
        captured_image = Image.open(io.BytesIO(screenshot_data))
        assert captured_image.size == (region_width, region_height)

    @given(image_data=st.binary(min_size=100, max_size=10000))
    @settings(max_examples=50)
    def test_base64_encoding_roundtrip(self, image_data):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*图像数据，Base64编码和解码应当保持数据完整性
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 编码为Base64
        encoded_data = self.screenshot_processor.encode_screenshot_base64(image_data)

        # 验证编码结果
        assert encoded_data is not None
        assert isinstance(encoded_data, str)
        assert len(encoded_data) > 0

        # 解码回字节数据
        decoded_data = self.screenshot_processor.decode_screenshot_base64(encoded_data)

        # 验证往返一致性
        assert decoded_data == image_data

    @given(
        quality=st.integers(min_value=1, max_value=100),
        width=st.integers(min_value=50, max_value=300),
        height=st.integers(min_value=50, max_value=300),
    )
    @settings(max_examples=30)
    def test_compression_consistency(self, quality, width, height):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*压缩参数，系统应当正确压缩图像并保持可读性
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 创建测试图像数据
        original_data = self._create_test_image(width, height, "green")

        # 压缩图像
        compressed_data = self.screenshot_processor.compress_screenshot(
            original_data, quality=quality
        )

        # 验证压缩结果
        assert compressed_data is not None
        assert len(compressed_data) > 0

        # 验证压缩后的图像仍然可读
        try:
            compressed_image = Image.open(io.BytesIO(compressed_data))
            # 压缩可能会改变格式，但尺寸应该保持
            assert compressed_image.size == (width, height)
        except Exception as e:
            pytest.fail(f"压缩后的图像无法读取: {e}")

    @given(
        thumbnail_width=st.integers(min_value=10, max_value=200),
        thumbnail_height=st.integers(min_value=10, max_value=200),
        original_width=st.integers(min_value=100, max_value=500),
        original_height=st.integers(min_value=100, max_value=500),
    )
    @settings(max_examples=30)
    def test_thumbnail_creation_consistency(
        self, thumbnail_width, thumbnail_height, original_width, original_height
    ):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*缩略图尺寸，系统应当正确创建缩略图并保持比例
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 创建原始图像数据
        original_data = self._create_test_image(
            original_width, original_height, "yellow"
        )

        # 创建缩略图
        thumbnail_data = self.screenshot_processor.create_thumbnail(
            original_data, size=(thumbnail_width, thumbnail_height)
        )

        # 验证缩略图数据
        assert thumbnail_data is not None
        assert len(thumbnail_data) > 0

        # 验证缩略图图像
        try:
            thumbnail_image = Image.open(io.BytesIO(thumbnail_data))

            # 缩略图尺寸应该不超过指定尺寸
            assert thumbnail_image.width <= thumbnail_width
            assert thumbnail_image.height <= thumbnail_height

            # 验证比例保持（允许小的误差）
            original_ratio = original_width / original_height
            thumbnail_ratio = thumbnail_image.width / thumbnail_image.height
            ratio_diff = abs(original_ratio - thumbnail_ratio)
            assert ratio_diff < 0.15  # 允许15%的比例误差

        except Exception as e:
            pytest.fail(f"缩略图无效: {e}")

    @given(
        width=st.integers(min_value=10, max_value=300),
        height=st.integers(min_value=10, max_value=300),
    )
    @settings(max_examples=30)
    def test_image_info_accuracy(self, width, height):
        """
        **Feature: screen-monitoring-system, Property 12: 截图传输完整性**
        *对于任何*图像，系统应当正确获取图像信息
        **验证需求: 需求 10.1, 10.2, 10.4**
        """
        # 创建测试图像数据
        image_data = self._create_test_image(width, height, "purple")

        # 获取图像信息
        image_info = self.screenshot_processor.get_image_info(image_data)

        # 验证图像信息
        assert isinstance(image_info, dict)
        assert "size" in image_info
        assert "mode" in image_info
        assert "data_size" in image_info

        # 验证尺寸信息正确
        assert image_info["size"] == (width, height)
        assert image_info["mode"] == "RGB"
        assert image_info["data_size"] == len(image_data)
