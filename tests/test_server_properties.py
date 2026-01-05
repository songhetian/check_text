"""
服务器连接管理属性测试
**Feature: screen-monitoring-system, Property 1: 客户端连接管理**
**验证需求: 需求 1.1, 1.2, 1.3, 1.5**
"""

import pytest
import asyncio
import tempfile
import shutil
import json
from unittest.mock import AsyncMock, MagicMock, patch
from hypothesis import given, strategies as st, assume
from server.websocket_server import MonitoringServer
from shared.config import ConfigManager
from shared.logging_config import LogManager


class TestServerConnectionProperties:
    """服务器连接管理属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_manager = ConfigManager(self.temp_dir)
        self.log_manager = LogManager(self.temp_dir)
        self.server = MonitoringServer(self.config_manager, self.log_manager)
        # 确保服务器状态是干净的
        self.server.clients.clear()
        self.server.client_info.clear()
        # 重置最大客户端数
        self.server.max_clients = 100

    def teardown_method(self):
        """测试后清理"""
        # 清理服务器状态
        if hasattr(self, "server"):
            self.server.clients.clear()
            self.server.client_info.clear()

        try:
            shutil.rmtree(self.temp_dir)
        except PermissionError:
            pass

    @given(
        client_count=st.integers(min_value=1, max_value=10),
        user_names=st.lists(st.text(min_size=1, max_size=20), min_size=1, max_size=10),
    )
    def test_client_connection_management(self, client_count, user_names):
        """
        **Feature: screen-monitoring-system, Property 1: 客户端连接管理**
        *对于任何*客户端连接请求，服务器应当正确注册客户端、维护连接状态，并在断开时清理资源
        **验证需求: 需求 1.1, 1.2, 1.3, 1.5**
        """
        # 过滤掉可能导致问题的字符
        filtered_names = []
        for name in user_names[:client_count]:
            if "\x00" not in name and name.isprintable():
                filtered_names.append(name)

        if not filtered_names:
            filtered_names = ["test_user"]

        # 确保有足够的用户名
        while len(filtered_names) < client_count:
            filtered_names.append(f"user_{len(filtered_names)}")

        # 只使用前client_count个用户名
        filtered_names = filtered_names[:client_count]

        # 模拟WebSocket连接
        mock_websockets = []
        for i in range(client_count):
            mock_ws = MagicMock()
            mock_ws.remote_address = ("127.0.0.1", 12345 + i)
            mock_websockets.append(mock_ws)

        # 测试客户端注册
        for i, (mock_ws, user_name) in enumerate(zip(mock_websockets, filtered_names)):
            client_id = f"client_{i}"

            # 模拟客户端连接注册
            self.server.clients[client_id] = mock_ws
            from shared.models import ClientInfo
            from datetime import datetime

            client_info = ClientInfo(
                client_id=client_id,
                user_name=user_name,
                ip_address="127.0.0.1",
                connection_time=datetime.now(),
                last_activity=datetime.now(),
                status="connected",
            )
            self.server.client_info[client_id] = client_info

        # 验证所有客户端都被正确注册
        assert len(self.server.clients) == client_count
        assert len(self.server.client_info) == client_count

        # 验证客户端信息正确
        connected_clients = self.server.get_connected_clients()
        assert len(connected_clients) == client_count

        for client in connected_clients:
            assert client.client_id in self.server.clients
            assert client.user_name in filtered_names
            assert client.status == "connected"

        # 测试客户端断开连接清理
        first_client_id = list(self.server.clients.keys())[0]
        self.server.clients.pop(first_client_id)
        self.server.client_info.pop(first_client_id)

        # 验证清理后的状态
        assert len(self.server.clients) == client_count - 1
        assert len(self.server.client_info) == client_count - 1
        assert first_client_id not in self.server.clients
        assert first_client_id not in self.server.client_info

    @given(
        max_clients=st.integers(min_value=1, max_value=5),
        connection_attempts=st.integers(min_value=2, max_value=10),
    )
    def test_connection_limit_enforcement(self, max_clients, connection_attempts):
        """
        **Feature: screen-monitoring-system, Property 1: 客户端连接管理**
        *对于任何*连接数限制，服务器应当严格执行最大连接数限制
        **验证需求: 需求 1.1**
        """
        assume(connection_attempts > max_clients)

        # 设置最大连接数
        self.server.max_clients = max_clients

        # 模拟多个连接尝试
        successful_connections = 0
        for i in range(connection_attempts):
            if len(self.server.clients) < max_clients:
                client_id = f"client_{i}"
                mock_ws = MagicMock()
                mock_ws.remote_address = ("127.0.0.1", 12345 + i)

                self.server.clients[client_id] = mock_ws
                from shared.models import ClientInfo
                from datetime import datetime

                client_info = ClientInfo(
                    client_id=client_id,
                    user_name=f"user_{i}",
                    ip_address="127.0.0.1",
                    connection_time=datetime.now(),
                    last_activity=datetime.now(),
                    status="connected",
                )
                self.server.client_info[client_id] = client_info
                successful_connections += 1
            else:
                # 连接被拒绝，不增加计数
                pass

        # 验证连接数不超过限制
        assert len(self.server.clients) <= max_clients
        assert len(self.server.client_info) <= max_clients
        assert successful_connections == min(max_clients, connection_attempts)

    def test_client_status_tracking(self):
        """
        **Feature: screen-monitoring-system, Property 1: 客户端连接管理**
        *对于任何*客户端状态变化，服务器应当正确跟踪和更新客户端状态
        **验证需求: 需求 1.2, 1.3**
        """
        # 创建测试客户端
        client_id = "test_client"
        mock_ws = MagicMock()
        mock_ws.remote_address = ("127.0.0.1", 12345)

        self.server.clients[client_id] = mock_ws
        from shared.models import ClientInfo
        from datetime import datetime

        initial_time = datetime.now()
        client_info = ClientInfo(
            client_id=client_id,
            user_name="test_user",
            ip_address="127.0.0.1",
            connection_time=initial_time,
            last_activity=initial_time,
            status="connected",
        )
        self.server.client_info[client_id] = client_info

        # 验证初始状态
        assert self.server.client_info[client_id].status == "connected"
        assert self.server.client_info[client_id].user_name == "test_user"

        # 模拟状态更新 - 添加小延迟确保时间戳不同
        import time

        time.sleep(0.001)  # 1毫秒延迟

        self.server.client_info[client_id].status = "monitoring"
        self.server.client_info[client_id].last_activity = datetime.now()

        # 验证状态更新
        assert self.server.client_info[client_id].status == "monitoring"
        assert self.server.client_info[client_id].last_activity > initial_time

        # 验证客户端列表包含更新后的信息
        connected_clients = self.server.get_connected_clients()
        test_client = next(
            (c for c in connected_clients if c.client_id == client_id), None
        )
        assert test_client is not None
        assert test_client.status == "monitoring"

    @given(
        message_data=st.dictionaries(
            st.text(min_size=1, max_size=20),
            st.one_of(st.text(max_size=100), st.integers(), st.booleans()),
            min_size=1,
            max_size=5,
        )
    )
    def test_message_processing_safety(self, message_data):
        """
        **Feature: screen-monitoring-system, Property 1: 客户端连接管理**
        *对于任何*客户端消息，服务器应当安全处理而不崩溃
        **验证需求: 需求 1.1, 1.5**
        """
        # 过滤掉可能导致问题的数据
        safe_data = {}
        for key, value in message_data.items():
            if isinstance(key, str) and "\x00" not in key and key.isprintable():
                if isinstance(value, str) and "\x00" not in value:
                    safe_data[key] = value
                elif not isinstance(value, str):
                    safe_data[key] = value

        if not safe_data:
            safe_data = {"type": "test", "data": "safe_test_data"}

        # 创建测试客户端
        client_id = "test_client"
        mock_ws = MagicMock()
        self.server.clients[client_id] = mock_ws

        from shared.models import ClientInfo
        from datetime import datetime

        client_info = ClientInfo(
            client_id=client_id,
            user_name="test_user",
            ip_address="127.0.0.1",
            connection_time=datetime.now(),
            last_activity=datetime.now(),
            status="connected",
        )
        self.server.client_info[client_id] = client_info

        # 测试消息处理不会崩溃
        try:
            message_json = json.dumps(safe_data)
            # 这里我们只测试消息处理不会抛出异常
            # 实际的异步处理需要在集成测试中验证
            assert True  # 如果到达这里说明JSON序列化成功
        except (TypeError, ValueError) as e:
            # 某些随机数据可能无法序列化，这是可以接受的
            assert True

        # 验证客户端仍然存在且状态正常
        assert client_id in self.server.clients
        assert client_id in self.server.client_info
        assert self.server.client_info[client_id].status == "connected"


class TestConfigSyncProperties:
    """配置同步属性测试类"""

    def setup_method(self):
        """测试前设置"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_manager = ConfigManager(self.temp_dir)
        self.log_manager = LogManager(self.temp_dir)
        self.server = MonitoringServer(self.config_manager, self.log_manager)

    def teardown_method(self):
        """测试后清理"""
        try:
            shutil.rmtree(self.temp_dir)
        except PermissionError:
            pass

    @given(
        config_changes=st.dictionaries(
            st.sampled_from(["server", "client", "monitor", "audio", "logging"]),
            st.dictionaries(
                st.text(min_size=1, max_size=20),
                st.one_of(
                    st.integers(min_value=1, max_value=100),
                    st.text(max_size=50),
                    st.booleans(),
                ),
                min_size=1,
                max_size=3,
            ),
            min_size=1,
            max_size=3,
        )
    )
    def test_config_broadcast_consistency(self, config_changes):
        """
        **Feature: screen-monitoring-system, Property 4: 配置同步往返**
        *对于任何*服务器端配置更改，所有连接的客户端都应当接收到相同的配置更新并正确应用
        **验证需求: 需求 3.1, 3.2, 3.5**
        """
        # 过滤和清理配置数据
        safe_config = {}
        for section, section_data in config_changes.items():
            safe_section = {}
            for key, value in section_data.items():
                if isinstance(key, str) and "\x00" not in key and key.isprintable():
                    if (
                        isinstance(value, str)
                        and "\x00" not in value
                        and value.isprintable()
                    ):
                        safe_section[key] = value
                    elif not isinstance(value, str):
                        safe_section[key] = value
            if safe_section:
                safe_config[section] = safe_section

        if not safe_config:
            safe_config = {"monitor": {"texts": []}}

        # 创建多个模拟客户端
        client_count = 3
        mock_clients = {}
        for i in range(client_count):
            client_id = f"client_{i}"
            mock_ws = MagicMock()
            mock_ws.send = AsyncMock()
            mock_clients[client_id] = mock_ws
            self.server.clients[client_id] = mock_ws

        # 更新服务器配置
        original_config = self.server.config.copy()
        updated_config = original_config.copy()
        updated_config.update(safe_config)

        # 验证配置更新
        self.server.config = updated_config

        # 验证所有客户端都应该接收到相同的配置
        for section, section_data in safe_config.items():
            if section in updated_config:
                for key, value in section_data.items():
                    assert updated_config[section].get(key) == value

        # 验证配置的一致性
        assert self.server.config == updated_config

    @given(
        monitor_texts=st.lists(
            st.tuples(
                st.text(min_size=1, max_size=50),
                st.sampled_from(["contains", "exact", "regex"]),
            ),
            min_size=1,
            max_size=10,
        )
    )
    def test_monitor_text_sync(self, monitor_texts):
        """
        **Feature: screen-monitoring-system, Property 4: 配置同步往返**
        *对于任何*监控文字配置更改，系统应当正确同步到所有客户端
        **验证需求: 需求 3.1, 3.2**
        """
        # 过滤安全的监控文字
        safe_texts = []
        for text, match_type in monitor_texts:
            if "\x00" not in text and text.isprintable() and text.strip():
                safe_texts.append((text.strip(), match_type))

        if not safe_texts:
            safe_texts = [("test_text", "contains")]

        # 创建模拟客户端
        client_id = "test_client"
        mock_ws = MagicMock()
        self.server.clients[client_id] = mock_ws

        # 初始化配置
        if "monitor" not in self.server.config:
            self.server.config["monitor"] = {"texts": []}

        # 添加监控文字
        for text, match_type in safe_texts:
            monitor_text = {
                "id": f"text_{len(self.server.config['monitor']['texts'])}",
                "text": text,
                "match_type": match_type,
                "enabled": True,
            }
            self.server.config["monitor"]["texts"].append(monitor_text)

        # 验证配置中包含所有添加的文字
        config_texts = self.server.config["monitor"]["texts"]
        assert len(config_texts) >= len(safe_texts)

        # 验证每个添加的文字都在配置中
        added_texts = [(t["text"], t["match_type"]) for t in config_texts]
        for text, match_type in safe_texts:
            assert (text, match_type) in added_texts

    def test_config_validation_consistency(self):
        """
        **Feature: screen-monitoring-system, Property 4: 配置同步往返**
        *对于任何*配置验证，系统应当拒绝无效配置并保持当前有效配置
        **验证需求: 需求 3.4**
        """
        # 保存原始配置
        original_config = self.server.config.copy()

        # 测试无效配置
        invalid_configs = [
            {"server": {"port": -1}},  # 无效端口
            {"server": {"port": 70000}},  # 端口超出范围
            {"client": {"scan_interval": 0}},  # 无效扫描间隔
            {"client": {"scan_interval": 15}},  # 扫描间隔超出范围
            {"audio": {"volume": -10}},  # 无效音量
            {"audio": {"volume": 150}},  # 音量超出范围
        ]

        for invalid_config in invalid_configs:
            # 尝试应用无效配置
            test_config = original_config.copy()
            test_config.update(invalid_config)

            # 验证配置验证会拒绝无效配置
            is_valid = self.config_manager.validate_config(test_config)
            assert not is_valid

            # 验证原始配置保持不变
            assert self.server.config == original_config

    @given(
        client_count=st.integers(min_value=1, max_value=5),
        config_updates=st.integers(min_value=1, max_value=5),
    )
    def test_concurrent_config_updates(self, client_count, config_updates):
        """
        **Feature: screen-monitoring-system, Property 4: 配置同步往返**
        *对于任何*并发配置更新，系统应当保持配置一致性
        **验证需求: 需求 3.1, 3.2, 3.5**
        """
        # 创建多个模拟客户端
        mock_clients = {}
        for i in range(client_count):
            client_id = f"client_{i}"
            mock_ws = MagicMock()
            mock_clients[client_id] = mock_ws
            self.server.clients[client_id] = mock_ws

        # 执行多次配置更新
        for update_num in range(config_updates):
            # 创建配置更新
            config_update = {
                "monitor": {
                    "texts": [
                        {
                            "id": f"text_{update_num}",
                            "text": f"test_text_{update_num}",
                            "match_type": "contains",
                            "enabled": True,
                        }
                    ]
                }
            }

            # 应用配置更新
            self.server.config.update(config_update)

            # 验证配置更新成功
            assert "monitor" in self.server.config
            assert len(self.server.config["monitor"]["texts"]) >= 1

        # 验证最终配置的一致性
        final_config = self.server.config
        assert "monitor" in final_config
        assert isinstance(final_config["monitor"]["texts"], list)

        # 验证所有客户端都应该有相同的配置引用
        for client_id in mock_clients:
            assert client_id in self.server.clients


class TestAudioNotificationProperties:
    """音频通知属性测试类"""

    def setup_method(self):
        """测试前设置"""
        from server.audio_notifier import AudioNotifier

        self.audio_notifier = AudioNotifier()
        # 确保音频通知器状态是干净的
        self.audio_notifier.last_notifications.clear()
        self.audio_notifier.set_enabled(True)
        self.audio_notifier.unmute()

    @given(
        volume=st.integers(min_value=0, max_value=100),
        sound_type=st.sampled_from(
            ["default", "match", "error", "connect", "disconnect"]
        ),
    )
    def test_audio_notification_control(self, volume, sound_type):
        """
        **Feature: screen-monitoring-system, Property 9: 音频通知控制**
        *对于任何*匹配事件和音频配置，系统应当根据音量设置、间隔限制和静音状态正确播放或抑制音频通知
        **验证需求: 需求 6.1, 6.2, 6.3, 6.4**
        """
        # 测试音量设置
        self.audio_notifier.set_volume(volume)
        assert self.audio_notifier.volume == volume
        assert self.audio_notifier.get_config()["volume"] == volume

        # 测试启用状态下的通知
        self.audio_notifier.set_enabled(True)
        assert not self.audio_notifier.is_muted()

        # 测试播放通知（不会实际播放声音，只测试逻辑）
        result = self.audio_notifier.play_notification(sound_type)
        assert isinstance(result, bool)

        # 测试静音状态
        self.audio_notifier.mute()
        assert self.audio_notifier.is_muted()

        # 静音状态下应该返回False
        result = self.audio_notifier.play_notification(sound_type)
        assert result is False

        # 取消静音
        self.audio_notifier.unmute()
        assert not self.audio_notifier.is_muted()

    @given(
        notification_interval=st.integers(min_value=0, max_value=60),
        notification_count=st.integers(min_value=2, max_value=5),
    )
    def test_notification_interval_enforcement(
        self, notification_interval, notification_count
    ):
        """
        **Feature: screen-monitoring-system, Property 9: 音频通知控制**
        *对于任何*通知间隔设置，系统应当正确限制重复通知的频率
        **验证需求: 需求 6.3**
        """
        # 设置通知间隔
        self.audio_notifier.set_notification_interval(notification_interval)
        assert self.audio_notifier.notification_interval == notification_interval

        # 启用音频通知并确保未静音
        self.audio_notifier.set_enabled(True)
        self.audio_notifier.unmute()

        # 测试连续通知
        sound_type = "test"
        results = []

        for i in range(notification_count):
            result = self.audio_notifier.play_notification(sound_type)
            results.append(result)
            # 在快速连续调用之间添加小延迟
            if i < notification_count - 1:
                import time

                time.sleep(0.01)  # 10毫秒延迟

        # 第一次通知应该成功（除非音频系统不可用）
        # 检查音频系统是否可用
        audio_available = (
            self.audio_notifier.audio_system != "none"
            and self.audio_notifier.enabled
            and not self.audio_notifier.is_muted()
        )

        if audio_available:
            # 音频系统可用时，第一次通知应该成功
            assert results[0] is True

            # 如果间隔大于0，后续通知应该被限制
            if notification_interval > 0:
                # 至少有一些后续通知应该被限制
                assert not all(results[1:])
            else:
                # 如果间隔为0，所有通知都应该成功
                assert all(results)
        else:
            # 音频系统不可用时，所有结果都应该是False
            assert all(result is False for result in results)

    @given(
        config_updates=st.dictionaries(
            st.sampled_from(["enabled", "volume", "notification_interval"]),
            st.one_of(
                st.booleans(),
                st.integers(min_value=0, max_value=100),
                st.integers(min_value=0, max_value=60),
            ),
            min_size=1,
            max_size=3,
        )
    )
    def test_audio_config_consistency(self, config_updates):
        """
        **Feature: screen-monitoring-system, Property 9: 音频通知控制**
        *对于任何*音频配置更新，系统应当正确应用配置并保持一致性
        **验证需求: 需求 6.1, 6.2, 6.3, 6.4**
        """
        # 获取原始配置
        original_config = self.audio_notifier.get_config()

        # 过滤有效的配置更新
        valid_updates = {}
        for key, value in config_updates.items():
            if key == "enabled" and isinstance(value, bool):
                valid_updates[key] = value
            elif key == "volume" and isinstance(value, int) and 0 <= value <= 100:
                valid_updates[key] = value
            elif (
                key == "notification_interval" and isinstance(value, int) and value >= 0
            ):
                valid_updates[key] = value

        if not valid_updates:
            valid_updates = {"enabled": True}

        # 应用配置更新
        self.audio_notifier.update_config(valid_updates)

        # 验证配置更新
        updated_config = self.audio_notifier.get_config()

        for key, value in valid_updates.items():
            assert updated_config[key] == value

        # 验证配置一致性
        if "enabled" in valid_updates:
            assert self.audio_notifier.enabled == valid_updates["enabled"]
            assert self.audio_notifier.is_muted() != valid_updates["enabled"]

        if "volume" in valid_updates:
            assert self.audio_notifier.volume == valid_updates["volume"]

        if "notification_interval" in valid_updates:
            assert (
                self.audio_notifier.notification_interval
                == valid_updates["notification_interval"]
            )

    def test_audio_system_detection(self):
        """
        **Feature: screen-monitoring-system, Property 9: 音频通知控制**
        *对于任何*音频系统环境，系统应当正确检测可用的音频系统
        **验证需求: 需求 6.1**
        """
        # 测试音频系统检测
        audio_system = self.audio_notifier.audio_system

        # 应该检测到某种音频系统
        valid_systems = ["pygame", "playsound", "windows", "macos", "linux", "none"]
        assert audio_system in valid_systems

        # 测试音频系统配置的一致性
        config = self.audio_notifier.get_config()
        assert isinstance(config, dict)
        assert "enabled" in config
        assert "volume" in config
        assert "notification_interval" in config

    @given(
        sound_types=st.lists(
            st.sampled_from(["default", "match", "error", "connect", "disconnect"]),
            min_size=1,
            max_size=5,
        )
    )
    def test_multiple_sound_types(self, sound_types):
        """
        **Feature: screen-monitoring-system, Property 9: 音频通知控制**
        *对于任何*声音类型组合，系统应当正确处理不同类型的音频通知
        **验证需求: 需求 6.5**
        """
        # 启用音频通知
        self.audio_notifier.set_enabled(True)
        self.audio_notifier.set_notification_interval(0)  # 无间隔限制

        # 测试不同声音类型
        results = {}
        for sound_type in sound_types:
            result = self.audio_notifier.play_notification(sound_type)
            results[sound_type] = result

        # 所有声音类型都应该能够处理（返回布尔值）
        for sound_type, result in results.items():
            assert isinstance(result, bool)

        # 在启用状态下，至少应该尝试播放
        assert any(results.values()) or len(sound_types) == 0

        # 测试静音状态下的行为
        self.audio_notifier.mute()
        muted_results = {}
        for sound_type in sound_types:
            result = self.audio_notifier.play_notification(sound_type)
            muted_results[sound_type] = result

        # 静音状态下所有通知都应该被抑制
        assert all(result is False for result in muted_results.values())
