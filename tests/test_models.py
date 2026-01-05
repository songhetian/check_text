"""
数据模型单元测试
"""

import pytest
from datetime import datetime
from shared.models import (
    Region,
    MonitorText,
    MonitorConfig,
    MatchEvent,
    ClientInfo,
    WebSocketMessage,
    MatchRecord,
    RecordFilter,
    ModelSerializer,
)


class TestModels:
    """数据模型测试类"""

    def test_region_creation(self):
        """测试Region创建"""
        region = Region(x=100, y=200, width=300, height=400)
        assert region.x == 100
        assert region.y == 200
        assert region.width == 300
        assert region.height == 400

    def test_monitor_text_creation(self):
        """测试MonitorText创建"""
        monitor_text = MonitorText(
            id="test_id", text="测试文字", match_type="contains", enabled=True
        )
        assert monitor_text.id == "test_id"
        assert monitor_text.text == "测试文字"
        assert monitor_text.match_type == "contains"
        assert monitor_text.enabled is True

    def test_monitor_config_creation(self):
        """测试MonitorConfig创建"""
        monitor_texts = [
            MonitorText("1", "text1", "contains", True),
            MonitorText("2", "text2", "exact", False),
        ]
        region = Region(0, 0, 1920, 1080)

        config = MonitorConfig(
            monitor_texts=monitor_texts,
            scan_interval=5,
            scan_region=region,
            match_modes=["contains", "exact", "regex"],
        )

        assert len(config.monitor_texts) == 2
        assert config.scan_interval == 5
        assert config.scan_region == region
        assert "contains" in config.match_modes

    def test_match_event_creation(self):
        """测试MatchEvent创建"""
        timestamp = datetime.now()
        region = Region(100, 100, 200, 200)

        event = MatchEvent(
            client_id="client_123",
            user_name="张三",
            matched_text="登录成功",
            original_text="用户登录成功",
            timestamp=timestamp,
            screen_region=region,
            match_type="contains",
            screenshot_data=b"fake_image_data",
        )

        assert event.client_id == "client_123"
        assert event.user_name == "张三"
        assert event.matched_text == "登录成功"
        assert event.timestamp == timestamp
        assert event.screenshot_data == b"fake_image_data"

    def test_client_info_creation(self):
        """测试ClientInfo创建"""
        connection_time = datetime.now()
        last_activity = datetime.now()

        client_info = ClientInfo(
            client_id="client_456",
            user_name="李四",
            ip_address="192.168.1.100",
            connection_time=connection_time,
            last_activity=last_activity,
            status="connected",
        )

        assert client_info.client_id == "client_456"
        assert client_info.user_name == "李四"
        assert client_info.ip_address == "192.168.1.100"
        assert client_info.status == "connected"

    def test_websocket_message_creation(self):
        """测试WebSocketMessage创建"""
        timestamp = datetime.now()

        message = WebSocketMessage(
            type="match_event",
            data={"test": "data"},
            timestamp=timestamp,
            client_id="client_789",
        )

        assert message.type == "match_event"
        assert message.data == {"test": "data"}
        assert message.timestamp == timestamp
        assert message.client_id == "client_789"

    def test_match_record_creation(self):
        """测试MatchRecord创建"""
        timestamp = datetime.now()

        record = MatchRecord(
            record_id="record_001",
            user_name="王五",
            matched_text="错误提示",
            original_text="系统错误提示",
            match_type="regex",
            timestamp=timestamp,
            screenshot_path="/path/to/screenshot.png",
            screenshot_thumbnail=b"thumbnail_data",
            client_id="client_001",
            ip_address="192.168.1.101",
        )

        assert record.record_id == "record_001"
        assert record.user_name == "王五"
        assert record.match_type == "regex"
        assert record.screenshot_path == "/path/to/screenshot.png"

    def test_record_filter_creation(self):
        """测试RecordFilter创建"""
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 12, 31)

        filter_obj = RecordFilter(
            user_name="测试用户",
            match_type="contains",
            start_date=start_date,
            end_date=end_date,
            limit=100,
            offset=20,
        )

        assert filter_obj.user_name == "测试用户"
        assert filter_obj.match_type == "contains"
        assert filter_obj.limit == 100
        assert filter_obj.offset == 20


class TestModelSerializer:
    """模型序列化测试类"""

    def test_to_dict_conversion(self):
        """测试转换为字典"""
        timestamp = datetime(2024, 1, 1, 12, 0, 0)
        region = Region(x=10, y=20, width=100, height=200)

        # 测试包含datetime的对象
        event = MatchEvent(
            client_id="test_client",
            user_name="测试用户",
            matched_text="测试文字",
            original_text="原始文字",
            timestamp=timestamp,
            screen_region=region,
            match_type="contains",
        )

        result = ModelSerializer.to_dict(event)

        assert isinstance(result, dict)
        assert result["client_id"] == "test_client"
        assert result["user_name"] == "测试用户"
        assert result["timestamp"] == "2024-01-01T12:00:00"
        assert isinstance(result["screen_region"], dict)

    def test_to_json_conversion(self):
        """测试转换为JSON"""
        region = Region(x=0, y=0, width=50, height=50)

        json_str = ModelSerializer.to_json(region)

        assert isinstance(json_str, str)
        assert '"x": 0' in json_str
        assert '"width": 50' in json_str

    def test_from_dict_conversion(self):
        """测试从字典创建对象"""
        data = {"x": 100, "y": 200, "width": 300, "height": 400}

        region = ModelSerializer.from_dict(data, Region)

        assert isinstance(region, Region)
        assert region.x == 100
        assert region.y == 200
        assert region.width == 300
        assert region.height == 400

    def test_datetime_serialization_roundtrip(self):
        """测试datetime序列化往返"""
        original_time = datetime(2024, 1, 1, 15, 30, 45)

        client_info = ClientInfo(
            client_id="test",
            user_name="用户",
            ip_address="127.0.0.1",
            connection_time=original_time,
            last_activity=original_time,
            status="connected",
        )

        # 序列化
        data_dict = ModelSerializer.to_dict(client_info)

        # 反序列化
        restored_client = ModelSerializer.from_dict(data_dict, ClientInfo)

        assert restored_client.connection_time == original_time
        assert restored_client.last_activity == original_time
