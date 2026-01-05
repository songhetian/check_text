"""
历史记录管理属性测试
**Feature: screen-monitoring-system, Property 14: 历史记录管理**
**验证需求: 需求 11.1, 11.2, 11.3**
"""

import pytest
import tempfile
import shutil
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, assume, settings
from shared.history_manager import HistoryManager
from shared.models import MatchEvent, Region


class TestHistoryManagerProperties:
    """历史记录管理器属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.history_manager = HistoryManager(f"{self.temp_dir}/test_history.db")
        # 确保数据库表是干净的
        self.history_manager._init_database()

    def teardown_method(self):
        """测试后清理"""
        # 清理数据库
        if hasattr(self, "history_manager"):
            try:
                import sqlite3

                with sqlite3.connect(self.history_manager.db_path) as conn:
                    conn.execute("DELETE FROM match_records")
                    conn.commit()
            except Exception:
                pass

        try:
            shutil.rmtree(self.temp_dir)
        except PermissionError:
            pass  # 忽略清理错误

    @given(
        user_name=st.text(min_size=1, max_size=50),
        matched_text=st.text(min_size=1, max_size=100),
        original_text=st.text(min_size=1, max_size=200),
        match_type=st.sampled_from(["contains", "exact", "regex"]),
        client_id=st.text(min_size=1, max_size=50),
    )
    def test_match_record_save_and_retrieve(
        self, user_name, matched_text, original_text, match_type, client_id
    ):
        """
        **Feature: screen-monitoring-system, Property 14: 历史记录管理**
        *对于任何*匹配事件，系统应当正确保存完整的历史记录并支持按用户姓名和类型进行筛选查询
        **验证需求: 需求 11.1, 11.2, 11.3**
        """
        # 过滤掉可能导致问题的字符
        assume("\x00" not in user_name and "\x00" not in matched_text)
        assume("\x00" not in original_text and "\x00" not in client_id)

        # 创建匹配事件
        timestamp = datetime.now()
        match_event = MatchEvent(
            client_id=client_id,
            user_name=user_name,
            matched_text=matched_text,
            original_text=original_text,
            timestamp=timestamp,
            screen_region=Region(0, 0, 100, 100),
            match_type=match_type,
            screenshot_data=b"fake_screenshot_data",
        )

        # 保存记录
        record_id = self.history_manager.save_match_record(match_event)
        assert record_id is not None

        # 按用户名查询
        user_records = self.history_manager.get_records_by_user(user_name)
        assert len(user_records) >= 1

        # 验证记录内容
        found_record = None
        for record in user_records:
            if record.record_id == record_id:
                found_record = record
                break

        assert found_record is not None
        assert found_record.user_name == user_name
        assert found_record.matched_text == matched_text
        assert found_record.original_text == original_text
        assert found_record.match_type == match_type
        assert found_record.client_id == client_id

        # 按类型查询
        type_records = self.history_manager.get_records_by_type(match_type)
        assert len(type_records) >= 1

        # 验证类型查询结果
        type_record_found = any(r.record_id == record_id for r in type_records)
        assert type_record_found

    @settings(deadline=None)  # 禁用时间限制
    @given(
        records_count=st.integers(min_value=1, max_value=20),
        user_name=st.text(min_size=1, max_size=20),
        match_type=st.sampled_from(["contains", "exact", "regex"]),
    )
    def test_record_filtering_consistency(self, records_count, user_name, match_type):
        """
        **Feature: screen-monitoring-system, Property 14: 历史记录管理**
        *对于任何*筛选条件，系统应当返回符合条件的所有记录，且不包含不符合条件的记录
        **验证需求: 需求 11.2, 11.3**
        """
        # 过滤掉可能导致问题的字符
        assume("\x00" not in user_name)

        saved_record_ids = []

        # 创建多个记录
        for i in range(records_count):
            match_event = MatchEvent(
                client_id=f"client_{i}",
                user_name=user_name,
                matched_text=f"text_{i}",
                original_text=f"original_{i}",
                timestamp=datetime.now() + timedelta(seconds=i),
                screen_region=Region(0, 0, 100, 100),
                match_type=match_type,
                screenshot_data=b"fake_data",
            )

            record_id = self.history_manager.save_match_record(match_event)
            saved_record_ids.append(record_id)

        # 按用户名筛选
        user_records = self.history_manager.get_records_by_user(user_name)

        # 验证所有记录都属于指定用户
        for record in user_records:
            assert record.user_name == user_name

        # 验证我们保存的记录都能被找到
        found_ids = {record.record_id for record in user_records}
        saved_ids_set = set(saved_record_ids)

        # 检查是否所有保存的记录都能在用户记录中找到
        missing_ids = saved_ids_set - found_ids
        assert (
            len(missing_ids) == 0
        ), f"Missing record IDs in user records: {missing_ids}"

        # 按类型筛选
        type_records = self.history_manager.get_records_by_type(match_type)

        # 验证所有记录都是指定类型
        for record in type_records:
            assert record.match_type == match_type

        # 验证我们保存的记录都能被找到
        found_ids_by_type = {record.record_id for record in type_records}
        saved_ids_set = set(saved_record_ids)

        # 检查是否所有保存的记录都能在类型记录中找到
        missing_ids = saved_ids_set - found_ids_by_type
        assert (
            len(missing_ids) == 0
        ), f"Missing record IDs in type records: {missing_ids}"

    @settings(deadline=None)  # 禁用时间限制
    @given(
        limit=st.integers(min_value=1, max_value=10),
        offset=st.integers(min_value=0, max_value=5),
    )
    def test_pagination_consistency(self, limit, offset):
        """
        **Feature: screen-monitoring-system, Property 14: 历史记录管理**
        *对于任何*分页参数，系统应当返回正确数量的记录，且分页结果应当一致
        **验证需求: 需求 11.3**
        """
        # 创建足够的测试记录
        total_records = limit + offset + 5
        saved_record_ids = []

        for i in range(total_records):
            match_event = MatchEvent(
                client_id=f"client_{i}",
                user_name=f"user_{i}",
                matched_text=f"text_{i}",
                original_text=f"original_{i}",
                timestamp=datetime.now() + timedelta(seconds=i),
                screen_region=Region(0, 0, 100, 100),
                match_type="contains",
                screenshot_data=b"fake_data",
            )

            record_id = self.history_manager.save_match_record(match_event)
            saved_record_ids.append(record_id)

        # 测试分页查询
        paginated_records = self.history_manager.get_all_records(
            limit=limit, offset=offset
        )

        # 验证返回的记录数量不超过限制
        assert len(paginated_records) <= limit

        # 如果有足够的记录，验证返回的数量
        total_count = self.history_manager.get_record_count()
        expected_count = min(limit, max(0, total_count - offset))
        assert len(paginated_records) == expected_count

        # 验证记录按时间戳降序排列
        if len(paginated_records) > 1:
            for i in range(len(paginated_records) - 1):
                assert (
                    paginated_records[i].timestamp >= paginated_records[i + 1].timestamp
                )

    @given(days_old=st.integers(min_value=1, max_value=30))
    def test_old_record_cleanup(self, days_old):
        """
        **Feature: screen-monitoring-system, Property 14: 历史记录管理**
        *对于任何*清理操作，系统应当正确删除超过指定天数的旧记录，保留新记录
        **验证需求: 需求 11.1**
        """
        # 创建新记录
        new_event = MatchEvent(
            client_id="new_client",
            user_name="new_user",
            matched_text="new_text",
            original_text="new_original",
            timestamp=datetime.now(),
            screen_region=Region(0, 0, 100, 100),
            match_type="contains",
            screenshot_data=b"new_data",
        )

        new_record_id = self.history_manager.save_match_record(new_event)

        # 创建旧记录
        old_event = MatchEvent(
            client_id="old_client",
            user_name="old_user",
            matched_text="old_text",
            original_text="old_original",
            timestamp=datetime.now() - timedelta(days=days_old + 1),
            screen_region=Region(0, 0, 100, 100),
            match_type="exact",
            screenshot_data=b"old_data",
        )

        old_record_id = self.history_manager.save_match_record(old_event)

        # 执行清理
        self.history_manager.delete_old_records(days_old)

        # 验证新记录仍然存在
        all_records = self.history_manager.get_all_records(limit=100)
        new_record_exists = any(r.record_id == new_record_id for r in all_records)
        assert new_record_exists

        # 验证旧记录被删除
        old_record_exists = any(r.record_id == old_record_id for r in all_records)
        assert not old_record_exists

    @settings(deadline=None)  # 禁用时间限制
    @given(
        search_user=st.text(min_size=1, max_size=20),
        search_type=st.sampled_from(["contains", "exact", "regex"]),
    )
    def test_search_functionality(self, search_user, search_type):
        """
        **Feature: screen-monitoring-system, Property 14: 历史记录管理**
        *对于任何*搜索条件，系统应当返回匹配的记录并正确应用多个筛选条件
        **验证需求: 需求 11.2, 11.3**
        """
        # 过滤掉可能导致问题的字符
        assume("\x00" not in search_user)

        # 创建匹配的记录
        matching_event = MatchEvent(
            client_id="matching_client",
            user_name=search_user,
            matched_text="matching_text",
            original_text="matching_original",
            timestamp=datetime.now(),
            screen_region=Region(0, 0, 100, 100),
            match_type=search_type,
            screenshot_data=b"matching_data",
        )

        matching_record_id = self.history_manager.save_match_record(matching_event)

        # 创建不匹配的记录
        non_matching_event = MatchEvent(
            client_id="non_matching_client",
            user_name="different_user",
            matched_text="different_text",
            original_text="different_original",
            timestamp=datetime.now(),
            screen_region=Region(0, 0, 100, 100),
            match_type=(
                "different_type" if search_type != "different_type" else "contains"
            ),
            screenshot_data=b"different_data",
        )

        non_matching_record_id = self.history_manager.save_match_record(
            non_matching_event
        )

        # 搜索记录
        search_results = self.history_manager.search_records(
            user_name=search_user, match_type=search_type
        )

        # 验证搜索结果
        matching_found = any(r.record_id == matching_record_id for r in search_results)
        non_matching_found = any(
            r.record_id == non_matching_record_id for r in search_results
        )

        assert matching_found
        assert not non_matching_found

        # 验证所有结果都符合搜索条件
        for record in search_results:
            assert record.user_name == search_user
            assert record.match_type == search_type
