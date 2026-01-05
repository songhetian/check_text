"""
屏幕捕获组件
"""

import io
from typing import Optional, Tuple
from PIL import Image, ImageGrab
from shared.models import Region


class ScreenCapture:
    """屏幕捕获器"""

    def __init__(self):
        self._capture_region: Optional[Region] = None

    def capture_screen(self, region: Optional[Region] = None) -> Image.Image:
        """
        捕获屏幕内容

        Args:
            region: 可选的捕获区域，如果为None则使用设置的区域或全屏

        Returns:
            PIL Image对象
        """
        capture_region = region or self._capture_region

        if capture_region:
            # 捕获指定区域
            bbox = (
                capture_region.x,
                capture_region.y,
                capture_region.x + capture_region.width,
                capture_region.y + capture_region.height,
            )
            return ImageGrab.grab(bbox=bbox)
        else:
            # 捕获全屏
            return ImageGrab.grab()

    def set_capture_region(self, x: int, y: int, width: int, height: int) -> None:
        """
        设置捕获区域

        Args:
            x: 区域左上角X坐标
            y: 区域左上角Y坐标
            width: 区域宽度
            height: 区域高度
        """
        self._capture_region = Region(x=x, y=y, width=width, height=height)

    def clear_capture_region(self) -> None:
        """清除捕获区域设置，恢复全屏捕获"""
        self._capture_region = None

    def get_screen_size(self) -> Tuple[int, int]:
        """
        获取屏幕尺寸

        Returns:
            (width, height) 元组
        """
        screen = ImageGrab.grab()
        return screen.size

    def get_capture_region(self) -> Optional[Region]:
        """
        获取当前设置的捕获区域

        Returns:
            当前捕获区域或None
        """
        return self._capture_region

    def capture_to_bytes(
        self, region: Optional[Region] = None, format: str = "PNG", quality: int = 85
    ) -> bytes:
        """
        捕获屏幕并转换为字节数据

        Args:
            region: 可选的捕获区域
            format: 图像格式 (PNG, JPEG等)
            quality: JPEG质量 (1-100)

        Returns:
            图像字节数据
        """
        image = self.capture_screen(region)

        # 转换为字节
        buffer = io.BytesIO()
        if format.upper() == "JPEG":
            image.save(buffer, format=format, quality=quality)
        else:
            image.save(buffer, format=format)

        return buffer.getvalue()
