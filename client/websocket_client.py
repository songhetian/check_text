"""
WebSocket客户端模块
"""

import asyncio
import websockets
import json
import logging
import threading
import time
from datetime import datetime
from typing import Optional, Callable, Dict, Any
from websockets.client import WebSocketClientProtocol

from shared.models import WebSocketMessage, MatchEvent, ModelSerializer
from shared.config import ConfigManager


class WebSocketClient:
    """WebSocket客户端"""

    def __init__(self, client_id: str, user_name: str):
        """
        初始化WebSocket客户端

        Args:
            client_id: 客户端ID
            user_name: 用户姓名
        """
        self.client_id = client_id
        self.user_name = user_name
        self.logger = logging.getLogger(__name__)

        # 连接状态
        self.websocket: Optional[WebSocketClientProtocol] = None
        self.server_url: Optional[str] = None
        self.connected = False
        self.reconnecting = False

        # 重连配置
        self.max_reconnect_attempts = 10
        self.reconnect_delay = 5  # 初始重连延迟（秒）
        self.max_reconnect_delay = 300  # 最大重连延迟（秒）
        self.reconnect_backoff = 1.5  # 退避倍数

        # 异步事件循环
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.loop_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # 回调函数
        self.on_connected: Optional[Callable[[], None]] = None
        self.on_disconnected: Optional[Callable[[], None]] = None
        self.on_config_received: Optional[Callable[[Dict[str, Any]], None]] = None
        self.on_message_received: Optional[Callable[[Dict[str, Any]], None]] = None
        self.on_control_received: Optional[Callable[[str, Dict[str, Any]], None]] = None
        self.on_login_result: Optional[Callable[[bool, str], None]] = None
        self.on_sound_received: Optional[Callable[[str, bytes], None]] = None

        # 消息队列（用于离线时缓存消息）
        self.message_queue = []
        self.max_queue_size = 100

    def start(self) -> bool:
        """启动WebSocket客户端"""
        # 如果还在运行且未发出停止信号，则认为正在运行
        if self.loop_thread and self.loop_thread.is_alive():
            if not self._stop_event.is_set():
                self.logger.warning("WebSocket客户端已在运行")
                return False
            else:
                # 正在停止中，等待一会
                self.logger.info("等待旧连接线程结束...")
                self.loop_thread.join(timeout=2.0)
                if self.loop_thread.is_alive():
                    self.logger.warning("旧连接线程未能及时退出，强行启动新线程")

        self._stop_event.clear()

        # 启动异步事件循环线程
        self.loop_thread = threading.Thread(
            target=self._run_event_loop, name="WebSocketClientThread", daemon=True
        )
        self.loop_thread.start()

        self.logger.info("WebSocket客户端已启动")
        return True

    def stop(self) -> None:
        """停止WebSocket客户端"""
        self._stop_event.set()

        # 关闭WebSocket连接
        if self.loop and not self.loop.is_closed():
            asyncio.run_coroutine_threadsafe(self._disconnect(), self.loop)

        # 等待事件循环线程结束 (由于是 daemon 线程，不需要阻塞 GUI 等待)
        if self.loop_thread and self.loop_thread.is_alive():
            # 移除阻塞调用，防止GUI卡死
            pass

        self.logger.info("WebSocket客户端已停止")

    def _run_event_loop(self) -> None:
        """运行异步事件循环"""
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_until_complete(self._client_loop())
        except Exception as e:
            self.logger.error(f"事件循环异常: {e}")
        finally:
            if self.loop and not self.loop.is_closed():
                self.loop.close()

    async def _client_loop(self) -> None:
        """客户端主循环"""
        while not self._stop_event.is_set():
            try:
                if self.server_url and not self.connected:
                    await self._connect_with_retry()

                # 短暂等待
                await asyncio.sleep(1)

            except Exception as e:
                self.logger.error(f"客户端循环异常: {e}")
                await asyncio.sleep(5)

    async def connect_to_server(self, server_url: str) -> bool:
        """
        连接到服务器

        Args:
            server_url: 服务器WebSocket URL

        Returns:
            是否连接成功
        """
        self.server_url = server_url

        if not self.loop:
            self.logger.error("事件循环未启动")
            return False

        # 直接等待内部连接方法
        try:
            return await self._connect()
        except Exception as e:
            self.logger.error(f"连接服务器失败: {e}")
            return False

    async def _connect(self) -> bool:
        """内部连接方法"""
        if self.connected:
            return True

        try:
            self.logger.info(f"正在连接服务器: {self.server_url}")

            # 建立WebSocket连接
            self.websocket = await websockets.connect(
                self.server_url, ping_interval=30, ping_timeout=10, close_timeout=10
            )

            self.connected = True
            self.reconnecting = False

            self.logger.info(f"成功连接到服务器: {self.server_url}")

            # 连接成功不需要在这里发送身份，等登录指令
            # await self._send_user_identity()

            # 发送队列中的消息
            await self._send_queued_messages()

            # 调用连接回调
            if self.on_connected:
                try:
                    self.on_connected()
                except Exception as e:
                    self.logger.error(f"连接回调失败: {e}")

            # 开始消息处理循环
            await self._message_loop()

        except Exception as e:
            self.logger.error(f"连接失败: {e}")
            self.connected = False
            self.websocket = None
            return False

        return True

    async def _connect_with_retry(self) -> None:
        """带重试的连接，增强错误处理"""
        if self.reconnecting:
            return

        self.reconnecting = True
        attempt = 0
        delay = self.reconnect_delay
        consecutive_failures = 0

        while (
            not self._stop_event.is_set()
            and not self.connected
            and attempt < self.max_reconnect_attempts
        ):

            attempt += 1
            self.logger.info(f"重连尝试 {attempt}/{self.max_reconnect_attempts}")

            try:
                if await self._connect():
                    consecutive_failures = 0  # 重置连续失败计数
                    return  # 连接成功

            except ConnectionRefusedError as e:
                consecutive_failures += 1
                self.logger.warning(
                    f"连接被拒绝 (连续失败 {consecutive_failures} 次): {e}"
                )
                # 如果连续失败太多次，增加延迟
                if consecutive_failures >= 3:
                    delay = min(delay * 2, self.max_reconnect_delay)

            except TimeoutError as e:
                consecutive_failures += 1
                self.logger.warning(
                    f"连接超时 (连续失败 {consecutive_failures} 次): {e}"
                )

            except OSError as e:
                consecutive_failures += 1
                self.logger.error(f"网络错误 (连续失败 {consecutive_failures} 次): {e}")
                # 网络错误可能需要更长的等待时间
                if "Network is unreachable" in str(e) or "No route to host" in str(e):
                    delay = min(delay * 3, self.max_reconnect_delay)

            except Exception as e:
                consecutive_failures += 1
                self.logger.error(f"重连失败 (连续失败 {consecutive_failures} 次): {e}")

            # 动态调整重连策略
            if consecutive_failures >= 5:
                # 连续失败太多次，可能是服务器问题，延长等待时间
                delay = min(delay * 2, self.max_reconnect_delay)
                self.logger.warning(f"连续失败次数过多，调整重连延迟为 {delay} 秒")

            # 等待重连延迟
            self.logger.info(f"等待 {delay} 秒后重试")
            await asyncio.sleep(delay)

            # 指数退避，但有上限
            delay = min(delay * self.reconnect_backoff, self.max_reconnect_delay)

        self.reconnecting = False

        if attempt >= self.max_reconnect_attempts:
            self.logger.error("达到最大重连次数，停止重连")
            # 通知上层应用连接彻底失败
            if self.on_disconnected:
                try:
                    self.on_disconnected()
                except Exception as e:
                    self.logger.error(f"断开连接回调失败: {e}")

    async def _disconnect(self) -> None:
        """断开连接"""
        if self.websocket:
            try:
                await self.websocket.close()
            except Exception as e:
                self.logger.error(f"关闭WebSocket连接失败: {e}")

        self.connected = False
        self.websocket = None

        # 调用断开连接回调
        if self.on_disconnected:
            try:
                self.on_disconnected()
            except Exception as e:
                self.logger.error(f"断开连接回调失败: {e}")

    async def _message_loop(self) -> None:
        """消息处理循环"""
        try:
            async for message in self.websocket:
                await self._handle_message(message)
        except websockets.exceptions.ConnectionClosed:
            self.logger.info("WebSocket连接已关闭")
        except Exception as e:
            self.logger.error(f"消息循环异常: {e}")
        finally:
            await self._disconnect()

    async def _handle_message(self, message: str) -> None:
        """处理接收到的消息"""
        try:
            data = json.loads(message)
            msg_type = data.get("type")

            self.logger.debug(f"收到消息类型: {msg_type}")

            if msg_type == "config_update":
                await self._handle_config_update(data)
            elif msg_type == "login_response":
                await self._handle_login_response(data)
            elif msg_type == "control_command":
                await self._handle_control_command(data)
            elif msg_type == "sound_file_response":
                await self._handle_sound_file_response(data)
            elif msg_type == "pong":
                self.logger.debug("收到pong消息")
            else:
                # 调用通用消息回调
                if self.on_message_received:
                    try:
                        self.on_message_received(data)
                    except Exception as e:
                        self.logger.error(f"消息回调失败: {e}")

        except json.JSONDecodeError as e:
            self.logger.error(f"解析消息失败: {e}")
        except Exception as e:
            self.logger.error(f"处理消息失败: {e}")

    async def _handle_config_update(self, data: dict) -> None:
        """处理配置更新消息"""
        try:
            config = data.get("data", {})
            self.logger.info("收到配置更新")

            # 调用配置更新回调
            if self.on_config_received:
                try:
                    self.on_config_received(config)
                except Exception as e:
                    self.logger.error(f"配置更新回调失败: {e}")

        except Exception as e:
            self.logger.error(f"处理配置更新失败: {e}")

    async def _handle_login_response(self, data: dict) -> None:
        """处理登录响应"""
        success = data.get("success", False)
        message = data.get("message", "")
        if self.on_login_result:
            self.on_login_result(success, message)

    async def _handle_control_command(self, data: dict) -> None:
        """处理控制指令"""
        command = data.get("command")
        params = data.get("params", {})
        self.logger.info(f"收到控制指令: {command}")
        if self.on_control_received:
            try:
                self.on_control_received(command, params)
            except Exception as e:
                self.logger.error(f"控制指令回调失败: {e}")

    async def _handle_sound_file_response(self, data: dict) -> None:
        """处理提示音文件响应"""
        try:
            filename = data.get("filename")
            encoded_data = data.get("data")

            if not filename or not encoded_data:
                self.logger.warning("收到无效的提示音响应")
                return

            import base64
            binary_data = base64.b64decode(encoded_data)
            self.logger.info(f"成功接收提示音文件: {filename} ({len(binary_data)} 字节)")

            if self.on_sound_received:
                try:
                    self.on_sound_received(filename, binary_data)
                except Exception as e:
                    self.logger.error(f"提示音接收回调失败: {e}")

        except Exception as e:
            self.logger.error(f"处理提示音响应失败: {e}")

    async def request_sound_file(self, filename: str) -> bool:
        """向服务器请求提示音文件"""
        if not self.connected:
            return False

        message = {
            "type": "get_sound_file",
            "filename": filename,
            "timestamp": datetime.now().isoformat()
        }
        self.logger.info(f"正在请求提示音文件: {filename}")
        return await self._send_message(message)

    async def login(self, user_name: str, password: str, client_info: dict = None) -> bool:
        """发送登录请求"""
        login_message = {
            "type": "login",
            "user_name": user_name,
            "password": password,
            "client_id": self.client_id,
            "client_info": client_info or {},
            "timestamp": datetime.now().isoformat(),
        }
        return await self._send_message(login_message)

    async def _send_user_identity(self) -> None:
        """发送用户身份信息 (保留用于兼容，但通常改用 login)"""
        identity_message = {
            "type": "user_identity",
            "user_name": self.user_name,
            "client_id": self.client_id,
            "timestamp": datetime.now().isoformat(),
        }
        await self._send_message(identity_message)

    async def send_match_event(self, match_event: MatchEvent) -> bool:
        """
        发送匹配事件

        Args:
            match_event: 匹配事件

        Returns:
            是否发送成功
        """
        try:
            # 编码截图数据
            screenshot_data = None
            if match_event.screenshot_data:
                import base64

                screenshot_data = base64.b64encode(match_event.screenshot_data).decode(
                    "utf-8"
                )

            message = {
                "type": "match_event",
                "matched_text": match_event.matched_text,
                "original_text": match_event.original_text,
                "match_type": match_event.match_type,
                "screenshot_data": screenshot_data,
                "timestamp": match_event.timestamp.isoformat(),
            }

            return await self._send_message(message)

        except Exception as e:
            self.logger.error(f"发送匹配事件失败: {e}")
            return False

    async def send_status_update(self, status: str) -> bool:
        """
        发送状态更新

        Args:
            status: 状态信息

        Returns:
            是否发送成功
        """
        message = {
            "type": "status_update",
            "status": status,
            "timestamp": datetime.now().isoformat(),
        }
        return await self._send_message(message)

    async def _send_message(self, message: dict) -> bool:
        """
        发送消息，带错误恢复机制

        Args:
            message: 消息内容

        Returns:
            是否发送成功
        """
        if not self.connected or not self.websocket:
            # 如果未连接，将消息加入队列
            self._queue_message(message)
            return False

        # 尝试多次发送
        for attempt in range(3):
            try:
                message_json = json.dumps(message, ensure_ascii=False)

                # 检查消息大小
                message_size = len(message_json.encode("utf-8"))
                if message_size > 1024 * 1024:  # 1MB限制
                    self.logger.warning(f"消息过大 ({message_size} bytes)，尝试压缩")
                    # 如果消息包含截图数据，尝试压缩
                    if "screenshot_data" in message and message["screenshot_data"]:
                        try:
                            # 简单的压缩：减少base64数据
                            original_data = message["screenshot_data"]
                            if len(original_data) > 100000:  # 如果超过100KB
                                # 截取前50KB作为示例
                                message["screenshot_data"] = (
                                    original_data[:50000] + "...[截断]"
                                )
                                message_json = json.dumps(message, ensure_ascii=False)
                                self.logger.info("截图数据已压缩")
                        except Exception as e:
                            self.logger.warning(f"压缩消息失败: {e}")

                await self.websocket.send(message_json)
                return True

            except websockets.exceptions.ConnectionClosed as e:
                self.logger.warning(f"连接已关闭，消息发送失败: {e}")
                self.connected = False
                self._queue_message(message)
                return False

            except websockets.exceptions.WebSocketException as e:
                self.logger.error(f"WebSocket错误 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    await asyncio.sleep(0.1 * (attempt + 1))  # 递增延迟
                else:
                    self.connected = False
                    self._queue_message(message)
                    return False

            except (ConnectionError, OSError) as e:
                self.logger.error(f"网络连接错误 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    await asyncio.sleep(0.5 * (attempt + 1))
                else:
                    self.connected = False
                    self._queue_message(message)
                    return False

            except json.JSONEncodeError as e:
                self.logger.error(f"消息JSON编码失败: {e}")
                # JSON编码错误不需要重试
                return False

            except Exception as e:
                self.logger.error(f"发送消息失败 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    await asyncio.sleep(0.2 * (attempt + 1))
                else:
                    # 连接可能已断开
                    self.connected = False
                    # 将消息加入队列
                    self._queue_message(message)
                    return False

        return False

    def _queue_message(self, message: dict) -> None:
        """将消息加入队列"""
        if len(self.message_queue) >= self.max_queue_size:
            # 队列已满，移除最旧的消息
            self.message_queue.pop(0)
            self.logger.warning("消息队列已满，移除最旧消息")

        self.message_queue.append(message)
        self.logger.debug(f"消息已加入队列，队列长度: {len(self.message_queue)}")

    async def _send_queued_messages(self) -> None:
        """发送队列中的消息"""
        if not self.message_queue:
            return

        self.logger.info(f"发送队列中的 {len(self.message_queue)} 条消息")

        messages_to_send = self.message_queue.copy()
        self.message_queue.clear()

        for message in messages_to_send:
            try:
                await self._send_message(message)
                await asyncio.sleep(0.1)  # 避免发送过快
            except Exception as e:
                self.logger.error(f"发送队列消息失败: {e}")
                # 重新加入队列
                self._queue_message(message)

    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.connected

    def get_connection_status(self) -> dict:
        """获取连接状态信息"""
        return {
            "connected": self.connected,
            "reconnecting": self.reconnecting,
            "server_url": self.server_url,
            "client_id": self.client_id,
            "user_name": self.user_name,
            "queued_messages": len(self.message_queue),
        }

    async def ping_server(self) -> bool:
        """向服务器发送ping"""
        if not self.connected:
            return False

        try:
            ping_message = {"type": "ping", "timestamp": datetime.now().isoformat()}
            return await self._send_message(ping_message)
        except Exception as e:
            self.logger.error(f"发送ping失败: {e}")
            return False

    async def send_status_update(self, status: str) -> bool:
        """
        发送状态更新到服务器

        Args:
            status: 状态字符串 ('connected', 'monitoring', 'idle')

        Returns:
            是否发送成功
        """
        if not self.connected:
            return False

        message = {
            "type": "status_update",
            "status": status,
            "timestamp": datetime.now().isoformat(),
            "client_id": self.client_id
        }
        return await self._send_message(message)
