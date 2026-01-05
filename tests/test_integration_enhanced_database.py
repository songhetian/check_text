#!/usr/bin/env python3
"""
增强数据库系统集成测试
测试完整的监控流程、多客户端连接、配置同步、用户身份管理等功能
"""

import asyncio
import json
import sys
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from shared.database_manager import DatabaseManager
from shared.database_config_manager import DatabaseConfigManager
from shared.models import MatchEvent
from server.server_app import ServerApplication


class TestEnhancedDatabaseIntegration(unittest.TestCase):
    """增强数据库系统集成测试"""

    @classmethod
    def setUpClass(cls):
        """测试类初始化"""
        # 加载数据库配置
        config_path = project_root / "config" / "database.json"
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                cls.db_config = json.load(f)
        else:
            # 使用SQLite作为测试数据库
            cls.db_config = {
                "type": "sqlite",
                "sqlite_path": "data/test_integration.db",
            }

        # 创建数据库管理器
        cls.db_manager = DatabaseManager(cls.db_config)
        cls.config_manager = DatabaseConfigManager(cls.db_manager)

    def setUp(self):
        """每个测试前的初始化"""
        self.test_user_name = f"test_user_{int(time.time())}"
        self.test_client_id = f"test_client_{int(time.time())}"

    def test_01_complete_monitoring_workflow(self):
        """测试完整的监控流程"""
        print("\n=== 测试完整的监控流程 ===")

        # 1. 创建用户
        user_id = self.db_manager.save_user(
            self.test_user_name,
            "集成测试用户",
            "integration@test.com",
            {"role": "tester"},
        )
        self.assertIsNotNone(user_id)
        print(f"✓ 用户创建成功: {self.test_user_name}")

        # 2. 添加监控文字
        text_id = self.config_manager.add_monitor_text(
            "集成测试错误", "contains", 10, "集成测试用监控文字"
        )
        self.assertTrue(text_id)
        print("✓ 监控文字添加成功")

        # 3. 模拟客户端连接
        success = self.db_manager.update_client_status(
            self.test_client_id,
            self.test_user_name,
            "192.168.1.100",
            "connected",
            {"version": "1.0.0", "os": "Test OS"},
        )
        self.assertTrue(success)
        print("✓ 客户端连接状态记录成功")

        # 4. 模拟匹配事件
        match_event = MatchEvent(
            client_id=self.test_client_id,
            user_name=self.test_user_name,
            matched_text="集成测试错误",
            original_text="系统发生了集成测试错误，需要处理",
            timestamp=datetime.now(),
            screen_region=None,
            match_type="contains",
            screenshot_data=None,
        )

        record_id = self.db_manager.save_match_record(match_event)
        self.assertIsNotNone(record_id)
        print("✓ 匹配事件记录成功")

        # 5. 验证数据完整性
        # 验证用户信息
        user_info = self.db_manager.get_user(self.test_user_name)
        self.assertIsNotNone(user_info)
        self.assertEqual(user_info["display_name"], "集成测试用户")

        # 验证监控文字
        monitor_texts = self.config_manager.get_monitor_texts()
        test_text = next(
            (t for t in monitor_texts if t["text_content"] == "集成测试错误"), None
        )
        self.assertIsNotNone(test_text)

        # 验证客户端状态
        active_clients = self.db_manager.get_active_clients()
        test_client = next(
            (c for c in active_clients if c["client_id"] == self.test_client_id), None
        )
        self.assertIsNotNone(test_client)

        print("✓ 数据完整性验证成功")

        # 清理测试数据
        self.config_manager.remove_monitor_text(text_id)
        self.db_manager.update_client_status(
            self.test_client_id, self.test_user_name, "192.168.1.100", "disconnected"
        )

    def test_02_multi_client_connections(self):
        """测试多客户端并发连接"""
        print("\n=== 测试多客户端并发连接 ===")

        # 创建多个测试用户和客户端
        test_clients = []
        for i in range(3):
            user_name = f"multi_user_{i}_{int(time.time())}"
            client_id = f"multi_client_{i}_{int(time.time())}"

            # 创建用户
            user_id = self.db_manager.save_user(
                user_name, f"多客户端测试用户{i+1}", f"multi{i}@test.com"
            )
            self.assertIsNotNone(user_id)

            # 连接客户端
            success = self.db_manager.update_client_status(
                client_id,
                user_name,
                f"192.168.1.{100+i}",
                "connected",
                {"client_index": i},
            )
            self.assertTrue(success)

            test_clients.append((user_name, client_id))

        print(f"✓ 成功创建并连接 {len(test_clients)} 个客户端")

        # 验证所有客户端都处于活跃状态
        active_clients = self.db_manager.get_active_clients()
        active_client_ids = [c["client_id"] for c in active_clients]

        for user_name, client_id in test_clients:
            self.assertIn(client_id, active_client_ids)

        print("✓ 多客户端连接状态验证成功")

        # 清理测试数据
        for user_name, client_id in test_clients:
            self.db_manager.update_client_status(
                client_id, user_name, "192.168.1.100", "disconnected"
            )

    def test_03_configuration_sync(self):
        """测试配置同步和实时更新"""
        print("\n=== 测试配置同步和实时更新 ===")

        # 获取当前配置
        original_config = self.config_manager.load_config()
        original_volume = original_config.get("audio", {}).get("volume", 50)

        # 更新音频配置
        new_volume = 75 if original_volume != 75 else 80
        success = self.config_manager.update_audio_config({"volume": new_volume})
        self.assertTrue(success)
        print(f"✓ 音频配置更新成功: {original_volume} -> {new_volume}")

        # 验证配置更新
        updated_config = self.config_manager.load_config()
        self.assertEqual(updated_config["audio"]["volume"], new_volume)
        print("✓ 配置同步验证成功")

        # 测试监控文字动态更新
        original_count = len(self.config_manager.get_monitor_texts())

        text_id = self.config_manager.add_monitor_text(
            "配置同步测试", "exact", 5, "配置同步测试用监控文字"
        )
        self.assertTrue(text_id)

        new_count = len(self.config_manager.get_monitor_texts())
        self.assertEqual(new_count, original_count + 1)
        print("✓ 监控文字动态更新成功")

        # 恢复原始配置
        self.config_manager.update_audio_config({"volume": original_volume})
        self.config_manager.remove_monitor_text(text_id)

    def test_04_user_identity_management(self):
        """测试用户身份管理和显示"""
        print("\n=== 测试用户身份管理和显示 ===")

        # 创建测试用户
        test_users = [
            ("identity_user1", "身份测试用户1", "user1@identity.test"),
            ("identity_user2", "身份测试用户2", "user2@identity.test"),
            ("identity_user3", "身份测试用户3", "user3@identity.test"),
        ]

        created_users = []
        for user_name, display_name, email in test_users:
            user_id = self.db_manager.save_user(
                user_name,
                display_name,
                email,
                {"department": "测试部", "role": "tester"},
            )
            self.assertIsNotNone(user_id)
            created_users.append(user_name)

        print(f"✓ 成功创建 {len(created_users)} 个测试用户")

        # 测试用户信息查询
        for user_name in created_users:
            user_info = self.db_manager.get_user(user_name)
            self.assertIsNotNone(user_info)
            self.assertEqual(user_info["user_name"], user_name)
            self.assertIn("department", user_info["preferences"])

        print("✓ 用户信息查询验证成功")

        # 测试用户登录时间更新
        for user_name in created_users:
            success = self.db_manager.update_user_login(user_name)
            self.assertTrue(success)

            # 验证登录时间已更新
            user_info = self.db_manager.get_user(user_name)
            self.assertIsNotNone(user_info["last_login"])

        print("✓ 用户登录时间更新成功")

    def test_05_screenshot_transmission(self):
        """测试截图传输和显示功能"""
        print("\n=== 测试截图传输和显示功能 ===")

        # 创建模拟截图数据
        mock_screenshot_data = b"mock_screenshot_data_for_testing"

        # 创建带截图的匹配事件
        match_event = MatchEvent(
            client_id=self.test_client_id,
            user_name=self.test_user_name,
            matched_text="截图测试",
            original_text="这是一个截图测试事件",
            timestamp=datetime.now(),
            screen_region=None,
            match_type="contains",
            screenshot_data=mock_screenshot_data,
        )

        # 保存匹配记录
        record_id = self.db_manager.save_match_record(match_event)
        self.assertIsNotNone(record_id)
        print("✓ 带截图的匹配事件记录成功")

        # 验证截图文件保存（如果实现了文件保存功能）
        # 这里主要验证记录保存成功，实际的截图文件保存取决于具体实现
        print("✓ 截图传输功能测试完成")

    def test_06_history_records(self):
        """测试历史记录保存和查询功能"""
        print("\n=== 测试历史记录保存和查询功能 ===")

        # 创建多个历史记录
        test_events = [
            ("历史测试1", "这是第一个历史测试事件", "contains"),
            ("历史测试2", "这是第二个历史测试事件", "exact"),
            ("历史测试3", "这是第三个历史测试事件", "regex"),
        ]

        saved_records = []
        for matched_text, original_text, match_type in test_events:
            match_event = MatchEvent(
                client_id=self.test_client_id,
                user_name=self.test_user_name,
                matched_text=matched_text,
                original_text=original_text,
                timestamp=datetime.now(),
                screen_region=None,
                match_type=match_type,
                screenshot_data=None,
            )

            record_id = self.db_manager.save_match_record(match_event)
            self.assertIsNotNone(record_id)
            saved_records.append(record_id)

        print(f"✓ 成功保存 {len(saved_records)} 个历史记录")

        # 验证记录保存成功
        # 注意：这里需要实现查询功能才能完全验证
        # 目前主要验证保存操作成功
        print("✓ 历史记录保存功能测试完成")

    def test_07_server_application_integration(self):
        """测试服务器应用程序集成"""
        print("\n=== 测试服务器应用程序集成 ===")

        try:
            # 创建服务器应用程序实例
            server_app = ServerApplication()
            self.assertIsNotNone(server_app)
            print("✓ 服务器应用程序创建成功")

            # 验证数据库管理器初始化
            self.assertIsNotNone(server_app.db_manager)
            self.assertIsNotNone(server_app.config_manager)
            print("✓ 数据库管理器初始化成功")

            # 验证配置加载
            config = server_app.config
            self.assertIsNotNone(config)
            self.assertIn("server", config)
            self.assertIn("client", config)
            self.assertIn("monitor", config)
            print("✓ 配置加载验证成功")

            # 测试服务器状态获取
            status = server_app.get_server_status()
            self.assertIsNotNone(status)
            self.assertIn("running", status)
            self.assertIn("client_count", status)
            print("✓ 服务器状态获取成功")

        except Exception as e:
            self.fail(f"服务器应用程序集成测试失败: {e}")

    def test_08_performance_and_memory_optimization(self):
        """测试性能和内存使用优化"""
        print("\n=== 测试性能和内存使用优化 ===")

        import psutil
        import os

        # 获取当前进程
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB

        print(f"初始内存使用: {initial_memory:.2f} MB")

        # 执行大量数据库操作
        start_time = time.time()

        # 创建大量用户
        user_count = 50
        created_users = []
        for i in range(user_count):
            user_name = f"perf_user_{i}_{int(time.time())}"
            user_id = self.db_manager.save_user(
                user_name, f"性能测试用户{i}", f"perf{i}@test.com"
            )
            if user_id:
                created_users.append(user_name)

        # 创建大量客户端连接
        for i, user_name in enumerate(created_users):
            client_id = f"perf_client_{i}_{int(time.time())}"
            self.db_manager.update_client_status(
                client_id, user_name, f"192.168.2.{i % 255}", "connected"
            )

        # 创建大量匹配记录
        for i, user_name in enumerate(created_users):
            match_event = MatchEvent(
                client_id=f"perf_client_{i}",
                user_name=user_name,
                matched_text=f"性能测试{i}",
                original_text=f"这是第{i}个性能测试事件",
                timestamp=datetime.now(),
                screen_region=None,
                match_type="contains",
                screenshot_data=None,
            )
            self.db_manager.save_match_record(match_event)

        end_time = time.time()
        final_memory = process.memory_info().rss / 1024 / 1024  # MB

        execution_time = end_time - start_time
        memory_increase = final_memory - initial_memory

        print(f"执行时间: {execution_time:.2f} 秒")
        print(f"最终内存使用: {final_memory:.2f} MB")
        print(f"内存增长: {memory_increase:.2f} MB")

        # 性能断言
        self.assertLess(execution_time, 30.0, "执行时间应该在30秒内")
        self.assertLess(memory_increase, 100.0, "内存增长应该在100MB内")

        print("✓ 性能和内存优化测试通过")


def run_integration_tests():
    """运行集成测试"""
    print("🚀 开始运行增强数据库系统集成测试")
    print("=" * 60)

    # 创建测试套件
    test_suite = unittest.TestLoader().loadTestsFromTestCase(
        TestEnhancedDatabaseIntegration
    )

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)

    # 输出测试结果
    print("\n" + "=" * 60)
    print("🎯 集成测试结果汇总")
    print(f"总测试数: {result.testsRun}")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"失败: {len(result.failures)}")
    print(f"错误: {len(result.errors)}")

    if result.failures:
        print("\n❌ 失败的测试:")
        for test, traceback in result.failures:
            print(f"  - {test}: {traceback}")

    if result.errors:
        print("\n💥 错误的测试:")
        for test, traceback in result.errors:
            print(f"  - {test}: {traceback}")

    success = len(result.failures) == 0 and len(result.errors) == 0

    if success:
        print("\n🎉 所有集成测试通过！增强数据库系统工作正常。")
    else:
        print("\n❌ 部分集成测试失败，请检查系统配置。")

    return success


if __name__ == "__main__":
    success = run_integration_tests()
    sys.exit(0 if success else 1)
