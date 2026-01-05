"""
用户身份管理属性测试
**Feature: screen-monitoring-system, Property 11: 用户身份追踪**
**验证需求: 需求 9.3, 9.4, 9.5**
"""

import pytest
import tempfile
import shutil
import os
from hypothesis import given, strategies as st, assume
from unittest.mock import Mock, patch
from client.user_identity_manager import UserIdentityManager
from shared.config import ConfigManager


class TestUserIdentityManagerProperties:
    """用户身份管理器属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_manager = ConfigManager(self.temp_dir)
        self.identity_manager = UserIdentityManager(self.config_manager)

    def teardown_method(self):
        """测试后清理"""
        shutil.rmtree(self.temp_dir)

    @given(
        user_name=st.text(min_size=1, max_size=50).filter(
            lambda x: x.strip()
            and not any(
                char in x for char in ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
            )
        )
    )
    def test_user_identity_persistence_round_trip(self, user_name):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*有效用户姓名，设置后保存并重新加载应当返回相同的姓名
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        user_name = user_name.strip()

        # 设置用户姓名
        success = self.identity_manager.set_user_name(user_name)
        assert success is True

        # 验证可以获取到相同的姓名
        retrieved_name = self.identity_manager.get_user_name()
        assert retrieved_name == user_name

        # 创建新的身份管理器实例（模拟重启）
        new_identity_manager = UserIdentityManager(self.config_manager)

        # 验证从配置文件加载的姓名一致
        loaded_name = new_identity_manager.get_user_name()
        assert loaded_name == user_name

    @given(
        invalid_name=st.one_of(
            st.text(min_size=51, max_size=100),  # 过长的姓名
            st.just(""),  # 空字符串
            st.just("   "),  # 只有空格
            st.text().filter(
                lambda x: any(
                    char in x for char in ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
                )
            ),  # 包含非法字符
        )
    )
    def test_invalid_user_name_rejection(self, invalid_name):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*无效用户姓名，系统应当拒绝设置并保持原有状态
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        # 先设置一个有效的姓名
        original_name = "测试用户"
        self.identity_manager.set_user_name(original_name)

        # 尝试设置无效姓名
        success = self.identity_manager.set_user_name(invalid_name)
        assert success is False

        # 验证原姓名保持不变
        current_name = self.identity_manager.get_user_name()
        assert current_name == original_name

    @given(
        user_names=st.lists(
            st.text(min_size=1, max_size=50).filter(
                lambda x: x.strip()
                and not any(
                    char in x for char in ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
                )
            ),
            min_size=2,
            max_size=10,
            unique=True,
        )
    )
    def test_user_identity_update_consistency(self, user_names):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*用户姓名序列，每次更新后获取的姓名应当与最后设置的姓名一致
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        for name in user_names:
            name = name.strip()

            # 设置用户姓名
            success = self.identity_manager.set_user_name(name)
            assert success is True

            # 验证立即获取的姓名正确
            retrieved_name = self.identity_manager.get_user_name()
            assert retrieved_name == name

            # 验证显示名称正确
            display_name = self.identity_manager.get_user_display_name()
            assert display_name == name

    @given(
        user_name=st.text(min_size=1, max_size=50).filter(
            lambda x: x.strip()
            and not any(
                char in x for char in ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
            )
        )
    )
    def test_user_name_validation_consistency(self, user_name):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*用户姓名，验证函数的结果应当与设置函数的结果一致
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        user_name = user_name.strip()

        # 验证姓名
        is_valid, error_msg = self.identity_manager.validate_user_name(user_name)

        # 尝试设置姓名
        set_success = self.identity_manager.set_user_name(user_name)

        # 验证结果一致性
        assert is_valid == set_success

        if is_valid:
            # 如果验证通过，应该能成功获取姓名
            retrieved_name = self.identity_manager.get_user_name()
            assert retrieved_name == user_name
            assert error_msg == ""
        else:
            # 如果验证失败，应该有错误信息
            assert error_msg != ""

    @given(
        user_name=st.text(min_size=1, max_size=50).filter(
            lambda x: x.strip()
            and not any(
                char in x for char in ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
            )
        )
    )
    def test_user_identity_clear_and_reset(self, user_name):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*已设置的用户姓名，清除后应当能重新设置新的姓名
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        user_name = user_name.strip()

        # 设置用户姓名
        success = self.identity_manager.set_user_name(user_name)
        assert success is True

        # 验证姓名已设置
        retrieved_name = self.identity_manager.get_user_name()
        assert retrieved_name == user_name

        # 清除用户配置
        clear_success = self.identity_manager.clear_user_config()
        assert clear_success is True

        # 验证姓名已清除
        cleared_name = self.identity_manager.get_user_name()
        assert cleared_name is None

        # 验证显示名称变为默认值
        display_name = self.identity_manager.get_user_display_name()
        assert display_name == "未知用户"

        # 重新设置新姓名
        new_name = "新用户"
        new_success = self.identity_manager.set_user_name(new_name)
        assert new_success is True

        # 验证新姓名设置成功
        final_name = self.identity_manager.get_user_name()
        assert final_name == new_name

    def test_user_identity_without_config_file(self):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*没有配置文件的情况，系统应当正确处理并返回None
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        # 创建新的临时目录（确保没有配置文件）
        empty_temp_dir = tempfile.mkdtemp()
        try:
            empty_config_manager = ConfigManager(empty_temp_dir)
            empty_identity_manager = UserIdentityManager(empty_config_manager)

            # 验证没有用户姓名
            name = empty_identity_manager.get_user_name()
            assert name is None

            # 验证显示名称为默认值
            display_name = empty_identity_manager.get_user_display_name()
            assert display_name == "未知用户"

        finally:
            shutil.rmtree(empty_temp_dir)

    @given(
        whitespace_name=st.one_of(
            st.just("   "),  # 只有空格
            st.just("\t\t"),  # 只有制表符
            st.just("\n\n"),  # 只有换行符
            st.just(" \t \n "),  # 混合空白字符
        )
    )
    def test_whitespace_only_name_rejection(self, whitespace_name):
        """
        **Feature: screen-monitoring-system, Property 11: 用户身份追踪**
        *对于任何*只包含空白字符的姓名，系统应当拒绝设置
        **验证需求: 需求 9.3, 9.4, 9.5**
        """
        # 尝试设置只包含空白字符的姓名
        success = self.identity_manager.set_user_name(whitespace_name)
        assert success is False

        # 验证姓名未被设置
        name = self.identity_manager.get_user_name()
        assert name is None

        # 验证验证函数也拒绝此姓名
        is_valid, error_msg = self.identity_manager.validate_user_name(whitespace_name)
        assert is_valid is False
        assert "空格" in error_msg or "空白" in error_msg
