"""
共享数据模型定义
"""

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, List
import json


@dataclass
class Region:
    """屏幕区域定义"""

    x: int
    y: int
    width: int
    height: int


@dataclass
class MonitorText:
    """监控文字配置"""

    id: str
    text: str
    match_type: str  # 'contains', 'exact', 'regex'
    enabled: bool
    alert_sound: Optional[str] = None


@dataclass
class MonitorConfig:
    """监控配置"""

    monitor_texts: List[MonitorText]
    scan_interval: int  # 1-10秒
    scan_region: Optional[Region]
    match_modes: List[str]  # ['contains', 'exact', 'regex']


@dataclass
class MatchEvent:
    """匹配事件"""

    client_id: str
    user_name: str
    matched_text: str
    original_text: str
    timestamp: datetime
    screen_region: Optional[Region]
    match_type: str
    screenshot_data: Optional[bytes] = None


@dataclass
class ClientInfo:
    """客户端信息"""

    client_id: str
    user_name: str
    user_id: Optional[str] = None
    ip_address: str = ""
    connection_time: Optional[datetime] = None
    last_activity: Optional[datetime] = None
    status: str = "connecting"  # 'connecting', 'connected', 'monitoring', 'idle'


@dataclass
class WebSocketMessage:
    """WebSocket消息格式"""

    type: str  # 'config_update', 'match_event', 'status_update'
    data: dict
    timestamp: datetime
    client_id: Optional[str] = None


@dataclass
class MatchRecord:
    """历史记录"""

    record_id: str
    user_name: str
    matched_text: str
    original_text: str
    match_type: str
    timestamp: datetime
    screenshot_path: Optional[str]
    screenshot_thumbnail: Optional[bytes]
    client_id: str
    ip_address: str


@dataclass
class RecordFilter:
    """记录筛选条件"""

    user_name: Optional[str] = None
    match_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    limit: int = 50
    offset: int = 0


class ModelSerializer:
    """数据模型序列化工具"""

    @staticmethod
    def to_dict(obj) -> dict:
        """将数据类转换为字典"""
        if hasattr(obj, "__dataclass_fields__"):
            result = asdict(obj)
            # 处理datetime对象
            for key, value in result.items():
                if isinstance(value, datetime):
                    result[key] = value.isoformat()
            return result
        return obj

    @staticmethod
    def to_json(obj) -> str:
        """将数据类转换为JSON字符串"""
        return json.dumps(ModelSerializer.to_dict(obj), ensure_ascii=False)

    @staticmethod
    def from_dict(data: dict, model_class):
        """从字典创建数据类实例"""
        # 处理datetime字段
        if "timestamp" in data and isinstance(data["timestamp"], str):
            data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        if "connection_time" in data and isinstance(data["connection_time"], str):
            data["connection_time"] = datetime.fromisoformat(data["connection_time"])
        if "last_activity" in data and isinstance(data["last_activity"], str):
            data["last_activity"] = datetime.fromisoformat(data["last_activity"])
        if "start_date" in data and isinstance(data["start_date"], str):
            data["start_date"] = datetime.fromisoformat(data["start_date"])
        if "end_date" in data and isinstance(data["end_date"], str):
            data["end_date"] = datetime.fromisoformat(data["end_date"])

        return model_class(**data)
