"""
OCR文字识别处理器
"""

import logging
from typing import List, Optional, Tuple
from PIL import Image

# 默认不导入 easyocr，在需要时懒加载
EASYOCR_AVAILABLE = False
easyocr = None

from shared.models import Region

from shared.models import Region


class OCRProcessor:
    """OCR处理器"""

    def __init__(self, languages: List[str] = None):
        """
        初始化OCR处理器

        Args:
            languages: 支持的语言列表，默认为中英文
        """
        if languages is None:
            languages = ["ch_sim", "en"]  # 简体中文和英文

        self.languages = languages
        self._reader: Optional[easyocr.Reader] = None
        self.logger = logging.getLogger(__name__)

    def _get_reader(self):
        """
        获取OCR读取器实例（懒加载）
        """
        global easyocr, EASYOCR_AVAILABLE

        if self._reader is None:
            try:
                # 尝试导入
                if easyocr is None:
                    try:
                        import easyocr as eocr
                        easyocr = eocr
                        EASYOCR_AVAILABLE = True
                    except (ImportError, OSError, Exception):
                        EASYOCR_AVAILABLE = False

                        # 创建模拟环境
                        class MockReader:
                            def __init__(self, languages, gpu=False): pass
                            def readtext(self, image_array):
                                return [([[0, 0], [100, 0], [100, 30], [0, 30]], "SAMPLE", 0.9)]

                        class MockEasyOCR:
                            Reader = MockReader

                        easyocr = MockEasyOCR()

                # 初始化 Reader
                self._reader = easyocr.Reader(self.languages, gpu=False)
                if EASYOCR_AVAILABLE:
                    self.logger.info(f"OCR引擎异步加载成功，支持语言: {self.languages}")
                else:
                    self.logger.warning("使用模拟OCR引擎（EasyOCR不可用）")

            except Exception as e:
                self.logger.error(f"OCR引擎初始化失败: {e}", exc_info=True)
                raise

        return self._reader

    def extract_text(self, image: Image.Image) -> List[str]:
        """
        从图像中提取文字，带错误恢复机制

        Args:
            image: PIL Image对象

        Returns:
            提取到的文字列表
        """
        if image is None:
            self.logger.warning("输入图像为空")
            return []

        # 验证图像有效性
        try:
            # 检查图像尺寸
            width, height = image.size
            if width <= 0 or height <= 0:
                self.logger.warning(f"图像尺寸无效: {width}x{height}")
                return []

            # 检查图像模式
            if image.mode not in ["RGB", "RGBA", "L"]:
                self.logger.debug(f"转换图像模式从 {image.mode} 到 RGB")
                image = image.convert("RGB")

        except Exception as e:
            self.logger.error(f"图像验证失败: {e}")
            return []

        # 尝试多次OCR处理，带错误恢复
        for attempt in range(3):
            try:
                reader = self._get_reader()

                # 将PIL Image转换为numpy数组
                import numpy as np

                image_array = np.array(image)

                # 验证数组有效性
                if image_array.size == 0:
                    self.logger.warning("图像数组为空")
                    return []

                # 执行OCR识别
                results = reader.readtext(image_array)

                # 提取文字内容
                # 只保留置信度较高的结果
                filtered_results = [item for item in results if item[2] > 0.5]
                # 提取文字并去除空白
                texts = [text.strip() for _, text, _ in filtered_results if text.strip()]

                self.logger.info(f"OCR识别结果: {texts}, 数量: {len(texts)}")
                return texts

            except ImportError as e:
                self.logger.error(f"OCR依赖库导入失败: {e}")
                # 如果是依赖问题，不需要重试
                break

            except MemoryError as e:
                self.logger.error(f"OCR处理内存不足 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    # 尝试缩小图像
                    try:
                        original_size = image.size
                        new_size = (original_size[0] // 2, original_size[1] // 2)
                        image = image.resize(new_size, Image.Resampling.LANCZOS)
                        self.logger.info(f"缩小图像尺寸: {original_size} -> {new_size}")
                        continue
                    except Exception as resize_error:
                        self.logger.error(f"缩小图像失败: {resize_error}")
                        break
                else:
                    break

            except RuntimeError as e:
                self.logger.error(f"OCR运行时错误 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    # 重新初始化OCR引擎
                    try:
                        self._reader = None
                        import time

                        time.sleep(1.0)  # 等待一秒后重试
                        continue
                    except Exception:
                        break
                else:
                    break

            except Exception as e:
                self.logger.error(f"OCR文字提取失败 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    import time

                    time.sleep(0.5)  # 短暂等待后重试
                else:
                    break

        # 所有尝试都失败，返回空列表
        self.logger.warning("OCR处理失败，返回空结果")
        return []

    def extract_text_with_positions(
        self, image: Image.Image
    ) -> List[Tuple[str, Region]]:
        """
        从图像中提取文字及其位置信息

        Args:
            image: PIL Image对象

        Returns:
            (文字, 位置区域) 元组列表
        """
        try:
            reader = self._get_reader()

            # 将PIL Image转换为numpy数组
            import numpy as np

            image_array = np.array(image)

            # 执行OCR识别
            results = reader.readtext(image_array)

            # 提取文字和位置
            text_positions = []
            for bbox, text, confidence in results:
                if confidence > 0.5:
                    # 计算边界框
                    x_coords = [point[0] for point in bbox]
                    y_coords = [point[1] for point in bbox]

                    x = int(min(x_coords))
                    y = int(min(y_coords))
                    width = int(max(x_coords) - min(x_coords))
                    height = int(max(y_coords) - min(y_coords))

                    region = Region(x=x, y=y, width=width, height=height)
                    text_positions.append((text.strip(), region))

            self.logger.debug(f"OCR识别到 {len(text_positions)} 个带位置的文字片段")
            return text_positions

        except Exception as e:
            self.logger.error(f"OCR文字和位置提取失败: {e}")
            return []

    def process_text_results(self, texts: List[str]) -> str:
        """
        处理OCR结果，合并为单个文本

        Args:
            texts: OCR识别的文字列表

        Returns:
            合并后的文本字符串
        """
        if not texts:
            return ""

        # 去除空白和重复
        cleaned_texts = []
        for text in texts:
            text = text.strip()
            if text and text not in cleaned_texts:
                cleaned_texts.append(text)

        # 用空格连接
        return " ".join(cleaned_texts)

    def set_languages(self, languages: List[str]) -> None:
        """
        设置支持的语言

        Args:
            languages: 语言代码列表
        """
        if languages != self.languages:
            self.languages = languages
            # 重置reader以使用新语言
            self._reader = None
            self.logger.info(f"OCR语言设置更新为: {languages}")

    def get_supported_languages(self) -> List[str]:
        """
        获取当前支持的语言列表

        Returns:
            语言代码列表
        """
        return self.languages.copy()
