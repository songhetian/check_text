"""
文字匹配器
"""

import re
import logging
from typing import List, Dict, Optional, NamedTuple
from shared.models import MonitorText


class Match(NamedTuple):
    """匹配结果"""

    monitor_text: MonitorText
    matched_content: str
    start_position: int
    end_position: int


class TextMatcher:
    """文字匹配器"""

    def __init__(self):
        self.patterns: Dict[str, MonitorText] = {}
        self.logger = logging.getLogger(__name__)

    def add_pattern(self, monitor_text: MonitorText) -> None:
        """
        添加监控文字模式

        Args:
            monitor_text: 监控文字配置
        """
        if self.validate_pattern(monitor_text.text, monitor_text.match_type):
            self.patterns[monitor_text.id] = monitor_text
            self.logger.info(f"添加监控模式: {monitor_text.id} - '{monitor_text.text}' ({monitor_text.match_type})")
        else:
            self.logger.warning(
                f"无效的监控模式: '{monitor_text.text}' ({monitor_text.match_type})"
            )

    def remove_pattern(self, pattern_id: str) -> bool:
        """
        移除监控文字模式

        Args:
            pattern_id: 模式ID

        Returns:
            是否成功移除
        """
        if pattern_id in self.patterns:
            removed = self.patterns.pop(pattern_id)
            self.logger.debug(f"移除监控模式: {pattern_id} - {removed.text}")
            return True
        return False

    def find_matches(self, text: str) -> List[Match]:
        """
        在文本中查找匹配项

        Args:
            text: 要搜索的文本

        Returns:
            匹配结果列表
        """
        matches = []

        for monitor_text in self.patterns.values():
            if not monitor_text.enabled:
                continue

            try:
                pattern_matches = self._find_pattern_matches(text, monitor_text)
                matches.extend(pattern_matches)
            except Exception as e:
                self.logger.error(f"匹配模式 {monitor_text.id} 时出错: {e}")

        return matches

    def _find_pattern_matches(
        self, text: str, monitor_text: MonitorText
    ) -> List[Match]:
        """
        查找特定模式的匹配项

        Args:
            text: 搜索文本
            monitor_text: 监控文字配置

        Returns:
            匹配结果列表
        """
        matches = []

        if monitor_text.match_type == "contains":
            # 包含匹配（不区分大小写）
            search_text = text.lower()
            pattern_text = monitor_text.text.lower()

            start = 0
            while True:
                pos = search_text.find(pattern_text, start)
                if pos == -1:
                    break

                matched_content = text[pos : pos + len(monitor_text.text)]
                matches.append(
                    Match(
                        monitor_text=monitor_text,
                        matched_content=matched_content,
                        start_position=pos,
                        end_position=pos + len(monitor_text.text),
                    )
                )
                start = pos + 1

        elif monitor_text.match_type == "exact":
            # 精确匹配（不区分大小写）
            if text.lower() == monitor_text.text.lower():
                matches.append(
                    Match(
                        monitor_text=monitor_text,
                        matched_content=text,
                        start_position=0,
                        end_position=len(text),
                    )
                )

        elif monitor_text.match_type == "regex":
            # 正则表达式匹配
            try:
                pattern = re.compile(monitor_text.text, re.IGNORECASE)
                for match in pattern.finditer(text):
                    matches.append(
                        Match(
                            monitor_text=monitor_text,
                            matched_content=match.group(),
                            start_position=match.start(),
                            end_position=match.end(),
                        )
                    )
            except re.error as e:
                self.logger.error(f"正则表达式错误 '{monitor_text.text}': {e}")

        return matches

    def validate_pattern(self, pattern: str, match_type: str) -> bool:
        """
        验证模式是否有效

        Args:
            pattern: 模式文本
            match_type: 匹配类型

        Returns:
            是否有效
        """
        if not pattern or not pattern.strip():
            return False

        if match_type not in ["contains", "exact", "regex"]:
            return False

        if match_type == "regex":
            try:
                re.compile(pattern)
                return True
            except re.error:
                return False

        return True

    def update_patterns(self, monitor_texts: List[MonitorText]) -> None:
        """
        批量更新监控模式

        Args:
            monitor_texts: 监控文字配置列表
        """
        # 清除现有模式
        self.patterns.clear()

        # 添加新模式
        for monitor_text in monitor_texts:
            self.add_pattern(monitor_text)

        if not self.patterns:
            self.logger.warning("警告: 未加载任何监控关键词！请在配置页面添加关键词 (例如 '错误')")
        else:
            self.logger.info(f"更新监控模式，共 {len(self.patterns)} 个有效模式")

    def get_pattern_count(self) -> int:
        """
        获取当前模式数量

        Returns:
            模式数量
        """
        return len(self.patterns)

    def get_enabled_pattern_count(self) -> int:
        """
        获取启用的模式数量

        Returns:
            启用的模式数量
        """
        return sum(1 for pattern in self.patterns.values() if pattern.enabled)
