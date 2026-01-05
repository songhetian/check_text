"""
工具模块单元测试
"""

import pytest
import re
from datetime import datetime
from shared.utils import (
    generate_id,
    get_local_ip,
    validate_ip_address,
    validate_port,
    sanitize_filename,
    format_timestamp,
    encode_image_base64,
    decode_image_base64,
    validate_regex_pattern,
    RetryHelper,
    TextMatcher,
)


class TestUtilityFunctions:
    """工具函数测试类"""

    def test_generate_id(self):
        """测试ID生成"""
        id1 = generate_id()
        id2 = generate_id()

        assert isinstance(id1, str)
        assert isinstance(id2, str)
        assert id1 != id2  # 应该生成不同的ID
        assert len(id1) == 36  # UUID4格式长度

    def test_get_local_ip(self):
        """测试获取本机IP"""
        ip = get_local_ip()

        assert isinstance(ip, str)
        assert validate_ip_address(ip)  # 应该是有效的IP地址

    def test_validate_ip_address(self):
        """测试IP地址验证"""
        # 有效IP地址
        assert validate_ip_address("192.168.1.1") is True
        assert validate_ip_address("127.0.0.1") is True
        assert validate_ip_address("10.0.0.1") is True

        # 无效IP地址
        assert validate_ip_address("256.1.1.1") is False
        assert validate_ip_address("192.168.1") is False
        assert validate_ip_address("not.an.ip.address") is False
        assert validate_ip_address("") is False

    def test_validate_port(self):
        """测试端口验证"""
        # 有效端口
        assert validate_port(80) is True
        assert validate_port(8080) is True
        assert validate_port(65535) is True
        assert validate_port(1) is True

        # 无效端口
        assert validate_port(0) is False
        assert validate_port(65536) is False
        assert validate_port(-1) is False

    def test_sanitize_filename(self):
        """测试文件名清理"""
        # 包含非法字符的文件名
        assert sanitize_filename("file<name>.txt") == "file_name_.txt"
        assert sanitize_filename("file:name") == "file_name"
        assert sanitize_filename("file/name\\test") == "file_name_test"

        # 空文件名
        assert sanitize_filename("") == "unnamed"
        assert sanitize_filename("   ") == "unnamed"

        # 过长文件名
        long_name = "a" * 250
        sanitized = sanitize_filename(long_name)
        assert len(sanitized) <= 200

        # 正常文件名
        assert sanitize_filename("normal_file.txt") == "normal_file.txt"

    def test_format_timestamp(self):
        """测试时间戳格式化"""
        timestamp = datetime(2024, 1, 15, 14, 30, 45)

        # 默认格式
        formatted = format_timestamp(timestamp)
        assert formatted == "20240115143045"

        # 自定义格式
        custom_format = format_timestamp(timestamp, "%Y-%m-%d %H:%M:%S")
        assert custom_format == "2024-01-15 14:30:45"

    def test_image_base64_encoding(self):
        """测试图像base64编码"""
        test_data = b"fake_image_data_12345"

        # 编码
        encoded = encode_image_base64(test_data)
        assert isinstance(encoded, str)

        # 解码
        decoded = decode_image_base64(encoded)
        assert decoded == test_data

    def test_validate_regex_pattern(self):
        """测试正则表达式验证"""
        # 有效正则表达式
        assert validate_regex_pattern(r"\\d+") is True
        assert validate_regex_pattern(r"[a-zA-Z]+") is True
        assert validate_regex_pattern("simple_text") is True

        # 无效正则表达式
        assert validate_regex_pattern(r"[invalid") is False
        assert validate_regex_pattern(r"*invalid") is False


class TestRetryHelper:
    """重试助手测试类"""

    def test_exponential_backoff(self):
        """测试指数退避计算"""
        # 测试基本指数增长
        assert RetryHelper.exponential_backoff(0) == 1.0
        assert RetryHelper.exponential_backoff(1) == 2.0
        assert RetryHelper.exponential_backoff(2) == 4.0
        assert RetryHelper.exponential_backoff(3) == 8.0

        # 测试最大延迟限制
        large_attempt = RetryHelper.exponential_backoff(10, max_delay=30.0)
        assert large_attempt <= 30.0

        # 测试自定义基础延迟
        custom_base = RetryHelper.exponential_backoff(2, base_delay=0.5)
        assert custom_base == 2.0  # 0.5 * 2^2

    def test_should_retry(self):
        """测试重试判断"""
        # 默认最大重试次数为3
        assert RetryHelper.should_retry(0) is True
        assert RetryHelper.should_retry(1) is True
        assert RetryHelper.should_retry(2) is True
        assert RetryHelper.should_retry(3) is False

        # 自定义最大重试次数
        assert RetryHelper.should_retry(4, max_attempts=5) is True
        assert RetryHelper.should_retry(5, max_attempts=5) is False


class TestTextMatcher:
    """文字匹配测试类"""

    def test_match_contains(self):
        """测试包含匹配"""
        assert TextMatcher.match_contains("Hello World", "world") is True
        assert TextMatcher.match_contains("测试文字", "文字") is True
        assert TextMatcher.match_contains("ABC123", "bc1") is True
        assert TextMatcher.match_contains("Hello", "xyz") is False

    def test_match_exact(self):
        """测试精确匹配"""
        assert TextMatcher.match_exact("Hello", "Hello") is True
        assert TextMatcher.match_exact("  Hello  ", "Hello") is True  # 忽略前后空格
        assert TextMatcher.match_exact("测试", "测试") is True
        assert TextMatcher.match_exact("Hello", "hello") is False
        assert TextMatcher.match_exact("Hello World", "Hello") is False

    def test_match_regex(self):
        """测试正则表达式匹配"""
        assert TextMatcher.match_regex("abc123", r"\d+") is True
        assert TextMatcher.match_regex("Hello World", r"[Hh]ello") is True
        assert TextMatcher.match_regex("test@email.com", r"\w+@\w+\.\w+") is True
        assert TextMatcher.match_regex("no numbers", r"\d+") is False

        # 测试无效正则表达式
        assert TextMatcher.match_regex("test", r"[invalid") is False

    def test_find_matches(self):
        """测试查找所有匹配"""
        text = "用户登录成功，欢迎使用系统"
        patterns = [
            ("登录", "contains"),
            ("用户登录成功，欢迎使用系统", "exact"),  # 修改为完整匹配
            (r"\w+成功", "regex"),
            ("不存在的文字", "contains"),
        ]

        matches = TextMatcher.find_matches(text, patterns)

        # 应该匹配前三个模式
        assert len(matches) == 3
        assert ("登录", "contains") in matches
        assert ("用户登录成功，欢迎使用系统", "exact") in matches
        assert (r"\w+成功", "regex") in matches
        assert ("不存在的文字", "contains") not in matches

    def test_find_matches_empty_patterns(self):
        """测试空模式列表"""
        matches = TextMatcher.find_matches("任意文字", [])
        assert matches == []

    def test_find_matches_empty_text(self):
        """测试空文本"""
        patterns = [("test", "contains")]
        matches = TextMatcher.find_matches("", patterns)
        assert matches == []
