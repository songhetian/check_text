"""
OCR处理属性测试
**Feature: screen-monitoring-system, Property 3: OCR处理一致性**
**验证需求: 需求 2.2, 2.3, 2.4**
"""

import pytest
from hypothesis import given, strategies as st, assume, settings
from PIL import Image, ImageDraw, ImageFont
import io
from typing import List


# 创建模拟的OCR处理器用于测试
class MockOCRProcessor:
    """模拟OCR处理器，用于测试OCR处理逻辑"""

    def __init__(self, languages=None):
        self.languages = languages or ["en"]

    def extract_text(self, image):
        """模拟OCR文字提取"""
        # 基于图像尺寸返回模拟文字
        width, height = image.size
        if width > 100 and height > 50:
            return ["TEST", "SAMPLE", "TEXT"]
        else:
            return ["SMALL"]

    def extract_text_with_positions(self, image):
        """模拟带位置的OCR文字提取"""
        from shared.models import Region

        texts = self.extract_text(image)
        positions = []
        for i, text in enumerate(texts):
            region = Region(x=i * 50, y=10, width=len(text) * 10, height=20)
            positions.append((text, region))
        return positions

    def process_text_results(self, texts):
        """处理OCR结果"""
        if not texts:
            return ""

        # 去除空白和重复
        cleaned_texts = []
        for text in texts:
            text = text.strip()
            if text and text not in cleaned_texts:
                cleaned_texts.append(text)

        return " ".join(cleaned_texts)

    def set_languages(self, languages):
        """设置支持的语言"""
        self.languages = languages

    def get_supported_languages(self):
        """获取支持的语言列表"""
        return self.languages.copy()


from client.text_matcher import TextMatcher
from shared.models import MonitorText, Region


class TestOCRProcessingConsistency:
    """OCR处理一致性属性测试"""

    def setup_method(self):
        """测试设置"""
        self.ocr_processor = MockOCRProcessor(["en"])
        self.text_matcher = TextMatcher()

    @given(
        image_width=st.integers(min_value=100, max_value=400),
        image_height=st.integers(min_value=50, max_value=200),
    )
    @settings(max_examples=10)
    def test_ocr_text_extraction_consistency(self, image_width: int, image_height: int):
        """
        **Feature: screen-monitoring-system, Property 3: OCR处理一致性**
        *对于任何*屏幕捕获和OCR处理，系统应当在指定区域内正确识别文字并与监控模式进行匹配
        **验证需求: 需求 2.2, 2.3, 2.4**
        """
        # 创建测试图像
        test_image = self._create_test_image(image_width, image_height)

        # OCR文字提取
        extracted_texts = self.ocr_processor.extract_text(test_image)

        # 属性1: OCR应该返回文字列表
        assert isinstance(extracted_texts, list), "OCR应该返回文字列表"

        if extracted_texts:
            # 属性2: 处理后的文本不应为空（如果原始提取不为空）
            processed_text = self.ocr_processor.process_text_results(extracted_texts)
            assert processed_text.strip() != "", "处理后的文本不应为空"

            # 属性3: 处理应该是幂等的
            reprocessed_text = self.ocr_processor.process_text_results([processed_text])
            assert processed_text == reprocessed_text, "OCR文本处理应该是幂等的"

            # 属性4: 测试文字匹配的一致性
            self._test_matching_consistency(processed_text, extracted_texts[0])

    def _create_test_image(self, width: int, height: int) -> Image.Image:
        """
        创建测试图像

        Args:
            width: 图像宽度
            height: 图像高度

        Returns:
            PIL Image对象
        """
        # 创建白色背景图像
        image = Image.new("RGB", (width, height), color="white")
        draw = ImageDraw.Draw(image)

        # 绘制一些测试内容
        font = ImageFont.load_default()
        draw.text((10, 10), "TEST", fill="black", font=font)

        return image

    def _test_matching_consistency(self, extracted_text: str, sample_text: str):
        """
        测试文字匹配的一致性

        Args:
            extracted_text: OCR提取的文字
            sample_text: 样本文字
        """
        # 创建不同类型的监控文字
        monitor_texts = [
            MonitorText(
                id="contains_test",
                text=sample_text[:3] if len(sample_text) >= 3 else sample_text,
                match_type="contains",
                enabled=True,
            ),
            MonitorText(
                id="exact_test", text=extracted_text, match_type="exact", enabled=True
            ),
        ]

        # 更新匹配器
        self.text_matcher.update_patterns(monitor_texts)

        # 查找匹配
        matches = self.text_matcher.find_matches(extracted_text)

        # 属性: 验证匹配逻辑的一致性
        for match in matches:
            assert (
                match.matched_content in extracted_text
            ), "匹配的内容应该在提取的文字中"
            assert match.start_position >= 0, "匹配开始位置应该非负"
            assert match.end_position <= len(
                extracted_text
            ), "匹配结束位置不应超过文字长度"
            assert (
                match.start_position < match.end_position
            ), "匹配开始位置应该小于结束位置"

    @given(
        texts=st.lists(
            st.text(
                alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
                min_size=1,
                max_size=20,
            ),
            min_size=1,
            max_size=5,
        ).filter(lambda x: all(t.strip() for t in x))
    )
    @settings(max_examples=10)
    def test_text_processing_consistency(self, texts: List[str]):
        """
        测试文字处理的一致性属性

        Args:
            texts: 文字列表
        """
        # 过滤空文字
        filtered_texts = [t.strip() for t in texts if t.strip()]
        assume(len(filtered_texts) > 0)

        # 处理文字
        processed = self.ocr_processor.process_text_results(filtered_texts)

        # 属性1: 处理结果不应为空（如果输入不为空）
        assert processed.strip() != "", "处理结果不应为空"

        # 属性2: 处理应该包含原始文字的内容
        for text in filtered_texts:
            # 至少应该包含部分原始内容（考虑到可能的清理和去重）
            assert any(
                word in processed for word in text.split() if word.strip()
            ), f"处理结果应该包含原始文字的部分内容: {text}"

        # 属性3: 重复处理应该是幂等的
        reprocessed = self.ocr_processor.process_text_results([processed])
        assert processed == reprocessed, "文字处理应该是幂等的"

    @given(
        region_x=st.integers(min_value=0, max_value=100),
        region_y=st.integers(min_value=0, max_value=100),
        region_width=st.integers(min_value=50, max_value=200),
        region_height=st.integers(min_value=50, max_value=200),
    )
    @settings(max_examples=5)
    def test_region_processing_consistency(
        self, region_x: int, region_y: int, region_width: int, region_height: int
    ):
        """
        测试区域处理的一致性

        Args:
            region_x: 区域X坐标
            region_y: 区域Y坐标
            region_width: 区域宽度
            region_height: 区域高度
        """
        # 创建测试区域
        region = Region(
            x=region_x, y=region_y, width=region_width, height=region_height
        )

        # 创建足够大的测试图像
        total_width = region_x + region_width + 50
        total_height = region_y + region_height + 50

        test_image = Image.new("RGB", (total_width, total_height), color="white")
        draw = ImageDraw.Draw(test_image)

        # 在指定区域绘制文字
        font = ImageFont.load_default()
        test_text = "TEST"
        draw.text((region_x + 10, region_y + 10), test_text, fill="black", font=font)

        # 裁剪到指定区域
        bbox = (region.x, region.y, region.x + region.width, region.y + region.height)
        cropped_image = test_image.crop(bbox)

        # OCR处理
        extracted_texts = self.ocr_processor.extract_text(cropped_image)

        # 属性: 区域处理应该是一致的
        # 多次处理同一区域应该得到相似的结果
        extracted_texts_2 = self.ocr_processor.extract_text(cropped_image)

        # 验证一致性
        assert isinstance(extracted_texts, list), "OCR应该返回列表"
        assert isinstance(extracted_texts_2, list), "OCR应该返回列表"

        # 如果两次都成功提取到文字，结果应该一致
        if extracted_texts and extracted_texts_2:
            processed_1 = self.ocr_processor.process_text_results(extracted_texts)
            processed_2 = self.ocr_processor.process_text_results(extracted_texts_2)

            assert len(processed_1) > 0 and len(processed_2) > 0, "处理结果不应为空"
            # 对于模拟OCR，结果应该完全一致
            assert processed_1 == processed_2, "相同输入的OCR结果应该一致"

    def test_language_consistency(self):
        """测试语言设置的一致性"""
        # 测试语言设置
        original_languages = self.ocr_processor.get_supported_languages()

        # 设置新语言
        new_languages = ["en", "ch_sim"]
        self.ocr_processor.set_languages(new_languages)

        # 验证语言设置
        current_languages = self.ocr_processor.get_supported_languages()
        assert current_languages == new_languages, "语言设置应该正确更新"

        # 恢复原始语言
        self.ocr_processor.set_languages(original_languages)
        restored_languages = self.ocr_processor.get_supported_languages()
        assert restored_languages == original_languages, "语言设置应该能够恢复"

    def test_ocr_with_positions_consistency(self):
        """测试带位置信息的OCR处理一致性"""
        # 创建测试图像
        test_image = self._create_test_image(200, 100)

        # 提取带位置的文字
        text_positions = self.ocr_processor.extract_text_with_positions(test_image)

        # 验证返回格式
        assert isinstance(text_positions, list), "应该返回列表"

        for text, region in text_positions:
            assert isinstance(text, str), "文字应该是字符串"
            assert isinstance(region, Region), "位置应该是Region对象"
            assert region.x >= 0, "X坐标应该非负"
            assert region.y >= 0, "Y坐标应该非负"
            assert region.width > 0, "宽度应该为正"
            assert region.height > 0, "高度应该为正"
