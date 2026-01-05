"""
截图处理器
"""

import io
import base64
import logging
from typing import Optional
from PIL import Image
from shared.models import Region


class ScreenshotProcessor:
    """截图处理器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def capture_match_screenshot(
        self, image: Image.Image, match_region: Optional[Region] = None
    ) -> bytes:
        """
        捕获匹配区域的截图

        Args:
            image: 原始屏幕图像
            match_region: 匹配区域，如果为None则使用整个图像

        Returns:
            截图字节数据
        """
        try:
            if match_region:
                # 裁剪到匹配区域
                bbox = (
                    match_region.x,
                    match_region.y,
                    match_region.x + match_region.width,
                    match_region.y + match_region.height,
                )
                cropped_image = image.crop(bbox)
            else:
                cropped_image = image

            # 转换为字节
            buffer = io.BytesIO()
            cropped_image.save(buffer, format="PNG")
            return buffer.getvalue()

        except Exception as e:
            self.logger.error(f"截图捕获失败: {e}")
            return b""

    def compress_screenshot(
        self, image_data: bytes, quality: int = 85, max_size: Optional[tuple] = None
    ) -> bytes:
        """
        压缩截图数据

        Args:
            image_data: 原始图像字节数据
            quality: JPEG压缩质量 (1-100)
            max_size: 最大尺寸 (width, height)，如果为None则不调整尺寸

        Returns:
            压缩后的字节数据
        """
        try:
            # 从字节数据创建图像
            image = Image.open(io.BytesIO(image_data))

            # 调整尺寸（如果指定）
            if max_size:
                image.thumbnail(max_size, Image.Resampling.LANCZOS)

            # 转换为RGB（JPEG不支持透明度）
            if image.mode in ("RGBA", "LA", "P"):
                rgb_image = Image.new("RGB", image.size, (255, 255, 255))
                if image.mode == "P":
                    image = image.convert("RGBA")
                rgb_image.paste(
                    image, mask=image.split()[-1] if image.mode == "RGBA" else None
                )
                image = rgb_image

            # 压缩保存
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=quality, optimize=True)

            compressed_data = buffer.getvalue()
            compression_ratio = (
                len(compressed_data) / len(image_data) if image_data else 1
            )

            self.logger.debug(f"截图压缩完成，压缩比: {compression_ratio:.2f}")
            return compressed_data

        except Exception as e:
            self.logger.error(f"截图压缩失败: {e}")
            return image_data  # 返回原始数据

    def encode_screenshot_base64(self, image_data: bytes) -> str:
        """
        将截图编码为Base64字符串

        Args:
            image_data: 图像字节数据

        Returns:
            Base64编码字符串
        """
        try:
            return base64.b64encode(image_data).decode("utf-8")
        except Exception as e:
            self.logger.error(f"Base64编码失败: {e}")
            return ""

    def decode_screenshot_base64(self, encoded_data: str) -> bytes:
        """
        从Base64字符串解码截图

        Args:
            encoded_data: Base64编码字符串

        Returns:
            图像字节数据
        """
        try:
            return base64.b64decode(encoded_data)
        except Exception as e:
            self.logger.error(f"Base64解码失败: {e}")
            return b""

    def save_screenshot(self, image_data: bytes, filepath: str) -> bool:
        """
        保存截图到文件

        Args:
            image_data: 图像字节数据
            filepath: 保存路径

        Returns:
            是否保存成功
        """
        try:
            with open(filepath, "wb") as f:
                f.write(image_data)

            self.logger.debug(f"截图保存成功: {filepath}")
            return True

        except Exception as e:
            self.logger.error(f"截图保存失败 {filepath}: {e}")
            return False

    def create_thumbnail(self, image_data: bytes, size: tuple = (150, 150)) -> bytes:
        """
        创建缩略图

        Args:
            image_data: 原始图像字节数据
            size: 缩略图尺寸 (width, height)

        Returns:
            缩略图字节数据
        """
        try:
            # 从字节数据创建图像
            image = Image.open(io.BytesIO(image_data))

            # 创建缩略图
            image.thumbnail(size, Image.Resampling.LANCZOS)

            # 转换为字节
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")

            return buffer.getvalue()

        except Exception as e:
            self.logger.error(f"缩略图创建失败: {e}")
            return b""

    def get_image_info(self, image_data: bytes) -> dict:
        """
        获取图像信息

        Args:
            image_data: 图像字节数据

        Returns:
            图像信息字典
        """
        try:
            image = Image.open(io.BytesIO(image_data))

            return {
                "size": image.size,
                "mode": image.mode,
                "format": image.format,
                "data_size": len(image_data),
            }

        except Exception as e:
            self.logger.error(f"获取图像信息失败: {e}")
            return {}
