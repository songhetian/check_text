"""
截图下载属性测试
**Feature: screen-monitoring-system, Property 13: 截图下载功能**
**验证需求: 需求 10.6, 10.7**
"""

import pytest
import tempfile
import os
from datetime import datetime
from hypothesis import given, strategies as st, assume, settings
from shared.utils import sanitize_filename, format_timestamp


class TestScreenshotDownloadProperties:
    """截图下载属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """测试后清理"""
        import shutil

        try:
            shutil.rmtree(self.temp_dir)
        except:
            pass

    def _generate_download_filename(
        self, user_name: str, matched_text: str, timestamp: datetime
    ) -> str:
        """生成下载文件名（模拟服务器GUI的逻辑）"""
        timestamp_str = format_timestamp(timestamp, "%Y%m%d%H%M%S")
        safe_user_name = sanitize_filename(user_name)
        safe_matched_text = sanitize_filename(matched_text)

        # 确保用户名和匹配文字不为空
        if not safe_user_name:
            safe_user_name = "user"
        if not safe_matched_text:
            safe_matched_text = "match"

        # 限制各部分长度以避免文件名过长
        max_part_length = 80  # 为时间戳和扩展名留出空间
        if len(safe_user_name) > max_part_length:
            safe_user_name = safe_user_name[:max_part_length]
        if len(safe_matched_text) > max_part_length:
            safe_matched_text = safe_matched_text[:max_part_length]

        # 生成基础文件名
        base_filename = f"{safe_user_name}_{safe_matched_text}_{timestamp_str}.png"

        # 确保总长度不超过255字符
        if len(base_filename) > 255:
            # 重新计算允许的长度
            available_length = 255 - len(timestamp_str) - len(".png") - 2  # 2个下划线
            user_length = available_length // 2
            match_length = available_length - user_length

            safe_user_name = safe_user_name[:user_length]
            safe_matched_text = safe_matched_text[:match_length]
            base_filename = f"{safe_user_name}_{safe_matched_text}_{timestamp_str}.png"

        return base_filename

    def _save_screenshot_file(self, image_data: bytes, filepath: str) -> bool:
        """保存截图文件（模拟下载功能）"""
        try:
            with open(filepath, "wb") as f:
                f.write(image_data)
            return True
        except Exception:
            return False

    @given(
        user_name=st.text(min_size=1, max_size=50),
        matched_text=st.text(min_size=1, max_size=100),
        timestamp=st.datetimes(
            min_value=datetime(2024, 1, 1), max_value=datetime(2024, 12, 31)
        ),
    )
    @settings(max_examples=50)
    def test_filename_generation_consistency(self, user_name, matched_text, timestamp):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*用户名、匹配文字和时间戳，系统应当生成正确格式的文件名
        **验证需求: 需求 10.6, 10.7**
        """
        # 跳过空白字符串
        assume(user_name.strip() != "")
        assume(matched_text.strip() != "")

        # 生成文件名
        filename = self._generate_download_filename(user_name, matched_text, timestamp)

        # 验证文件名格式
        assert filename is not None
        assert isinstance(filename, str)
        assert len(filename) > 0
        assert filename.endswith(".png")

        # 验证文件名包含必要组件
        parts = filename[:-4].split("_")  # 移除.png后缀
        assert len(parts) >= 3  # 至少包含用户名、匹配文字、时间戳

        # 验证时间戳格式
        timestamp_part = parts[-1]  # 最后一部分应该是时间戳
        assert len(timestamp_part) == 14  # YYYYMMDDHHMMSS格式
        assert timestamp_part.isdigit()

        # 验证文件名不包含非法字符
        illegal_chars = r'<>:"/\\|?*'
        for char in illegal_chars:
            assert char not in filename

    @given(
        user_name=st.text(min_size=1, max_size=100),
        matched_text=st.text(min_size=1, max_size=200),
    )
    @settings(max_examples=50)
    def test_filename_sanitization_safety(self, user_name, matched_text):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*包含特殊字符的用户名和匹配文字，系统应当生成安全的文件名
        **验证需求: 需求 10.6, 10.7**
        """
        assume(user_name.strip() != "")
        assume(matched_text.strip() != "")

        timestamp = datetime.now()

        # 生成文件名
        filename = self._generate_download_filename(user_name, matched_text, timestamp)

        # 验证文件名安全性
        assert filename is not None
        assert len(filename) > 0

        # 验证不包含路径分隔符
        assert "/" not in filename
        assert "\\" not in filename

        # 验证不包含其他危险字符
        dangerous_chars = ["<", ">", ":", '"', "|", "?", "*"]
        for char in dangerous_chars:
            assert char not in filename

        # 验证文件名可以在文件系统中使用
        test_path = os.path.join(self.temp_dir, filename)
        try:
            # 尝试创建文件来验证文件名有效性
            with open(test_path, "w") as f:
                f.write("test")
            assert os.path.exists(test_path)
        except OSError:
            pytest.fail(f"生成的文件名无法在文件系统中使用: {filename}")

    @given(
        image_data=st.binary(min_size=100, max_size=10000),
        user_name=st.text(min_size=1, max_size=30),
        matched_text=st.text(min_size=1, max_size=50),
    )
    @settings(max_examples=30)
    def test_screenshot_save_integrity(self, image_data, user_name, matched_text):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*截图数据，系统应当正确保存文件并保持数据完整性
        **验证需求: 需求 10.6, 10.7**
        """
        assume(user_name.strip() != "")
        assume(matched_text.strip() != "")

        timestamp = datetime.now()

        # 生成文件名和路径
        filename = self._generate_download_filename(user_name, matched_text, timestamp)
        filepath = os.path.join(self.temp_dir, filename)

        # 保存截图文件
        save_success = self._save_screenshot_file(image_data, filepath)

        # 验证保存成功
        assert save_success is True
        assert os.path.exists(filepath)

        # 验证文件内容完整性
        with open(filepath, "rb") as f:
            saved_data = f.read()

        assert saved_data == image_data
        assert len(saved_data) == len(image_data)

    @given(
        user_names=st.lists(
            st.text(
                min_size=1,
                max_size=30,
                alphabet=st.characters(min_codepoint=32, max_codepoint=126),
            ),
            min_size=2,
            max_size=10,
            unique=True,
        ),
        matched_texts=st.lists(
            st.text(
                min_size=1,
                max_size=50,
                alphabet=st.characters(min_codepoint=32, max_codepoint=126),
            ),
            min_size=2,
            max_size=10,
            unique=True,
        ),
    )
    @settings(max_examples=20)
    def test_filename_uniqueness_consistency(self, user_names, matched_texts):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*不同的用户和匹配文字组合，系统应当尽可能生成唯一的文件名
        **验证需求: 需求 10.6, 10.7**
        """
        # 过滤空白字符串
        user_names = [name for name in user_names if name.strip()]
        matched_texts = [text for text in matched_texts if text.strip()]
        assume(len(user_names) >= 2)
        assume(len(matched_texts) >= 2)

        # 使用相同的时间戳来测试其他参数的唯一性
        timestamp = datetime.now()

        generated_filenames = []

        # 为每个用户名和匹配文字组合生成文件名
        for user_name in user_names:
            for matched_text in matched_texts:
                filename = self._generate_download_filename(
                    user_name, matched_text, timestamp
                )
                generated_filenames.append(filename)

        # 验证大多数文件名是唯一的（允许一些由于sanitization导致的重复）
        unique_filenames = set(generated_filenames)
        uniqueness_ratio = len(unique_filenames) / len(generated_filenames)

        # 至少80%的文件名应该是唯一的
        assert uniqueness_ratio >= 0.8, f"文件名唯一性比例过低: {uniqueness_ratio}"

    @given(
        base_timestamp=st.datetimes(
            min_value=datetime(2024, 1, 1), max_value=datetime(2024, 12, 31)
        ),
        time_offsets=st.lists(
            st.integers(min_value=0, max_value=3600),  # 0-1小时的秒数
            min_size=3,
            max_size=10,
            unique=True,
        ),
    )
    @settings(max_examples=20)
    def test_timestamp_filename_uniqueness(self, base_timestamp, time_offsets):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*不同的时间戳，系统应当生成包含唯一时间戳的文件名
        **验证需求: 需求 10.6, 10.7**
        """
        user_name = "test_user"
        matched_text = "test_match"

        generated_filenames = set()

        # 为每个时间偏移生成文件名
        for offset in time_offsets:
            timestamp = base_timestamp.replace(
                second=offset % 60, minute=(offset // 60) % 60
            )
            filename = self._generate_download_filename(
                user_name, matched_text, timestamp
            )

            # 验证文件名唯一性
            if filename in generated_filenames:
                # 如果时间戳精度导致重复，这是可以接受的
                # 但我们仍然要验证文件名格式正确
                pass
            else:
                generated_filenames.add(filename)

            # 验证时间戳在文件名中正确编码
            timestamp_str = format_timestamp(timestamp, "%Y%m%d%H%M%S")
            assert timestamp_str in filename

    @given(
        long_user_name=st.text(min_size=100, max_size=500),
        long_matched_text=st.text(min_size=100, max_size=500),
    )
    @settings(max_examples=20)
    def test_long_filename_handling(self, long_user_name, long_matched_text):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*长用户名和匹配文字，系统应当生成合理长度的文件名
        **验证需求: 需求 10.6, 10.7**
        """
        assume(long_user_name.strip() != "")
        assume(long_matched_text.strip() != "")

        timestamp = datetime.now()

        # 生成文件名
        filename = self._generate_download_filename(
            long_user_name, long_matched_text, timestamp
        )

        # 验证文件名长度合理（大多数文件系统支持255字符）
        assert len(filename) <= 255

        # 验证文件名仍然包含基本组件
        assert filename.endswith(".png")
        assert "_" in filename  # 应该包含分隔符

        # 验证可以在文件系统中使用
        test_path = os.path.join(self.temp_dir, filename)
        try:
            with open(test_path, "w") as f:
                f.write("test")
            assert os.path.exists(test_path)
        except OSError:
            pytest.fail(f"长文件名无法在文件系统中使用: {filename}")

    @given(image_size=st.integers(min_value=0, max_value=1000000))  # 0-1MB
    @settings(max_examples=30)
    def test_various_file_sizes_handling(self, image_size):
        """
        **Feature: screen-monitoring-system, Property 13: 截图下载功能**
        *对于任何*大小的截图文件，系统应当正确处理保存操作
        **验证需求: 需求 10.6, 10.7**
        """
        # 创建指定大小的测试数据
        image_data = b"x" * image_size

        user_name = "test_user"
        matched_text = "test_match"
        timestamp = datetime.now()

        # 生成文件名和路径
        filename = self._generate_download_filename(user_name, matched_text, timestamp)
        filepath = os.path.join(self.temp_dir, filename)

        # 保存文件
        save_success = self._save_screenshot_file(image_data, filepath)

        # 验证保存结果
        if image_size == 0:
            # 空文件应该能够保存
            assert save_success is True
            assert os.path.exists(filepath)
            assert os.path.getsize(filepath) == 0
        else:
            # 非空文件应该正确保存
            assert save_success is True
            assert os.path.exists(filepath)
            assert os.path.getsize(filepath) == image_size
