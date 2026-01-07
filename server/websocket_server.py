"""
WebSocket服务器模块
"""

import asyncio
import websockets
import json
import logging
import os
import base64
import http
from datetime import datetime
from typing import Dict, Set, Optional
from websockets.server import WebSocketServerProtocol
import sys

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from shared.models import (
    WebSocketMessage,
    ClientInfo,
    MatchEvent,
    ModelSerializer,
)
from shared.config import ConfigManager
from shared.logging_config import LogManager
from shared.utils import generate_id, get_local_ip
from shared.auth_utils import validate_login_type


class MonitoringServer:
    """监控服务器"""

    def __init__(self, config_manager: ConfigManager, log_manager: LogManager):
        self.config_manager = config_manager
        self.log_manager = log_manager
        self.logger = logging.getLogger(__name__)

        # 连接的客户端
        self.clients: Dict[str, WebSocketServerProtocol] = {}
        self.client_info: Dict[str, ClientInfo] = {}

        # 服务器配置
        self.config = config_manager.load_config()
        self.host = self.config["server"]["host"]
        self.port = self.config["server"]["port"]
        self.max_clients = self.config["server"]["max_clients"]
        self.admin_name = "未知管理员"

        # 服务器状态
        self.server = None
        self.running = False

        # GUI回调
        self.gui_callback = None
        self.audio_notifier = None

    async def start_server(
        self, host: Optional[str] = None, port: Optional[int] = None
    ):
        """启动服务器"""
        if self.running:
            self.logger.warning("服务器已在运行")
            return

        server_host = host or self.host
        server_port = port or self.port

        try:
            self.server = await websockets.serve(
                self.handle_client,
                server_host,
                server_port,
                process_request=self.process_request,
            )
            self.running = True

            local_ip = get_local_ip()
            self.logger.info(f"监控服务器启动成功 - 地址: {server_host}:{server_port}")
            self.logger.info(f"本机IP地址: {local_ip}")
            self.logger.info(f"最大客户端连接数: {self.max_clients}")

        except Exception as e:
            self.logger.error(f"启动服务器失败: {e}")
            raise

    async def stop_server(self):
        """停止服务器"""
        if not self.running:
            return

        self.running = False

        # 断开所有客户端连接
        if self.clients:
            await asyncio.gather(
                *[client.close() for client in self.clients.values()],
                return_exceptions=True,
            )

        # 关闭服务器
        if self.server:
            self.server.close()
            await self.server.wait_closed()

        self.clients.clear()
        self.client_info.clear()
        self.logger.info("监控服务器已停止")

    async def process_request(self, path, request_headers):
        """处理HTTP请求（用于服务器发现）"""
        if (
            "Upgrade" not in request_headers
            or request_headers["Upgrade"].lower() != "websocket"
        ):
            info = {
                "admin_name": self.admin_name,
                "port": self.port,
                "status": "running",
                "type": "monitoring_server",
            }
            return (
                http.HTTPStatus.OK,
                [("Content-Type", "application/json")],
                json.dumps(info, ensure_ascii=False).encode("utf-8"),
            )
        return None

    async def handle_client(self, websocket: WebSocketServerProtocol, path: str):
        """处理客户端连接"""
        client_id = generate_id()
        client_ip = (
            websocket.remote_address[0] if websocket.remote_address else "unknown"
        )

        self.logger.info(f"新客户端连接: {client_id} ({client_ip})")

        # 检查连接数限制
        if len(self.clients) >= self.max_clients:
            self.logger.warning(f"达到最大连接数限制，拒绝客户端: {client_id}")
            await websocket.close(code=1013, reason="服务器已满")
            return

        try:
            # 注册客户端
            self.clients[client_id] = websocket
            self.client_info[client_id] = ClientInfo(
                client_id=client_id,
                user_name="待登录",
                ip_address=client_ip,
                connection_time=datetime.now(),
                last_activity=datetime.now(),
                status="connecting",
            )

            # 处理客户端消息
            async for message in websocket:
                await self.process_client_message(client_id, message)

        except websockets.exceptions.ConnectionClosed:
            self.logger.info(f"客户端断开连接: {client_id}")
        except Exception as e:
            self.logger.error(f"处理客户端连接时发生错误: {client_id}, 错误: {e}")
        finally:
            # 更新状态为断开
            if client_id in self.client_info:
                info = self.client_info[client_id]
                if hasattr(self, "history_manager") and self.history_manager:
                    try:
                        self.history_manager.update_client_status(
                            client_id,
                            getattr(info, "user_id", None),
                            info.user_name,
                            info.ip_address,
                            "disconnected",
                        )
                    except:
                        pass

            # 清理客户端信息
            self.clients.pop(client_id, None)
            self.client_info.pop(client_id, None)
            self.logger.info(f"客户端已清理: {client_id}")

    async def process_client_message(self, client_id: str, message: str):
        """处理客户端消息"""
        try:
            data = json.loads(message)
            msg_type = data.get("type")

            # 更新客户端活动时间
            if client_id in self.client_info:
                self.client_info[client_id].last_activity = datetime.now()

            if msg_type == "login":
                await self.handle_login(client_id, data)
            elif msg_type == "match_event":
                await self.handle_match_event(client_id, data)
            elif msg_type == "status_update":
                await self.handle_status_update(client_id, data)
            elif msg_type == "get_sound_file":
                await self.handle_get_sound_file(client_id, data)
            elif msg_type == "ping":
                await self.send_message_to_client(
                    client_id, {"type": "pong", "timestamp": datetime.now().isoformat()}
                )
            else:
                self.logger.warning(f"未知消息类型: {msg_type} from {client_id}")

        except json.JSONDecodeError as e:
            self.logger.error(f"解析客户端消息失败: {client_id}, 错误: {e}")
        except Exception as e:
            self.logger.error(f"处理客户端消息时发生错误: {client_id}, 错误: {e}")

    async def handle_get_sound_file(self, client_id: str, data: dict):
        """处理获取提示音文件请求"""
        filename = data.get("filename")
        if not filename:
            return

        try:
            # 安全性检查：防止目录遍历
            if ".." in filename or "/" in filename or "\\" in filename:
                self.logger.warning(
                    f"检测到非法文件名请求: {filename} from {client_id}"
                )
                return

            # 统一使用服务器资源目录
            asset_path = os.path.join("server", "assets", "sounds", filename)

            if os.path.exists(asset_path):
                with open(asset_path, "rb") as f:
                    file_data = base64.b64encode(f.read()).decode("utf-8")

                await self.send_message_to_client(
                    client_id,
                    {
                        "type": "sound_file_response",
                        "filename": filename,
                        "data": file_data,
                    },
                )
                self.logger.debug(f"已发送提示音文件: {filename} to {client_id}")
            else:
                self.logger.warning(f"提示音文件不存在: {filename}")
                await self.send_message_to_client(
                    client_id,
                    {"type": "error", "message": f"Sound file {filename} not found"},
                )
        except Exception as e:
            self.logger.error(f"发送提示音文件失败: {e}")

    async def handle_login(self, client_id: str, data: dict):
        """处理用户登录验证"""
        user_name = data.get("user_name")
        password = data.get("password")

        if not user_name or not password:
            await self.send_message_to_client(
                client_id,
                {
                    "type": "login_response",
                    "success": False,
                    "message": "缺少用户名或密码",
                },
            )
            return

        # 验证用户
        user_info = None
        if hasattr(self, "history_manager") and self.history_manager:
            try:
                user_info = self.history_manager.verify_user(user_name, password)
                if user_info and "error" in user_info:
                    # 如果返回错误信息，说明验证失败
                    error_msg = user_info["error"]
                    if error_msg == "account_deactivated":
                        await self.send_message_to_client(
                            client_id,
                            {
                                "type": "login_response",
                                "success": False,
                                "message": "账号已被停用",
                            },
                        )
                        self.logger.warning(
                            f"客户端 {client_id} 登录失败: {user_name} - 账号已被停用"
                        )
                        return
            except Exception as e:
                self.logger.error(f"调用数据库验证失败: {e}")

        # 检查是否返回了错误信息
        if user_info and isinstance(user_info, dict) and "error" in user_info:
            user_info = None  # 将user_info设为None，表示验证失败

        if user_info:
            # 验证登录类型 (客户端只能由普通用户登录)
            role = user_info.get("role", "user")
            is_valid, error_msg = validate_login_type(role, "client")

            if not is_valid:
                self.logger.warning(
                    f"客户端 {client_id} 登录被拒绝: {user_name} ({role}) - {error_msg}"
                )
                await self.send_message_to_client(
                    client_id,
                    {"type": "login_response", "success": False, "message": error_msg},
                )
                return

            # 登录成功
            self.client_info[client_id].user_id = user_info["user_id"]
            self.client_info[client_id].user_name = user_info["user_name"]
            self.client_info[client_id].status = "connected"

            # 更新数据库状态
            try:
                self.history_manager.update_client_status(
                    client_id,
                    user_info["user_id"],
                    user_info["user_name"],
                    self.client_info[client_id].ip_address,
                    "connected",
                    client_info=data.get("client_info"),
                )
            except:
                pass

            await self.send_message_to_client(
                client_id,
                {"type": "login_response", "success": True, "user_info": user_info},
            )

            # 发送初始配置
            await self.send_config_to_client(client_id)
            self.logger.info(f"客户端 {client_id} 登录成功: {user_name}")
        else:
            # 登录失败
            await self.send_message_to_client(
                client_id,
                {
                    "type": "login_response",
                    "success": False,
                    "message": "用户名或密码错误",
                },
            )
            self.logger.warning(f"客户端 {client_id} 登录失败: {user_name}")

    async def handle_status_update(self, client_id: str, data: dict):
        """处理状态更新"""
        if client_id in self.client_info:
            status = data.get("status", "connected")
            self.client_info[client_id].status = status

            # 同步更新数据库
            if hasattr(self, "history_manager") and self.history_manager:
                try:
                    info = self.client_info[client_id]
                    self.history_manager.update_client_status(
                        client_id,
                        getattr(info, "user_id", None),
                        info.user_name,
                        info.ip_address,
                        status,
                    )
                except:
                    pass

            self.logger.debug(f"客户端 {client_id} 状态更新: {status}")

    async def handle_match_event(self, client_id: str, data: dict):
        """处理匹配事件"""
        try:
            # 获取客户端信息
            client_info = self.client_info.get(client_id)
            if not client_info:
                self.logger.warning(f"未找到客户端信息: {client_id}")
                return

            # 解码截图数据
            screenshot_data = None
            if data.get("screenshot_data"):
                try:
                    import base64

                    screenshot_data = base64.b64decode(data["screenshot_data"])
                except Exception as e:
                    self.logger.warning(f"解码截图数据失败: {e}")

            # 创建匹配事件
            match_event = MatchEvent(
                client_id=client_id,
                user_name=client_info.user_name,
                matched_text=data.get("matched_text", ""),
                original_text=data.get("original_text", ""),
                timestamp=datetime.now(),
                screen_region=None,  # 可以从data中解析
                match_type=data.get("match_type", "contains"),
                screenshot_data=screenshot_data,
            )

            # 记录匹配事件到日志
            self.log_manager.log_match_event(
                client_id,
                client_info.user_name,
                match_event.matched_text,
                match_event.timestamp,
            )

            # 保存到历史记录数据库
            try:
                # 使用服务器应用的历史管理器实例
                if hasattr(self, "history_manager") and self.history_manager:
                    record_id = self.history_manager.save_match_record(match_event)
                    self.logger.info(f"匹配事件已保存到历史记录: {record_id}")
                else:
                    # 临时创建历史管理器（不推荐，应该通过依赖注入）
                    from shared.history_manager import HistoryManager

                    history_manager = HistoryManager()
                    record_id = history_manager.save_match_record(match_event)
                    self.logger.info(f"匹配事件已保存到历史记录: {record_id}")
            except Exception as e:
                self.logger.error(f"保存历史记录失败: {e}")

            self.logger.info(
                f"匹配事件 - 用户: {client_info.user_name}, 文字: {match_event.matched_text}"
            )

            # 通知GUI显示匹配事件（如果有GUI回调）
            if hasattr(self, "gui_callback") and self.gui_callback:
                try:
                    self.gui_callback(
                        "match_event",
                        client_info.user_name,
                        match_event.matched_text,
                        screenshot_data,
                    )
                except Exception as e:
                    self.logger.error(f"GUI回调失败: {e}")

            # 播放音频通知（根据匹配文字查找对应的提示音）
            if hasattr(self, "audio_notifier") and self.audio_notifier:
                try:
                    sound_to_play = "match"  # 默认提示音

                    # 尝试寻找对应的监控规则以获取自定义提示音
                    monitor_texts = self.config.get("monitor", {}).get("texts", [])
                    for mt in monitor_texts:
                        if mt.get("text") == match_event.matched_text and mt.get(
                            "alert_sound"
                        ):
                            sound_to_play = mt["alert_sound"]
                            break

                    self.audio_notifier.play_notification(sound_to_play)
                except Exception as e:
                    self.logger.error(f"播放音频通知失败: {e}")

        except Exception as e:
            self.logger.error(f"处理匹配事件失败: {e}")

    async def handle_status_update(self, client_id: str, data: dict):
        """处理状态更新"""
        if client_id in self.client_info:
            status = data.get("status", "connected")
            self.client_info[client_id].status = status

            # 同步更新数据库
            if hasattr(self, "history_manager") and self.history_manager:
                try:
                    info = self.client_info[client_id]
                    self.history_manager.update_client_status(
                        client_id,
                        getattr(info, "user_id", None),
                        info.user_name,
                        info.ip_address,
                        status,
                    )
                except:
                    pass

            self.logger.debug(f"客户端 {client_id} 状态更新: {status}")

    async def disconnect_user(self, user_name: str):
        """强制断开特定用户的所有连接"""
        to_disconnect = []
        for client_id, info in self.client_info.items():
            if info.user_name == user_name:
                to_disconnect.append(client_id)

        for client_id in to_disconnect:
            self.logger.info(f"强制断开已停用用户的连接: {user_name} ({client_id})")
            if client_id in self.clients:
                await self.clients[client_id].close(code=1008, reason="账号已被停用")

        return len(to_disconnect)

    async def send_control_command(
        self, client_id: str, command: str, params: dict = None
    ):
        """下发控制指令到客户端"""
        message = {
            "type": "control_command",
            "command": command,
            "params": params or {},
            "timestamp": datetime.now().isoformat(),
        }
        return await self.send_message_to_client(client_id, message)

    async def send_message_to_client(self, client_id: str, message: dict):
        """向指定客户端发送消息"""
        if client_id not in self.clients:
            self.logger.warning(f"客户端不存在: {client_id}")
            return False

        try:
            websocket = self.clients[client_id]
            await websocket.send(json.dumps(message, ensure_ascii=False))
            return True
        except Exception as e:
            self.logger.error(f"发送消息到客户端失败: {client_id}, 错误: {e}")
            return False

    async def broadcast_message(
        self, message: dict, exclude_client: Optional[str] = None
    ):
        """广播消息到所有客户端"""
        if not self.clients:
            return

        message_json = json.dumps(message, ensure_ascii=False)
        tasks = []

        for client_id, websocket in self.clients.items():
            if exclude_client and client_id == exclude_client:
                continue

            tasks.append(self._safe_send(websocket, message_json, client_id))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _safe_send(
        self, websocket: WebSocketServerProtocol, message: str, client_id: str
    ):
        """安全发送消息"""
        try:
            await websocket.send(message)
        except Exception as e:
            self.logger.error(f"发送消息失败: {client_id}, 错误: {e}")

    async def send_config_to_client(self, client_id: str):
        """向客户端发送配置"""
        config_message = {
            "type": "config_update",
            "data": self.config,
            "timestamp": datetime.now().isoformat(),
        }
        await self.send_message_to_client(client_id, config_message)

    async def broadcast_config(self, config: dict):
        """广播配置更新到所有客户端"""
        self.config = config
        config_message = {
            "type": "config_update",
            "data": config,
            "timestamp": datetime.now().isoformat(),
        }
        await self.broadcast_message(config_message)
        self.logger.info("配置已广播到所有客户端")

    def get_connected_clients(self) -> list:
        """获取连接的客户端列表"""
        return list(self.client_info.values())

    def get_client_count(self) -> int:
        """获取连接的客户端数量"""
        return len(self.clients)

    def is_running(self) -> bool:
        """检查服务器是否运行中"""
        return self.running

    def set_gui_callback(self, callback):
        """设置GUI回调函数"""
        self.gui_callback = callback

    def set_audio_notifier(self, audio_notifier):
        """设置音频通知器"""
        self.audio_notifier = audio_notifier

    def set_history_manager(self, history_manager):
        """设置历史管理器"""
        self.history_manager = history_manager
