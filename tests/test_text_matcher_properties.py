"""
文字匹配属性测试
**Feature: screen-monitoring-system, Property 5: 匹配模式验证**
**验证需求: 需求 3.3**
"""

import pytest
import re
from hypothesis import given, strategies as st, assume, settings
from client.text_matcher import TextMatcher, Match
from shared.models import MonitorText


class TestTextMatcherProperties:
    """文字匹配器属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.text_matcher = TextMatcher()

    @given(
        text_input=st.text(min_size=1, max_size=1000),
        pattern=st.text(min_size=1, max_size=100),
    )
    @settings(max_examples=100)
    def test_contains_match_consistency(self, text_input, pattern):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*文字输入和包含模式组合，系统应当正确判断是否包含匹配
        **验证需求: 需求 3.3**
        """
        # 跳过空白模式
        assume(pattern.strip() != "")

        monitor_text = MonitorText(
            id="test_contains", text=pattern, match_type="contains", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches(text_input)

        # 验证匹配结果的一致性
        expected_match = pattern.lower() in text_input.lower()
        actual_match = len(matches) > 0

        assert actual_match == expected_match

        # 如果有匹配，验证匹配内容
        if matches:
            for match in matches:
                assert match.monitor_text.id == "test_contains"
                assert (
                    match.matched_content.lower() == pattern.lower()
                    or pattern.lower() in match.matched_content.lower()
                )
                assert 0 <= match.start_position < len(text_input)
                assert match.start_position < match.end_position <= len(text_input)

    @given(
        text_input=st.text(min_size=1, max_size=1000),
        pattern=st.text(min_size=1, max_size=100),
    )
    @settings(max_examples=100)
    def test_exact_match_consistency(self, text_input, pattern):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*文字输入和精确模式组合，系统应当正确判断是否精确匹配
        **验证需求: 需求 3.3**
        """
        # 跳过空白模式
        assume(pattern.strip() != "")

        monitor_text = MonitorText(
            id="test_exact", text=pattern, match_type="exact", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches(text_input)

        # 验证精确匹配结果的一致性
        expected_match = text_input.lower() == pattern.lower()
        actual_match = len(matches) > 0

        assert actual_match == expected_match

        # 如果有匹配，验证匹配内容
        if matches:
            assert len(matches) == 1
            match = matches[0]
            assert match.monitor_text.id == "test_exact"
            assert match.matched_content == text_input
            assert match.start_position == 0
            assert match.end_position == len(text_input)

    @given(
        text_input=st.text(min_size=1, max_size=500),
        regex_pattern=st.sampled_from(
            [
                r"\d+",  # 数字
                r"[a-zA-Z]+",  # 字母
                r"\w+",  # 单词字符
                r"test",  # 简单文字
                r".*error.*",  # 包含error
                r"^\w+$",  # 整个单词
                r"\d{2,4}",  # 2-4位数字
            ]
        ),
    )
    @settings(max_examples=100)
    def test_regex_match_consistency(self, text_input, regex_pattern):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*文字输入和正则表达式模式组合，系统应当正确判断是否匹配
        **验证需求: 需求 3.3**
        """
        monitor_text = MonitorText(
            id="test_regex", text=regex_pattern, match_type="regex", enabled=True
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches(text_input)

        # 使用Python标准正则表达式验证期望结果
        try:
            pattern = re.compile(regex_pattern, re.IGNORECASE)
            expected_matches = list(pattern.finditer(text_input))
            expected_match_count = len(expected_matches)

            # 验证匹配数量一致性
            assert len(matches) == expected_match_count

            # 验证每个匹配的详细信息
            for i, match in enumerate(matches):
                expected_match = expected_matches[i]
                assert match.monitor_text.id == "test_regex"
                assert match.matched_content == expected_match.group()
                assert match.start_position == expected_match.start()
                assert match.end_position == expected_match.end()

        except re.error:
            # 如果正则表达式无效，匹配器应该返回空结果
            assert len(matches) == 0

    @given(
        patterns=st.lists(
            st.tuples(
                st.text(min_size=1, max_size=50),  # pattern text
                st.sampled_from(["contains", "exact", "regex"]),  # match type
                st.booleans(),  # enabled
            ),
            min_size=1,
            max_size=10,
        ),
        text_input=st.text(min_size=1, max_size=500),
    )
    @settings(max_examples=50)
    def test_multiple_patterns_consistency(self, patterns, text_input):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*多个模式和文字输入组合，系统应当正确处理所有启用的模式
        **验证需求: 需求 3.3**
        """
        # 添加所有模式
        valid_patterns = []
        for i, (pattern_text, match_type, enabled) in enumerate(patterns):
            # 跳过空白模式
            if not pattern_text.strip():
                continue

            # 验证正则表达式模式
            if match_type == "regex":
                try:
                    re.compile(pattern_text)
                except re.error:
                    continue  # 跳过无效的正则表达式

            monitor_text = MonitorText(
                id=f"test_{i}",
                text=pattern_text,
                match_type=match_type,
                enabled=enabled,
            )

            self.text_matcher.add_pattern(monitor_text)
            if enabled:
                valid_patterns.append((pattern_text, match_type))

        # 如果没有有效模式，跳过测试
        assume(len(valid_patterns) > 0)

        matches = self.text_matcher.find_matches(text_input)

        # 验证只有启用的模式会产生匹配
        for match in matches:
            assert match.monitor_text.enabled is True

        # 验证匹配结果的合理性
        for match in matches:
            pattern_text = match.monitor_text.text
            match_type = match.monitor_text.match_type

            if match_type == "contains":
                assert pattern_text.lower() in text_input.lower()
            elif match_type == "exact":
                assert text_input.lower() == pattern_text.lower()
            elif match_type == "regex":
                try:
                    pattern = re.compile(pattern_text, re.IGNORECASE)
                    assert pattern.search(text_input) is not None
                except re.error:
                    # 不应该到达这里，因为我们已经验证过正则表达式
                    assert False, f"Invalid regex pattern: {pattern_text}"

    @given(
        pattern_text=st.text(min_size=1, max_size=100),
        match_type=st.sampled_from(["contains", "exact", "regex", "invalid_type"]),
    )
    @settings(max_examples=100)
    def test_pattern_validation_consistency(self, pattern_text, match_type):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*模式文本和匹配类型组合，系统应当正确验证模式有效性
        **验证需求: 需求 3.3**
        """
        is_valid = self.text_matcher.validate_pattern(pattern_text, match_type)

        # 验证验证逻辑的一致性
        if not pattern_text or not pattern_text.strip():
            assert is_valid is False
        elif match_type not in ["contains", "exact", "regex"]:
            assert is_valid is False
        elif match_type == "regex":
            try:
                re.compile(pattern_text)
                assert is_valid is True
            except re.error:
                assert is_valid is False
        else:
            # contains 和 exact 类型的非空模式应该有效
            assert is_valid is True

    @given(
        text_input=st.text(min_size=0, max_size=1000),
        pattern=st.text(min_size=1, max_size=100),
    )
    @settings(max_examples=100)
    def test_disabled_pattern_no_match(self, text_input, pattern):
        """
        **Feature: screen-monitoring-system, Property 5: 匹配模式验证**
        *对于任何*禁用的模式，系统应当不产生任何匹配结果
        **验证需求: 需求 3.3**
        """
        # 跳过空白模式
        assume(pattern.strip() != "")

        monitor_text = MonitorText(
            id="test_disabled",
            text=pattern,
            match_type="contains",
            enabled=False,  # 禁用模式
        )

        self.text_matcher.add_pattern(monitor_text)
        matches = self.text_matcher.find_matches(text_input)

        # 禁用的模式不应该产生任何匹配
        assert len(matches) == 0
