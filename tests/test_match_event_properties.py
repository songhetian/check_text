"""
匹配事件记录属性测试
**Feature: screen-monitoring-system, Property 2: 匹配事件记录**
**验证需求: 需求 1.4, 5.1**
"""

import pytest
import tempfile
import shutil
import os
from datetime import datetime
from hypothesis import given, strategies as st, assume, settings
from shared.history_manager import HistoryManager
from shared.models import MatchEvent, Region


class TestMatchEventRecordingProperties:
    """匹配事件记录属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, f"test_history_{id(self)}.db")
        self.history_manager = HistoryManager(self.db_path)

    def teardown_method(self):
        """测试后清理"""
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            shutil.rmtree(self.temp_dir)
        except:
            pass

    @given(
        client_id=st.text(min_size=1, max_size=50),
        user_name=st.text(min_size=1, max_size=100),
        matched_text=st.text(min_size=1, max_size=200),
        original_text=st.text(min_size=1, max_size=500),
        match_type=st.sampled_from(["contains", "exact", "regex"]),
    )
    @settings(max_examples=50)
    def test_match_event_recording_completeness(
        self, client_id, user_name, matched_text, original_text, match_type
    ):
        """
        **Feature: screen-monitoring-system, Property 2: 匹配事件记录**
        *对于任何*匹配事件，系统应当记录完整的事件信息，包括时间戳、客户端标识和匹配内容
        **验证需求: 需求 1.4, 5.1**
        """
        # 跳过空白字符串
        assume(client_id.strip() != "")
        assume(user_name.strip() != "")
        assume(matched_text.strip() != "")
        assume(original_text.strip() != "")

        timestamp = datetime.now()

        # 创建匹配事件
        match_event = MatchEvent(
            client_id=client_id,
            user_name=user_name,
            matched_text=matched_text,
            original_text=original_text,
            timestamp=timestamp,
            screen_region=Region(0, 0, 100, 100),
            match_type=match_type,
            screenshot_data=None,
        )

        # 保存匹配事件
        record_id = self.history_manager.save_match_record(match_event)

        # 验证记录ID不为空
        assert record_id is not None
        assert record_id.strip() != ""

        # 验证记录被正确保存 - 通过查询验证
        user_records = self.history_manager.get_records_by_user(user_name, limit=10)

        # 找到我们刚保存的记录
        saved_record = None
        for record in user_records:
            if record.record_id == record_id:
                saved_record = record
                break

        assert saved_record is not None

        # 验证所有必需字段都被正确保存
        assert saved_record.record_id == record_id
        assert saved_record.client_id == client_id
        assert saved_record.user_name == user_name
        assert saved_record.matched_text == matched_text
        assert saved_record.original_text == original_text
        assert saved_record.match_type == match_type

        # 验证时间戳精度（允许1秒误差）
        time_diff = abs((saved_record.timestamp - timestamp).total_seconds())
        assert time_diff < 1.0

    @given(
        user_name=st.text(min_size=1, max_size=50),
        match_type=st.sampled_from(["contains", "exact", "regex"]),
    )
    @settings(max_examples=30)
    def test_record_filtering_consistency(self, user_name, match_type):
        """
        **Feature: screen-monitoring-system, Property 2: 匹配事件记录**
        *对于任何*筛选条件，系统应当返回符合条件的记录
        **验证需求: 需求 1.4, 5.1**
        """
        assume(user_name.strip() != "")

        # 创建一个匹配的记录
        timestamp = datetime.now()
        event = MatchEvent(
            client_id=f"client_{user_name}_{match_type}",
            user_name=user_name,
            matched_text=f"match_{match_type}",
            original_text=f"original_{match_type}",
            timestamp=timestamp,
            screen_region=None,
            match_type=match_type,
        )

        record_id = self.history_manager.save_match_record(event)

        # 测试按用户筛选
        user_records = self.history_manager.get_records_by_user(user_name)
        matching_user_records = [r for r in user_records if r.record_id == record_id]
        assert len(matching_user_records) == 1
        assert matching_user_records[0].user_name == user_name

        # 测试按类型筛选
        type_records = self.history_manager.get_records_by_type(match_type)
        matching_type_records = [r for r in type_records if r.record_id == record_id]
        assert len(matching_type_records) == 1
        assert matching_type_records[0].match_type == match_type

    @given(
        search_user=st.text(min_size=1, max_size=30),
        search_type=st.sampled_from(["contains", "exact", "regex"]),
    )
    @settings(max_examples=20)
    def test_search_functionality_consistency(self, search_user, search_type):
        """
        **Feature: screen-monitoring-system, Property 2: 匹配事件记录**
        *对于任何*搜索条件，系统应当返回匹配的记录
        **验证需求: 需求 1.4, 5.1**
        """
        assume(search_user.strip() != "")

        # 创建匹配的记录
        matching_event = MatchEvent(
            client_id=f"matching_client",
            user_name=search_user,
            matched_text=f"matching_text",
            original_text=f"matching_original",
            timestamp=datetime.now(),
            screen_region=None,
            match_type=search_type,
        )
        record_id = self.history_manager.save_match_record(matching_event)

        # 测试按用户搜索
        user_results = self.history_manager.search_records(user_name=search_user)
        matching_user_results = [r for r in user_results if r.record_id == record_id]
        assert len(matching_user_results) == 1
        assert matching_user_results[0].user_name == search_user

        # 测试按类型搜索
        type_results = self.history_manager.search_records(match_type=search_type)
        matching_type_results = [r for r in type_results if r.record_id == record_id]
        assert len(matching_type_results) == 1
        assert matching_type_results[0].match_type == search_type

        # 测试组合搜索
        combined_results = self.history_manager.search_records(
            user_name=search_user, match_type=search_type
        )
        matching_combined_results = [
            r for r in combined_results if r.record_id == record_id
        ]
        assert len(matching_combined_results) == 1
        assert matching_combined_results[0].user_name == search_user
        assert matching_combined_results[0].match_type == search_type
