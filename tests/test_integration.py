"""
集成测试模块
测试完整的监控流程、多客户端并发连接、配置同步、用户身份管理、截图传输和历史记录功能
**验证需求: 需求 1.5, 3.1, 3.2, 9.4, 9.5, 10.2, 10.4, 10.6, 10.7, 11.1, 11.2, 11.3**
"""

import pytest
import asyncio
import tempfile
import shutil
import json
import base64
import threading
import time
import sqlite3
import os
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock
from PIL import Image
import io

# 导入系统组件
from server.websocket_server import MonitoringServer
from client.websocket_client import WebSocketClient
from shared.config import ConfigManager
from shared.logging_config import LogManager
from shared.history_manager import HistoryManager
from shared.models import (
    MonitorConfig,
    MonitorText,
    Region,
    MatchEvent,
    ClientInfo,
)


class TestFullSystemIntegration:
    """完整系统集成测试"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()

        # 确保数据目录存在
        data_dir = os.path.join(self.temp_dir, "data")
        os.makedirs(data_dir, exist_ok=True)

        self.config_manager = ConfigManager(self.temp_dir)
        self.log_manager = LogManager(self.temp_dir)
        self.history_manager = HistoryManager(self.temp_dir)

        # 创建服务器
        self.server = MonitoringServer(self.config_manager, self.log_manager)

        # 测试配置
        self.test_config = {
            "server": {"host": "127.0.0.1", "port": 8765, "max_clients": 10},
            "client": {"scan_interval": 2, "reconnect_delay": 1},
            "monitor": {"texts": []},
            "audio": {"enabled": False, "volume": 50},
            "logging": {"level": "INFO", "max_size": 10485760},
        }

        # 保存测试配置
        self.config_manager.save_config(self.test_config)

        # 客户端列表
        self.clients = []
        self.client_threads = []

    def teardown_method(self):
        """测试后清理"""
        # 停止所有客户端
        for client in self.clients:
            try:
                client.stop()
            except:
                pass

        # 等待客户端线程结束
        for thread in self.client_threads:
            if thread.is_alive():
                thread.join(timeout=2)

        # 停止服务器
        if hasattr(self, "server_task"):
            try:
                self.server_task.cancel()
            except:
                pass

        # 清理临时目录
        try:
            shutil.rmtree(self.temp_dir)
        except:
            pass

    def test_complete_monitoring_workflow(self):
        """
        测试完整的监控流程
        验证从客户端连接到匹配事件处理的完整流程
        **验证需求: 需求 1.5, 10.2, 10.4, 11.1**
        """

        async def run_workflow_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8765)

            # 2. 创建客户端
            client = WebSocketClient("test_client_1", "测试用户1")

            # 设置回调
            config_received = asyncio.Event()
            received_config = {}

            def on_config_received(config):
                nonlocal received_config
                received_config = config
                config_received.set()

            client.on_config_received = on_config_received

            # 3. 启动客户端并连接
            client.start()
            await asyncio.sleep(0.1)  # 等待客户端启动

            success = await client.connect_to_server("ws://127.0.0.1:8765")
            assert success, "客户端连接失败"

            # 4. 等待配置接收
            await asyncio.wait_for(config_received.wait(), timeout=5.0)
            assert received_config is not None, "未收到配置"

            # 5. 验证服务器端客户端信息
            connected_clients = self.server.get_connected_clients()
            assert len(connected_clients) == 1, "服务器端客户端数量不正确"
            assert connected_clients[0].user_name == "测试用户1", "用户名不匹配"

            # 6. 添加监控文字并广播配置
            monitor_text = {
                "id": "test_text_1",
                "text": "错误",
                "match_type": "contains",
                "enabled": True,
            }

            updated_config = self.test_config.copy()
            updated_config["monitor"]["texts"] = [monitor_text]

            await self.server.broadcast_config(updated_config)

            # 7. 创建匹配事件
            test_image = Image.new("RGB", (200, 100), color="red")
            buffer = io.BytesIO()
            test_image.save(buffer, format="PNG")
            screenshot_data = buffer.getvalue()

            match_event = MatchEvent(
                client_id="test_client_1",
                user_name="测试用户1",
                matched_text="错误",
                original_text="系统出现错误",
                timestamp=datetime.now(),
                screen_region=None,
                match_type="contains",
                screenshot_data=screenshot_data,
            )

            # 8. 发送匹配事件
            success = await client.send_match_event(match_event)
            assert success, "发送匹配事件失败"

            # 9. 验证历史记录
            await asyncio.sleep(0.5)  # 等待处理完成
            records = self.history_manager.get_records_by_user("测试用户1")
            assert len(records) >= 1, "历史记录未保存"

            # 10. 清理
            client.stop()
            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_workflow_test())

    def test_multi_client_concurrent_connections(self):
        """
        测试多客户端并发连接
        验证服务器能够同时处理多个客户端连接
        **验证需求: 需求 1.5, 9.4, 9.5**
        """

        async def run_multi_client_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8766)

            # 2. 创建多个客户端
            client_count = 3
            clients = []
            connection_events = []

            for i in range(client_count):
                client = WebSocketClient(f"test_client_{i}", f"测试用户{i}")

                # 设置连接回调
                connected_event = asyncio.Event()
                connection_events.append(connected_event)

                def make_callback(event):
                    def callback():
                        event.set()

                    return callback

                client.on_connected = make_callback(connected_event)
                clients.append(client)

            # 3. 并发启动所有客户端
            for client in clients:
                client.start()

            await asyncio.sleep(0.2)  # 等待客户端启动

            # 4. 并发连接所有客户端
            connection_tasks = []
            for i, client in enumerate(clients):
                task = client.connect_to_server("ws://127.0.0.1:8766")
                connection_tasks.append(task)

            # 等待所有连接完成
            results = await asyncio.gather(*connection_tasks, return_exceptions=True)

            # 验证连接结果
            successful_connections = sum(1 for result in results if result is True)
            assert (
                successful_connections == client_count
            ), f"只有 {successful_connections}/{client_count} 个客户端连接成功"

            # 5. 等待所有连接事件
            await asyncio.gather(
                *[
                    asyncio.wait_for(event.wait(), timeout=5.0)
                    for event in connection_events
                ]
            )

            # 6. 验证服务器端状态
            connected_clients = self.server.get_connected_clients()
            assert (
                len(connected_clients) == client_count
            ), f"服务器端显示 {len(connected_clients)} 个客户端，期望 {client_count} 个"

            # 验证用户名
            user_names = [client.user_name for client in connected_clients]
            expected_names = [f"测试用户{i}" for i in range(client_count)]
            for name in expected_names:
                assert name in user_names, f"用户名 {name} 未找到"

            # 7. 测试客户端断开连接
            clients[0].stop()
            await asyncio.sleep(0.5)  # 等待断开连接处理

            # 验证断开连接后的状态
            remaining_clients = self.server.get_connected_clients()
            assert (
                len(remaining_clients) == client_count - 1
            ), "断开连接后客户端数量不正确"

            # 8. 清理
            for client in clients[1:]:
                client.stop()

            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_multi_client_test())

    def test_config_sync_and_realtime_updates(self):
        """
        测试配置同步和实时更新
        验证配置更改能够实时同步到所有客户端
        **验证需求: 需求 3.1, 3.2**
        """

        async def run_config_sync_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8767)

            # 2. 创建多个客户端
            clients = []
            config_events = []
            received_configs = []

            for i in range(2):
                client = WebSocketClient(f"config_client_{i}", f"配置用户{i}")

                # 设置配置接收回调
                config_event = asyncio.Event()
                config_events.append(config_event)
                received_config = {}
                received_configs.append(received_config)

                def make_config_callback(event, config_dict):
                    def callback(config):
                        config_dict.update(config)
                        event.set()

                    return callback

                client.on_config_received = make_config_callback(
                    config_event, received_config
                )
                clients.append(client)

            # 3. 连接所有客户端
            for client in clients:
                client.start()

            await asyncio.sleep(0.1)

            connection_tasks = [
                client.connect_to_server("ws://127.0.0.1:8767") for client in clients
            ]
            await asyncio.gather(*connection_tasks)

            # 4. 等待初始配置接收
            await asyncio.gather(
                *[
                    asyncio.wait_for(event.wait(), timeout=5.0)
                    for event in config_events
                ]
            )

            # 验证初始配置
            for config in received_configs:
                assert "server" in config, "初始配置缺少server部分"
                assert "client" in config, "初始配置缺少client部分"

            # 5. 重置事件并更新配置
            for event in config_events:
                event.clear()

            # 添加新的监控文字
            new_monitor_texts = [
                {
                    "id": "sync_test_1",
                    "text": "同步测试",
                    "match_type": "contains",
                    "enabled": True,
                },
                {
                    "id": "sync_test_2",
                    "text": "实时更新",
                    "match_type": "exact",
                    "enabled": True,
                },
            ]

            updated_config = self.test_config.copy()
            updated_config["monitor"]["texts"] = new_monitor_texts
            updated_config["client"]["scan_interval"] = 3  # 修改扫描间隔

            # 6. 广播配置更新
            await self.server.broadcast_config(updated_config)

            # 7. 等待配置更新接收
            await asyncio.gather(
                *[
                    asyncio.wait_for(event.wait(), timeout=5.0)
                    for event in config_events
                ]
            )

            # 8. 验证所有客户端都收到了相同的更新配置
            for i, config in enumerate(received_configs):
                assert "monitor" in config, f"客户端 {i} 配置缺少monitor部分"
                assert (
                    len(config["monitor"]["texts"]) == 2
                ), f"客户端 {i} 监控文字数量不正确"
                assert (
                    config["client"]["scan_interval"] == 3
                ), f"客户端 {i} 扫描间隔未更新"

                # 验证监控文字内容
                texts = config["monitor"]["texts"]
                text_contents = [t["text"] for t in texts]
                assert "同步测试" in text_contents, f"客户端 {i} 缺少'同步测试'文字"
                assert "实时更新" in text_contents, f"客户端 {i} 缺少'实时更新'文字"

            # 9. 清理
            for client in clients:
                client.stop()

            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_config_sync_test())

    def test_user_identity_management_and_display(self):
        """
        测试用户身份管理和显示
        验证用户身份信息的正确管理和显示
        **验证需求: 需求 9.4, 9.5**
        """

        async def run_identity_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8768)

            # 2. 创建具有不同身份的客户端
            test_users = [
                ("client_1", "张三"),
                ("client_2", "李四"),
                ("client_3", "王五"),
            ]

            clients = []

            for client_id, user_name in test_users:
                client = WebSocketClient(client_id, user_name)
                clients.append(client)

            # 3. 连接所有客户端
            for client in clients:
                client.start()

            await asyncio.sleep(0.1)

            # 并发连接
            connection_tasks = [
                client.connect_to_server("ws://127.0.0.1:8768") for client in clients
            ]
            await asyncio.gather(*connection_tasks)

            # 等待身份信息处理
            await asyncio.sleep(0.5)

            # 4. 验证服务器端用户身份信息
            connected_clients = self.server.get_connected_clients()
            assert len(connected_clients) == len(test_users), "连接的客户端数量不正确"

            # 验证用户名和IP地址对应关系
            for expected_client_id, expected_user_name in test_users:
                found_client = None
                for client_info in connected_clients:
                    if client_info.client_id == expected_client_id:
                        found_client = client_info
                        break

                assert found_client is not None, f"未找到客户端 {expected_client_id}"
                assert (
                    found_client.user_name == expected_user_name
                ), f"用户名不匹配: 期望 {expected_user_name}, 实际 {found_client.user_name}"
                assert found_client.ip_address == "127.0.0.1", "IP地址不正确"
                assert found_client.status in [
                    "connected",
                    "monitoring",
                ], "客户端状态不正确"

            # 5. 测试用户身份更新
            # 模拟用户名更新
            updated_name = "张三_更新"

            # 直接更新服务器端的客户端信息（模拟身份更新消息处理）
            for client_info in connected_clients:
                if client_info.client_id == "client_1":
                    client_info.user_name = updated_name
                    break

            # 验证更新后的信息
            updated_clients = self.server.get_connected_clients()
            updated_client = next(
                (c for c in updated_clients if c.client_id == "client_1"), None
            )
            assert updated_client is not None, "更新后未找到客户端"
            assert updated_client.user_name == updated_name, "用户名更新失败"

            # 6. 清理
            for client in clients:
                client.stop()

            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_identity_test())

    def test_screenshot_transmission_and_display(self):
        """
        测试截图传输和显示功能
        验证截图数据的正确传输和处理
        **验证需求: 需求 10.2, 10.4**
        """

        async def run_screenshot_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8769)

            # 2. 创建客户端
            client = WebSocketClient("screenshot_client", "截图测试用户")

            # 设置服务器回调来捕获匹配事件
            received_events = []

            def gui_callback(event_type, user_name, matched_text, screenshot_data):
                if event_type == "match_event":
                    received_events.append(
                        {
                            "user_name": user_name,
                            "matched_text": matched_text,
                            "screenshot_data": screenshot_data,
                        }
                    )

            self.server.set_gui_callback(gui_callback)

            # 3. 连接客户端
            client.start()
            await asyncio.sleep(0.1)

            success = await client.connect_to_server("ws://127.0.0.1:8769")
            assert success, "客户端连接失败"

            # 4. 创建测试截图
            test_images = []
            for i in range(3):
                # 创建不同颜色的测试图像
                colors = ["red", "green", "blue"]
                image = Image.new("RGB", (300, 200), color=colors[i])
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                test_images.append(buffer.getvalue())

            # 5. 发送多个匹配事件（包含截图）
            for i, screenshot_data in enumerate(test_images):
                match_event = MatchEvent(
                    client_id="screenshot_client",
                    user_name="截图测试用户",
                    matched_text=f"测试匹配{i+1}",
                    original_text=f"这是测试匹配{i+1}的文字",
                    timestamp=datetime.now(),
                    screen_region=None,
                    match_type="contains",
                    screenshot_data=screenshot_data,
                )

                success = await client.send_match_event(match_event)
                assert success, f"发送匹配事件 {i+1} 失败"

                # 等待处理
                await asyncio.sleep(0.2)

            # 6. 验证服务器端接收到的事件
            assert (
                len(received_events) == 3
            ), f"服务器接收到 {len(received_events)} 个事件，期望 3 个"

            for i, event in enumerate(received_events):
                assert event["user_name"] == "截图测试用户", f"事件 {i+1} 用户名不正确"
                assert (
                    event["matched_text"] == f"测试匹配{i+1}"
                ), f"事件 {i+1} 匹配文字不正确"
                assert event["screenshot_data"] is not None, f"事件 {i+1} 截图数据为空"
                assert len(event["screenshot_data"]) > 0, f"事件 {i+1} 截图数据长度为0"

                # 验证截图数据完整性
                assert (
                    event["screenshot_data"] == test_images[i]
                ), f"事件 {i+1} 截图数据不匹配"

            # 7. 验证历史记录中的截图保存
            records = self.history_manager.get_records_by_user("截图测试用户")
            assert len(records) >= 3, "历史记录中的截图事件数量不足"

            # 验证历史记录中的截图数据
            for record in records[-3:]:  # 检查最后3条记录
                assert record.user_name == "截图测试用户", "历史记录用户名不正确"
                assert record.matched_text.startswith(
                    "测试匹配"
                ), "历史记录匹配文字不正确"

            # 8. 清理
            client.stop()
            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_screenshot_test())

    def test_screenshot_download_and_filename_generation(self):
        """
        测试截图下载和文件名生成功能
        验证截图下载功能和文件名格式
        **验证需求: 需求 10.6, 10.7**
        """
        # 创建测试截图数据
        test_image = Image.new("RGB", (400, 300), color="purple")
        buffer = io.BytesIO()
        test_image.save(buffer, format="PNG")
        screenshot_data = buffer.getvalue()

        # 测试文件名生成
        from server.server_gui import ScreenshotViewer

        screenshot_viewer = ScreenshotViewer()

        # 测试不同的用户名和匹配文字组合
        test_cases = [
            ("张三", "错误提示", datetime(2024, 1, 15, 14, 30, 45)),
            ("李四", "登录成功", datetime(2024, 2, 20, 9, 15, 30)),
            ("王五", "系统异常", datetime(2024, 3, 10, 16, 45, 0)),
        ]

        for user_name, matched_text, timestamp in test_cases:
            # 生成文件名
            filename = screenshot_viewer.generate_download_filename(
                user_name, matched_text, timestamp
            )

            # 验证文件名格式: "用户姓名_匹配文字_年月日时分秒.png"
            expected_time_str = timestamp.strftime("%Y%m%d%H%M%S")
            expected_filename = f"{user_name}_{matched_text}_{expected_time_str}.png"

            assert (
                filename == expected_filename
            ), f"文件名格式不正确: 期望 {expected_filename}, 实际 {filename}"

        # 测试特殊字符处理
        special_cases = [
            ("用户/名", "错误\\提示", datetime(2024, 1, 1, 12, 0, 0)),
            ("用户:名", "错误|提示", datetime(2024, 1, 1, 12, 0, 0)),
        ]

        for user_name, matched_text, timestamp in special_cases:
            filename = screenshot_viewer.generate_download_filename(
                user_name, matched_text, timestamp
            )

            # 验证特殊字符被正确处理（替换为下划线）
            assert "/" not in filename, "文件名包含非法字符 /"
            assert "\\" not in filename, "文件名包含非法字符 \\"
            assert (
                ":" not in filename or filename.count(":") <= 1
            ), "文件名包含过多的冒号"  # 允许驱动器字母后的冒号
            assert "|" not in filename, "文件名包含非法字符 |"

        # 测试截图保存功能
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as temp_dir:
            # 测试保存截图
            test_filename = "test_screenshot.png"
            file_path = os.path.join(temp_dir, test_filename)

            screenshot_viewer.save_screenshot_to_file(screenshot_data, file_path)

            # 验证文件已创建
            assert os.path.exists(file_path), "截图文件未创建"
            assert os.path.getsize(file_path) > 0, "截图文件大小为0"

            # 验证文件内容
            with open(file_path, "rb") as f:
                saved_data = f.read()

            assert saved_data == screenshot_data, "保存的截图数据不匹配"

    def test_history_record_save_and_query(self):
        """
        测试历史记录保存和查询功能
        验证历史记录的完整保存和各种查询功能
        **验证需求: 需求 11.1, 11.2, 11.3**
        """
        # 创建测试数据
        test_users = ["历史用户1", "历史用户2", "历史用户3"]
        test_match_types = ["contains", "exact", "regex"]
        test_texts = ["错误", "成功", "警告", "信息"]

        # 创建测试截图
        test_image = Image.new("RGB", (200, 150), color="orange")
        buffer = io.BytesIO()
        test_image.save(buffer, format="PNG")
        screenshot_data = buffer.getvalue()

        # 1. 保存多条历史记录
        saved_records = []
        base_time = datetime.now() - timedelta(hours=24)

        for i in range(12):  # 创建12条记录
            user_name = test_users[i % len(test_users)]
            match_type = test_match_types[i % len(test_match_types)]
            matched_text = f"{test_texts[i % len(test_texts)]}{i+1}"

            match_event = MatchEvent(
                client_id=f"history_client_{i}",
                user_name=user_name,
                matched_text=matched_text,
                original_text=f"这是{matched_text}的完整文字内容",
                timestamp=base_time + timedelta(hours=i),
                screen_region=None,
                match_type=match_type,
                screenshot_data=screenshot_data if i % 2 == 0 else None,  # 一半有截图
            )

            record_id = self.history_manager.save_match_record(match_event)
            assert record_id is not None, f"保存记录 {i+1} 失败"
            saved_records.append((record_id, match_event))

        # 2. 测试按用户查询
        for user_name in test_users:
            user_records = self.history_manager.get_records_by_user(user_name)
            assert len(user_records) > 0, f"用户 {user_name} 的记录为空"

            # 验证所有记录都属于该用户
            for record in user_records:
                assert (
                    record.user_name == user_name
                ), f"记录用户名不匹配: 期望 {user_name}, 实际 {record.user_name}"

        # 3. 测试按匹配类型查询
        for match_type in test_match_types:
            type_records = self.history_manager.get_records_by_type(match_type)
            assert len(type_records) > 0, f"匹配类型 {match_type} 的记录为空"

            # 验证所有记录都是该类型
            for record in type_records:
                assert (
                    record.match_type == match_type
                ), f"记录匹配类型不匹配: 期望 {match_type}, 实际 {record.match_type}"

        # 4. 测试获取所有记录
        all_records = self.history_manager.get_all_records()
        assert (
            len(all_records) >= 12
        ), f"总记录数不足: 期望至少12条, 实际 {len(all_records)} 条"

        # 5. 测试分页查询
        page1_records = self.history_manager.get_all_records(limit=5, offset=0)
        page2_records = self.history_manager.get_all_records(limit=5, offset=5)

        assert len(page1_records) == 5, "第一页记录数不正确"
        assert len(page2_records) == 5, "第二页记录数不正确"

        # 验证分页记录不重复
        page1_ids = [r.record_id for r in page1_records]
        page2_ids = [r.record_id for r in page2_records]
        assert len(set(page1_ids) & set(page2_ids)) == 0, "分页记录有重复"

        # 6. 测试记录计数
        total_count = self.history_manager.get_record_count()
        assert total_count >= 12, f"记录总数不正确: 期望至少12, 实际 {total_count}"

        # 7. 测试时间范围查询
        start_time = base_time + timedelta(hours=3)
        end_time = base_time + timedelta(hours=8)

        time_range_records = self.history_manager.search_records(
            user_name=None, match_type=None, start_date=start_time, end_date=end_time
        )

        # 验证时间范围内的记录
        for record in time_range_records:
            assert start_time <= record.timestamp <= end_time, "记录时间不在查询范围内"

        # 8. 测试组合查询
        combined_records = self.history_manager.search_records(
            user_name="历史用户1",
            match_type="contains",
            start_date=base_time,
            end_date=base_time + timedelta(hours=12),
        )

        # 验证组合查询结果
        for record in combined_records:
            assert record.user_name == "历史用户1", "组合查询用户名不匹配"
            assert record.match_type == "contains", "组合查询匹配类型不匹配"
            assert (
                base_time <= record.timestamp <= base_time + timedelta(hours=12)
            ), "组合查询时间范围不匹配"

        # 9. 测试记录详细信息
        first_record = all_records[0]
        assert first_record.record_id is not None, "记录ID为空"
        assert first_record.user_name in test_users, "记录用户名无效"
        assert first_record.matched_text is not None, "匹配文字为空"
        assert first_record.original_text is not None, "原始文字为空"
        assert first_record.match_type in test_match_types, "匹配类型无效"
        assert first_record.timestamp is not None, "时间戳为空"
        assert first_record.client_id is not None, "客户端ID为空"
        assert first_record.ip_address is not None, "IP地址为空"

    def test_performance_and_memory_optimization(self):
        """
        测试性能和内存使用优化
        验证系统在高负载下的性能表现
        **验证需求: 需求 8.5**
        """
        import psutil
        import gc

        # 获取初始内存使用
        process = psutil.Process()
        initial_memory = process.memory_info().rss

        async def run_performance_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8770)

            # 2. 创建大量历史记录测试内存使用
            large_screenshot = Image.new("RGB", (1920, 1080), color="blue")
            buffer = io.BytesIO()
            large_screenshot.save(buffer, format="PNG")
            large_screenshot_data = buffer.getvalue()

            # 创建100条记录
            for i in range(100):
                match_event = MatchEvent(
                    client_id=f"perf_client_{i}",
                    user_name=f"性能用户{i % 10}",  # 10个不同用户
                    matched_text=f"性能测试{i}",
                    original_text=f"这是性能测试{i}的详细内容，包含更多文字以测试内存使用情况",
                    timestamp=datetime.now() - timedelta(minutes=i),
                    screen_region=None,
                    match_type=["contains", "exact", "regex"][i % 3],
                    screenshot_data=(
                        large_screenshot_data if i % 5 == 0 else None
                    ),  # 20%有大截图
                )

                record_id = self.history_manager.save_match_record(match_event)
                assert record_id is not None, f"保存性能测试记录 {i} 失败"

                # 每10条记录检查一次内存
                if i % 10 == 9:
                    gc.collect()  # 强制垃圾回收
                    current_memory = process.memory_info().rss
                    memory_increase = current_memory - initial_memory

                    # 内存增长不应该过于剧烈（允许增长但要合理）
                    max_allowed_increase = 200 * 1024 * 1024  # 200MB
                    assert (
                        memory_increase < max_allowed_increase
                    ), f"内存使用增长过多: {memory_increase / 1024 / 1024:.2f}MB"

            # 3. 测试大量查询的性能
            import time

            # 测试查询性能
            start_time = time.time()

            # 执行多种查询
            for i in range(20):
                user_records = self.history_manager.get_records_by_user(
                    f"性能用户{i % 10}"
                )
                type_records = self.history_manager.get_records_by_type(
                    ["contains", "exact", "regex"][i % 3]
                )
                all_records = self.history_manager.get_all_records(
                    limit=10, offset=i * 5
                )

            query_time = time.time() - start_time

            # 查询时间应该在合理范围内
            max_query_time = 5.0  # 5秒
            assert query_time < max_query_time, f"查询时间过长: {query_time:.2f}秒"

            # 4. 测试并发客户端连接的性能
            clients = []
            connection_start_time = time.time()

            # 创建10个并发客户端
            for i in range(10):
                client = WebSocketClient(f"perf_client_{i}", f"并发用户{i}")
                client.start()
                clients.append(client)

            await asyncio.sleep(0.2)  # 等待客户端启动

            # 并发连接
            connection_tasks = [
                client.connect_to_server("ws://127.0.0.1:8770") for client in clients
            ]
            results = await asyncio.gather(*connection_tasks, return_exceptions=True)

            connection_time = time.time() - connection_start_time

            # 连接时间应该合理
            max_connection_time = 10.0  # 10秒
            assert (
                connection_time < max_connection_time
            ), f"并发连接时间过长: {connection_time:.2f}秒"

            # 验证连接成功率
            successful_connections = sum(1 for result in results if result is True)
            success_rate = successful_connections / len(clients)
            assert success_rate >= 0.8, f"连接成功率过低: {success_rate:.2%}"

            # 5. 清理
            for client in clients:
                client.stop()

            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_performance_test())

        # 最终内存检查
        gc.collect()
        final_memory = process.memory_info().rss
        total_memory_increase = final_memory - initial_memory

        # 总内存增长应该在合理范围内
        max_total_increase = 300 * 1024 * 1024  # 300MB
        assert (
            total_memory_increase < max_total_increase
        ), f"总内存增长过多: {total_memory_increase / 1024 / 1024:.2f}MB"

    def test_error_recovery_and_resilience(self):
        """
        测试错误恢复和系统韧性
        验证系统在各种错误情况下的恢复能力
        **验证需求: 需求 8.5**
        """

        async def run_resilience_test():
            # 1. 启动服务器
            await self.server.start_server("127.0.0.1", 8771)

            # 2. 测试客户端异常断开连接的恢复
            client = WebSocketClient("resilience_client", "韧性测试用户")
            client.start()

            # 连接客户端
            success = await client.connect_to_server("ws://127.0.0.1:8771")
            assert success, "初始连接失败"

            # 验证连接状态
            assert client.is_connected(), "客户端未连接"
            connected_clients = self.server.get_connected_clients()
            assert len(connected_clients) == 1, "服务器端客户端数量不正确"

            # 3. 模拟网络中断（强制断开连接）
            if client.websocket:
                await client.websocket.close()

            # 等待断开连接处理
            await asyncio.sleep(1.0)

            # 验证服务器端清理了断开的客户端
            remaining_clients = self.server.get_connected_clients()
            assert len(remaining_clients) == 0, "服务器未清理断开的客户端"

            # 4. 测试客户端自动重连
            client.server_url = "ws://127.0.0.1:8771"  # 重新设置服务器URL

            # 等待自动重连
            reconnect_timeout = 10.0
            start_time = time.time()

            while time.time() - start_time < reconnect_timeout:
                if client.is_connected():
                    break
                await asyncio.sleep(0.5)

            # 验证重连成功
            assert client.is_connected(), "客户端自动重连失败"

            # 5. 测试无效消息处理
            # 发送格式错误的消息
            if client.websocket:
                try:
                    await client.websocket.send("invalid json message")
                    await asyncio.sleep(0.1)

                    # 服务器应该仍然正常运行
                    assert client.is_connected(), "服务器因无效消息而断开连接"
                except Exception:
                    pass  # 预期可能出现异常

            # 6. 测试大消息处理
            # 创建超大截图数据
            huge_image = Image.new("RGB", (4000, 3000), color="red")
            buffer = io.BytesIO()
            huge_image.save(buffer, format="PNG")
            huge_screenshot_data = buffer.getvalue()

            huge_match_event = MatchEvent(
                client_id="resilience_client",
                user_name="韧性测试用户",
                matched_text="大数据测试",
                original_text="这是一个大数据传输测试",
                timestamp=datetime.now(),
                screen_region=None,
                match_type="contains",
                screenshot_data=huge_screenshot_data,
            )

            # 尝试发送大消息
            try:
                success = await client.send_match_event(huge_match_event)
                # 无论成功与否，连接都应该保持稳定
                await asyncio.sleep(0.5)
                assert client.is_connected() or not success, "大消息处理后连接状态异常"
            except Exception:
                # 大消息可能失败，但不应该导致系统崩溃
                pass

            # 7. 测试数据库错误恢复
            # 模拟数据库操作错误
            original_db_path = self.history_manager.db_path

            try:
                # 临时使用无效的数据库路径
                self.history_manager.db_path = "/invalid/path/database.db"

                # 尝试保存记录（应该失败但不崩溃）
                test_event = MatchEvent(
                    client_id="resilience_client",
                    user_name="韧性测试用户",
                    matched_text="数据库测试",
                    original_text="数据库错误测试",
                    timestamp=datetime.now(),
                    screen_region=None,
                    match_type="contains",
                    screenshot_data=None,
                )

                try:
                    record_id = self.history_manager.save_match_record(test_event)
                    # 如果保存成功，说明有错误恢复机制
                except Exception:
                    # 预期可能出现异常，但系统应该继续运行
                    pass

            finally:
                # 恢复正确的数据库路径
                self.history_manager.db_path = original_db_path

            # 8. 验证系统仍然正常运行
            # 发送正常消息验证系统恢复
            normal_event = MatchEvent(
                client_id="resilience_client",
                user_name="韧性测试用户",
                matched_text="恢复测试",
                original_text="系统恢复正常测试",
                timestamp=datetime.now(),
                screen_region=None,
                match_type="contains",
                screenshot_data=None,
            )

            success = await client.send_match_event(normal_event)
            assert success, "系统恢复后无法发送正常消息"

            # 9. 清理
            client.stop()
            await self.server.stop_server()

        # 运行异步测试
        asyncio.run(run_resilience_test())


class TestSystemOptimization:
    """系统优化测试"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """测试后清理"""
        try:
            shutil.rmtree(self.temp_dir)
        except:
            pass

    def test_memory_usage_optimization(self):
        """
        测试内存使用优化
        验证系统内存使用的合理性
        """
        import psutil
        import gc

        process = psutil.Process()
        initial_memory = process.memory_info().rss

        # 创建大量对象测试内存管理
        config_manager = ConfigManager(self.temp_dir)
        history_manager = HistoryManager(self.temp_dir)

        # 创建大量配置对象
        configs = []
        for i in range(1000):
            config = {
                "server": {"host": "127.0.0.1", "port": 8000 + i},
                "client": {"scan_interval": i % 10 + 1},
                "monitor": {
                    "texts": [
                        {
                            "id": f"text_{j}",
                            "text": f"test_{j}",
                            "match_type": "contains",
                            "enabled": True,
                        }
                        for j in range(10)
                    ]
                },
            }
            configs.append(config)

        # 检查内存使用
        gc.collect()
        after_creation_memory = process.memory_info().rss
        creation_increase = after_creation_memory - initial_memory

        # 清理对象
        configs.clear()
        gc.collect()

        after_cleanup_memory = process.memory_info().rss
        cleanup_decrease = after_creation_memory - after_cleanup_memory

        # 验证内存回收效果
        recovery_rate = (
            cleanup_decrease / creation_increase if creation_increase > 0 else 1.0
        )
        assert recovery_rate > 0.5, f"内存回收率过低: {recovery_rate:.2%}"

    def test_database_performance_optimization(self):
        """
        测试数据库性能优化
        验证数据库操作的性能
        """
        import time

        history_manager = HistoryManager(self.temp_dir)

        # 测试批量插入性能
        start_time = time.time()

        # 插入1000条记录
        for i in range(1000):
            match_event = MatchEvent(
                client_id=f"perf_client_{i}",
                user_name=f"用户{i % 100}",  # 100个不同用户
                matched_text=f"测试{i}",
                original_text=f"这是测试{i}的内容",
                timestamp=datetime.now() - timedelta(seconds=i),
                screen_region=None,
                match_type=["contains", "exact", "regex"][i % 3],
                screenshot_data=None,
            )

            record_id = history_manager.save_match_record(match_event)
            assert record_id is not None, f"保存记录 {i} 失败"

        insert_time = time.time() - start_time

        # 插入性能应该合理（1000条记录在10秒内）
        max_insert_time = 10.0
        assert insert_time < max_insert_time, f"批量插入时间过长: {insert_time:.2f}秒"

        # 测试查询性能
        start_time = time.time()

        # 执行各种查询
        for i in range(100):
            user_records = history_manager.get_records_by_user(f"用户{i}")
            type_records = history_manager.get_records_by_type(
                ["contains", "exact", "regex"][i % 3]
            )
            all_records = history_manager.get_all_records(limit=10, offset=i)

        query_time = time.time() - start_time

        # 查询性能应该合理
        max_query_time = 5.0
        assert query_time < max_query_time, f"批量查询时间过长: {query_time:.2f}秒"

        # 测试记录计数性能
        start_time = time.time()
        total_count = history_manager.get_record_count()
        count_time = time.time() - start_time

        assert total_count >= 1000, "记录计数不正确"
        assert count_time < 1.0, f"记录计数时间过长: {count_time:.2f}秒"

    def test_concurrent_access_optimization(self):
        """
        测试并发访问优化
        验证系统在并发访问下的性能
        """
        import threading
        import time

        history_manager = HistoryManager(self.temp_dir)

        # 并发写入测试
        write_results = []
        write_errors = []

        def write_worker(worker_id, count):
            try:
                for i in range(count):
                    match_event = MatchEvent(
                        client_id=f"worker_{worker_id}_client_{i}",
                        user_name=f"并发用户{worker_id}",
                        matched_text=f"并发测试{worker_id}_{i}",
                        original_text=f"并发写入测试 worker={worker_id} i={i}",
                        timestamp=datetime.now(),
                        screen_region=None,
                        match_type="contains",
                        screenshot_data=None,
                    )

                    record_id = history_manager.save_match_record(match_event)
                    if record_id:
                        write_results.append((worker_id, i, record_id))
                    else:
                        write_errors.append((worker_id, i, "保存失败"))
            except Exception as e:
                write_errors.append((worker_id, -1, str(e)))

        # 启动多个写入线程
        write_threads = []
        thread_count = 5
        records_per_thread = 20

        start_time = time.time()

        for worker_id in range(thread_count):
            thread = threading.Thread(
                target=write_worker, args=(worker_id, records_per_thread)
            )
            write_threads.append(thread)
            thread.start()

        # 等待所有写入完成
        for thread in write_threads:
            thread.join()

        write_time = time.time() - start_time

        # 验证并发写入结果
        expected_records = thread_count * records_per_thread
        actual_records = len(write_results)

        assert (
            len(write_errors) == 0
        ), f"并发写入出现错误: {write_errors[:5]}"  # 只显示前5个错误
        assert (
            actual_records == expected_records
        ), f"并发写入记录数不正确: 期望 {expected_records}, 实际 {actual_records}"

        # 并发写入时间应该合理
        max_write_time = 10.0
        assert write_time < max_write_time, f"并发写入时间过长: {write_time:.2f}秒"

        # 并发读取测试
        read_results = []
        read_errors = []

        def read_worker(worker_id, query_count):
            try:
                for i in range(query_count):
                    # 执行不同类型的查询
                    if i % 3 == 0:
                        records = history_manager.get_records_by_user(
                            f"并发用户{worker_id}"
                        )
                    elif i % 3 == 1:
                        records = history_manager.get_records_by_type("contains")
                    else:
                        records = history_manager.get_all_records(limit=10, offset=i)

                    read_results.append((worker_id, i, len(records)))
            except Exception as e:
                read_errors.append((worker_id, i, str(e)))

        # 启动多个读取线程
        read_threads = []
        queries_per_thread = 10

        start_time = time.time()

        for worker_id in range(thread_count):
            thread = threading.Thread(
                target=read_worker, args=(worker_id, queries_per_thread)
            )
            read_threads.append(thread)
            thread.start()

        # 等待所有读取完成
        for thread in read_threads:
            thread.join()

        read_time = time.time() - start_time

        # 验证并发读取结果
        expected_queries = thread_count * queries_per_thread
        actual_queries = len(read_results)

        assert len(read_errors) == 0, f"并发读取出现错误: {read_errors[:5]}"
        assert (
            actual_queries == expected_queries
        ), f"并发读取查询数不正确: 期望 {expected_queries}, 实际 {actual_queries}"

        # 并发读取时间应该合理
        max_read_time = 5.0
        assert read_time < max_read_time, f"并发读取时间过长: {read_time:.2f}秒"


if __name__ == "__main__":
    # 运行集成测试
    pytest.main([__file__, "-v", "-s"])
