"""
监控客户端主类
"""

import asyncio
import logging
import threading
import time
from datetime import datetime
from typing import Optional, List, Callable, Dict, Any
from PIL import Image

from shared.models import MonitorConfig, MatchEvent, Region, MonitorText
from shared.config import ConfigManager
from .screen_capture import ScreenCapture
from .ocr_processor import OCRProcessor
from .text_matcher import TextMatcher, Match
from .screenshot_processor import ScreenshotProcessor
from .server_discovery import ServerDiscovery
from .websocket_client import WebSocketClient
from .user_identity_manager import UserIdentityManager


class MonitoringClient:
    """监控客户端"""

    def __init__(self, client_id: str, user_name: Optional[str] = None):
        """
        初始化监控客户端

        Args:
            client_id: 客户端ID
            user_name: 用户姓名（可选，如果未提供会自动获取）
        """
        self.client_id = client_id

        # 初始化配置管理器
        self.config_manager = ConfigManager()

        # 初始化用户身份管理器
        self.identity_manager = UserIdentityManager(self.config_manager)

        # 设置或获取用户身份
        if user_name:
            self.identity_manager.set_user_name(user_name)

        self.user_name = self.identity_manager.get_user_name() or "未知用户"
        self._password = self.identity_manager.get_password()

        # 服务器连接地址
        self.server_url = None

        # 组件初始化
        self.screen_capture = ScreenCapture()
        self.ocr_processor = OCRProcessor()
        self.text_matcher = TextMatcher()
        self.screenshot_processor = ScreenshotProcessor()

        # 网络组件
        self.server_discovery = ServerDiscovery()
        self.websocket_client = WebSocketClient(self.client_id, self.user_name)

        # 配置和状态
        self.config: Optional[MonitorConfig] = MonitorConfig(
            monitor_texts=[],
            scan_interval=3,
            scan_region=None,
            match_modes=["contains", "exact", "regex"],
        )
        self.is_monitoring = False
        self._monitoring_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._login_failed = False  # 标记登录是否失败

        # 网络状态
        self.auto_discover_enabled = True
        self.connected_to_server = False
        self.server_url: Optional[str] = None

        # 网络回调函数 (由外部 GUI 设置)
        self.on_server_found_ext: Optional[Callable[[str, int, str], None]] = None
        self.on_discovery_complete_ext: Optional[Callable[[List[tuple]], None]] = None

        # 业务回调函数
        self.on_match_found: Optional[Callable[[MatchEvent], None]] = None
        self.on_connected: Optional[Callable[[], None]] = None
        self.on_disconnected: Optional[Callable[[], None]] = None
        self.on_config_updated: Optional[Callable[[MonitorConfig], None]] = None
        self.on_login_failed: Optional[Callable[[str], None]] = None

        self.logger = logging.getLogger(__name__)

        # 设置网络回调
        self._setup_network_callbacks()

    def _setup_network_callbacks(self) -> None:
        """设置网络回调函数"""
        # 服务器发现回调
        self.server_discovery.on_server_found = self._on_server_found
        self.server_discovery.on_discovery_complete = self._on_discovery_complete

        # WebSocket客户端回调
        self.websocket_client.on_connected = self._on_websocket_connected
        self.websocket_client.on_disconnected = self._on_websocket_disconnected
        self.websocket_client.on_config_received = self._on_config_received
        self.websocket_client.on_control_received = self._on_control_received
        self.websocket_client.on_login_result = self._on_login_result
        self.websocket_client.on_sound_received = self._on_sound_received

    def _on_server_found(self, host: str, port: int, admin_name: str) -> None:
        """服务器发现回调"""
        server_url = f"ws://{host}:{port}"
        self.logger.info(f"发现服务器: {server_url} (管理员: {admin_name})")

        # 如果还未连接且没有设置 server_url，尝试连接到第一个发现的服务器
        if not self.connected_to_server and not self.server_url:
            self.connect_to_server(server_url)

        # 通知外部回调 (GUI层)
        if self.on_server_found_ext:
            try:
                self.on_server_found_ext(host, port, admin_name)
            except Exception as e:
                self.logger.error(f"外部发现回调失败: {e}")

    def _on_discovery_complete(self, servers: List[tuple]) -> None:
        """服务器发现完成回调"""
        self.logger.info(f"服务器发现完成，共发现 {len(servers)} 个服务器")

        # 通知外部回调
        if self.on_discovery_complete_ext:
            try:
                self.on_discovery_complete_ext(servers)
            except Exception as e:
                self.logger.error(f"外部发现完成回调失败: {e}")

    def _on_websocket_connected(self) -> None:
        """WebSocket连接成功回调"""
        self.connected_to_server = True
        self.logger.info("已连接到监控服务器")

        # 停止服务器发现
        if self.auto_discover_enabled:
            self.server_discovery.stop_continuous_discovery()

        # 发送登录请求
        # 优先使用已保存的密码，如果不存在则从 identity_manager 获取
        password = self._password
        if not password:
            password = self.identity_manager.get_password()
        asyncio.run_coroutine_threadsafe(
            self.websocket_client.login(self.user_name, password),
            self.websocket_client.loop,
        )

        # 调用外部回调
        if self.on_connected:
            try:
                self.on_connected()
            except Exception as e:
                self.logger.error(f"连接回调失败: {e}")

    def _on_websocket_disconnected(self) -> None:
        """WebSocket断开连接回调"""
        self.connected_to_server = False
        self.logger.info("与监控服务器断开连接")

        # 如果启用自动发现，重新开始服务器发现
        if self.auto_discover_enabled:
            self.start_server_discovery()

        # 调用外部回调
        if self.on_disconnected:
            try:
                self.on_disconnected()
            except Exception as e:
                self.logger.error(f"断开连接回调失败: {e}")

    async def _on_login_result(self, success: bool, message: str) -> None:
        """登录结果回调"""
        if success:
            self.logger.info(f"登录成功: {self.user_name}")
            # 登录成功后会自动触发 _on_config_received
        else:
            self.logger.error(f"登录失败: {message}")
            self.connected_to_server = False
            self._login_failed = True  # 标记登录失败
            # 如果登录失败，断开连接以触发重连或重新发现
            self.disconnect_from_server()
            # 通知外部回调
            if self.on_login_failed:
                try:
                    self.on_login_failed(message)
                except Exception as e:
                    self.logger.error(f"登录失败回调失败: {e}")
            # 通知断开连接回调
            if self.on_disconnected:
                try:
                    self.on_disconnected()
                except Exception as e:
                    self.logger.error(f"断开连接回调失败: {e}")

    def _on_control_received(self, command: str, params: Dict[str, Any]) -> None:
        """控制指令接收回调"""
        if command == "start_monitoring":
            self.logger.info("响应服务器指令: 开启监控")
            self.start_monitoring()
        elif command == "stop_monitoring":
            self.logger.info("响应服务器指令: 停止监控")
            self.stop_monitoring()
        else:
            self.logger.warning(f"接收到未知控制指令: {command}")

    def _on_config_received(self, config_data: Dict[str, Any]) -> None:
        """配置接收回调"""
        try:
            # 解析配置数据
            monitor_texts = []
            for text_data in config_data.get("monitor", {}).get("texts", []):
                if isinstance(text_data, dict):
                    monitor_text = MonitorText(
                        id=text_data.get("id", ""),
                        text=text_data.get("text", ""),
                        match_type=text_data.get("match_type", "contains"),
                        enabled=text_data.get("enabled", True),
                        alert_sound=text_data.get("alert_sound"),
                    )
                    monitor_texts.append(monitor_text)

            # 创建监控配置
            config = MonitorConfig(
                monitor_texts=monitor_texts,
                scan_interval=config_data.get("client", {}).get("scan_interval", 3),
                scan_region=None,  # 可以从配置中解析
                match_modes=config_data.get("monitor", {}).get(
                    "match_modes", ["contains", "exact", "regex"]
                ),
            )

            # 更新配置
            self.update_config(config)

            # 同步提示音文件
            self._sync_sound_files()

            # 调用外部回调
            if self.on_config_updated:
                try:
                    self.on_config_updated(config)
                except Exception as e:
                    self.logger.error(f"配置更新回调失败: {e}")

        except Exception as e:
            self.logger.error(f"处理配置更新失败: {e}")

    def _on_sound_received(self, filename: str, data: bytes) -> None:
        """接收并保存同步的提示音文件"""
        try:
            asset_dir = Path("client/assets/sounds")
            asset_dir.mkdir(parents=True, exist_ok=True)

            target_path = asset_dir / filename
            with open(target_path, "wb") as f:
                f.write(data)
            self.logger.info(f"成功保存提示音文件: {target_path}")
        except Exception as e:
            self.logger.error(f"保存提示音文件失败: {e}")

    def _sync_sound_files(self) -> None:
        """同步配置中引用的提示音文件"""
        if not self.config:
            return

        needed_sounds = set()
        for mt in self.config.monitor_texts:
            # 只有非预设的声音需要从服务器同步
            if mt.alert_sound and not mt.alert_sound.startswith("sounds/"):
                needed_sounds.add(mt.alert_sound)

        if not needed_sounds:
            return

        self.logger.info(f"开始同步提示音文件，共需要 {len(needed_sounds)} 个文件")

        asset_dir = Path("client/assets/sounds")
        asset_dir.mkdir(parents=True, exist_ok=True)

        for sound in needed_sounds:
            if not (asset_dir / sound).exists():
                # 异步请求文件
                if self.websocket_client.loop:
                    asyncio.run_coroutine_threadsafe(
                        self.websocket_client.request_sound_file(sound),
                        self.websocket_client.loop,
                    )
                else:
                    self.logger.warning("跳过同步: WebSocket 事件循环未运行")

    def start_server_discovery(self) -> bool:
        """
        启动服务器发现

        Returns:
            是否启动成功
        """
        if not self.auto_discover_enabled:
            self.logger.info("自动服务器发现已禁用")
            return False

        try:
            # 加载客户端配置
            config = self.config_manager.load_config()
            port_range = config.get("client", {}).get("port_range", [8765, 8770])

            # 设置端口范围
            self.server_discovery.port_range = (port_range[0], port_range[1])

            # 启动持续发现
            self.server_discovery.start_continuous_discovery(interval=30)

            self.logger.info("服务器发现已启动")
            return True

        except Exception as e:
            self.logger.error(f"启动服务器发现失败: {e}")
            return False

    def stop_server_discovery(self) -> None:
        """停止服务器发现"""
        self.server_discovery.stop_continuous_discovery()
        self.logger.info("服务器发现已停止")

    def connect_to_server(self, server_url: str) -> bool:
        """
        连接到指定服务器

        Args:
            server_url: 服务器WebSocket URL

        Returns:
            是否开始连接（异步操作）
        """
        try:
            self.server_url = server_url

            # 启动WebSocket客户端
            if (
                not self.websocket_client.loop_thread
                or not self.websocket_client.loop_thread.is_alive()
            ):
                self.websocket_client.start()

            # 连接到服务器 (这是异步操作，需要提交到事件循环)
            if (
                self.websocket_client.loop
                and not self.websocket_client.loop.is_closed()
            ):
                asyncio.run_coroutine_threadsafe(
                    self.websocket_client.connect_to_server(server_url),
                    self.websocket_client.loop,
                )
            else:
                self.logger.error("WebSocket 事件循环未运行，无法连接")
                return False

            self.logger.info(f"开始连接到服务器: {server_url}")
            return True

        except Exception as e:
            self.logger.error(f"连接服务器失败: {e}")
            return False

    def disconnect_from_server(self) -> None:
        """断开服务器连接"""
        # 尝试发送断开状态
        if (
            self.connected_to_server
            and self.websocket_client.loop
            and not self.websocket_client.loop.is_closed()
        ):
            try:
                asyncio.run_coroutine_threadsafe(
                    self.websocket_client.send_status_update("disconnected"),
                    self.websocket_client.loop,
                )
            except Exception:
                pass

        self.websocket_client.stop()
        self.connected_to_server = False
        self.server_url = None
        self.logger.info("已断开服务器连接")

    def ensure_user_identity(self, parent=None) -> bool:
        """
        确保用户身份已设置

        Args:
            parent: 父窗口（用于GUI对话框）

        Returns:
            是否成功获取用户身份
        """
        result = self.identity_manager.ensure_user_identity(parent)
        if result:
            self.user_name, self._password = result
            # 更新WebSocket客户端的用户名
            self.websocket_client.user_name = self.user_name
            return True
        return False

    def update_config(self, config: MonitorConfig) -> None:
        """
        更新监控配置

        Args:
            config: 新的监控配置
        """
        self.config = config

        # 更新文字匹配器
        self.text_matcher.update_patterns(config.monitor_texts)

        # 记录加载的关键词
        if config.monitor_texts:
            self.logger.info(f"已加载 {len(config.monitor_texts)} 个监控关键词:")
            for text in config.monitor_texts:
                status = "启用" if text.enabled else "禁用"
                self.logger.info(f"  - '{text.text}' ({text.match_type}, {status})")
        else:
            self.logger.warning("未加载任何监控关键词！监控将无法工作。")

        # 更新屏幕捕获区域
        if config.scan_region:
            self.screen_capture.set_capture_region(
                config.scan_region.x,
                config.scan_region.y,
                config.scan_region.width,
                config.scan_region.height,
            )
        else:
            self.screen_capture.clear_capture_region()

        self.logger.info(
            f"配置已更新: 扫描间隔={config.scan_interval}秒, 监控模式数={len(config.monitor_texts)}"
        )

    def start_monitoring(self) -> bool:
        """
        开始监控

        Returns:
            是否成功启动
        """
        if self.is_monitoring:
            self.logger.warning("监控已在运行中")
            return False

        # 检查是否有残留的监控线程
        if self._monitoring_thread and self._monitoring_thread.is_alive():
            self.logger.warning("检测到残留的监控线程，先停止")
            self.is_monitoring = False
            self._stop_event.set()
            # 等待线程结束
            if self._monitoring_thread.is_alive():
                self._monitoring_thread.join(timeout=2.0)

        if not self.config:
            self.logger.error("未设置监控配置")
            return False

        self.is_monitoring = True
        self._stop_event.clear()

        # 发送状态更新到服务器
        if self.connected_to_server:
            try:
                asyncio.run_coroutine_threadsafe(
                    self.websocket_client.send_status_update("monitoring"),
                    self.websocket_client.loop,
                )
            except Exception as e:
                self.logger.error(f"发送启动监控状态失败: {e}")

        # 启动监控线程
        self._monitoring_thread = threading.Thread(
            target=self._monitoring_loop,
            name=f"MonitoringThread-{self.client_id}",
            daemon=True,
        )
        self._monitoring_thread.start()

        self.logger.info("监控已启动")
        return True

    def stop_monitoring(self) -> None:
        """停止监控"""
        if not self.is_monitoring:
            self.logger.debug("监控未运行，无需停止")
            return

        self.logger.info("开始停止监控...")
        self.is_monitoring = False
        self._stop_event.set()

        # 发送状态更新到服务器
        if self.connected_to_server:
            try:
                asyncio.run_coroutine_threadsafe(
                    self.websocket_client.send_status_update("connected"),
                    self.websocket_client.loop,
                )
            except Exception as e:
                self.logger.error(f"发送停止监控状态失败: {e}")

        # 等待监控线程结束，确保线程完全停止
        if self._monitoring_thread and self._monitoring_thread.is_alive():
            try:
                self._monitoring_thread.join(timeout=3.0)  # 等待最多3秒
                if self._monitoring_thread.is_alive():
                    self.logger.warning(
                        "监控线程未能在超时时间内停止，可能需要强制清理"
                    )
                else:
                    self.logger.info("监控线程已正常停止")
            except Exception as e:
                self.logger.error(f"等待监控线程停止时出错: {e}")

        # 只有在确认线程已停止后才清理引用
        if self._monitoring_thread and not self._monitoring_thread.is_alive():
            self._monitoring_thread = None
            self.logger.debug("线程引用已清理")

        self.logger.info("监控已停止")

    def _monitoring_loop(self) -> None:
        """监控主循环"""
        self.logger.info("监控循环开始")

        while not self._stop_event.is_set() and self.is_monitoring:
            try:
                # 执行一次扫描
                self._perform_scan()

                # 等待下一次扫描
                scan_interval = self.config.scan_interval if self.config else 5
                if self._stop_event.wait(timeout=scan_interval):
                    break  # 收到停止信号

            except Exception as e:
                self.logger.error(f"监控循环出错: {e}")
                # 短暂等待后继续
                if self._stop_event.wait(timeout=1.0):
                    break

        self.logger.info("监控循环结束")

    def _perform_scan(self) -> None:
        """执行一次屏幕扫描，带错误恢复机制"""
        scan_start_time = time.time()

        try:
            # 1. 捕获屏幕
            screen_image = None
            for attempt in range(2):
                try:
                    screen_image = self.screen_capture.capture_screen()
                    break
                except Exception as e:
                    self.logger.error(f"屏幕捕获失败 (尝试 {attempt + 1}/2): {e}")
                    if attempt == 0:
                        time.sleep(0.5)  # 等待后重试
                    else:
                        self.logger.error("屏幕捕获彻底失败，跳过此次扫描")
                        return

            if screen_image is None:
                self.logger.warning("屏幕图像为空，跳过此次扫描")
                return

            # 2. OCR文字识别（已经有内置的错误恢复机制）
            extracted_texts = self.ocr_processor.extract_text(screen_image)
            if not extracted_texts:
                self.logger.debug("未识别到文字，跳过匹配检查")
                return

            # 3. 合并文字
            combined_text = self.ocr_processor.process_text_results(extracted_texts)
            if not combined_text.strip():
                self.logger.debug("合并后的文字为空，跳过匹配检查")
                return

            # 4. 查找匹配
            matches = []
            try:
                matches = self.text_matcher.find_matches(combined_text)
                self.logger.info(f"匹配检查完成: 找到 {len(matches)} 个匹配")
                if matches:
                    for match in matches:
                        self.logger.info(
                            f"  匹配内容: '{match.matched_content}', 关键词: '{match.monitor_text.text}'"
                        )
            except Exception as e:
                self.logger.error(f"文字匹配失败: {e}")
                return

            # 5. 处理匹配结果
            for match in matches:
                try:
                    self._handle_match(match, screen_image, combined_text)
                except Exception as e:
                    self.logger.error(f"处理匹配结果失败: {e}")
                    # 继续处理其他匹配，不中断整个流程

            # 记录扫描性能
            scan_duration = time.time() - scan_start_time
            if scan_duration > 5.0:  # 如果扫描时间超过5秒
                self.logger.warning(f"扫描耗时过长: {scan_duration:.2f}秒")

        except MemoryError as e:
            self.logger.error(f"内存不足，跳过此次扫描: {e}")
            # 尝试清理内存
            import gc

            gc.collect()

        except Exception as e:
            self.logger.error(f"屏幕扫描失败: {e}")
            # 记录详细的错误信息用于调试
            import traceback

            self.logger.debug(f"扫描错误详情: {traceback.format_exc()}")

    def _handle_match(
        self, match: Match, screen_image: Image.Image, original_text: str
    ) -> None:
        """
        处理匹配结果，带错误恢复机制

        Args:
            match: 匹配结果
            screen_image: 原始屏幕图像
            original_text: 原始OCR文本
        """
        try:
            # 捕获匹配区域截图
            screenshot_data = None
            try:
                screenshot_data = self.screenshot_processor.capture_match_screenshot(
                    screen_image
                )
            except Exception as e:
                self.logger.warning(f"截图捕获失败，继续处理匹配事件: {e}")

            # 压缩截图
            if screenshot_data:
                try:
                    screenshot_data = self.screenshot_processor.compress_screenshot(
                        screenshot_data, quality=85, max_size=(800, 600)  # 限制最大尺寸
                    )
                except Exception as e:
                    self.logger.warning(f"截图压缩失败: {e}")
                    # 如果压缩失败，尝试使用原始截图
                    pass

            # 创建匹配事件
            match_event = MatchEvent(
                client_id=self.client_id,
                user_name=self.user_name,
                matched_text=match.matched_content,
                original_text=original_text,
                timestamp=datetime.now(),
                screen_region=self.screen_capture.get_capture_region(),
                match_type=match.monitor_text.match_type,
                screenshot_data=screenshot_data,
            )

            # 调用回调函数
            if self.on_match_found:
                try:
                    self.on_match_found(match_event)
                except Exception as e:
                    self.logger.error(f"匹配回调失败: {e}")

            # 发送匹配事件到服务器
            if self.connected_to_server:
                try:
                    # 异步发送匹配事件
                    if (
                        self.websocket_client.loop
                        and not self.websocket_client.loop.is_closed()
                    ):
                        future = asyncio.run_coroutine_threadsafe(
                            self.websocket_client.send_match_event(match_event),
                            self.websocket_client.loop,
                        )
                        # 设置超时，避免阻塞
                        try:
                            future.result(timeout=5.0)
                        except asyncio.TimeoutError:
                            self.logger.warning("发送匹配事件超时")
                        except Exception as e:
                            self.logger.error(f"发送匹配事件异常: {e}")

                except Exception as e:
                    self.logger.error(f"发送匹配事件到服务器失败: {e}")

            self.logger.info(
                f"发现匹配: '{match.matched_content}' (类型: {match.monitor_text.match_type})"
            )

        except Exception as e:
            self.logger.error(f"处理匹配结果失败: {e}")
            # 记录详细错误信息
            import traceback

            self.logger.debug(f"匹配处理错误详情: {traceback.format_exc()}")

    def get_status(self) -> dict:
        """
        获取客户端状态

        Returns:
            状态信息字典
        """
        return {
            "client_id": self.client_id,
            "user_name": self.user_name,
            "is_monitoring": self.is_monitoring,
            "config_loaded": self.config is not None,
            "pattern_count": self.text_matcher.get_pattern_count(),
            "enabled_pattern_count": self.text_matcher.get_enabled_pattern_count(),
            "capture_region": self.screen_capture.get_capture_region(),
            "screen_size": self.screen_capture.get_screen_size(),
            "connected_to_server": self.connected_to_server,
            "server_url": self.server_url,
            "auto_discover_enabled": self.auto_discover_enabled,
            "discovery_active": self.server_discovery.is_discovery_active(),
            "websocket_status": self.websocket_client.get_connection_status(),
        }

    def test_ocr(self, region: Optional[Region] = None) -> List[str]:
        """
        测试OCR功能

        Args:
            region: 可选的测试区域

        Returns:
            识别到的文字列表
        """
        try:
            image = self.screen_capture.capture_screen(region)
            texts = self.ocr_processor.extract_text(image)
            self.logger.info(f"OCR测试完成，识别到 {len(texts)} 个文字片段")
            return texts
        except Exception as e:
            self.logger.error(f"OCR测试失败: {e}")
            return []

    def test_capture(self, region: Optional[Region] = None) -> Optional[bytes]:
        """
        测试屏幕捕获功能

        Args:
            region: 可选的测试区域

        Returns:
            截图字节数据
        """
        try:
            return self.screen_capture.capture_to_bytes(region)
        except Exception as e:
            self.logger.error(f"屏幕捕获测试失败: {e}")
            return None

    def shutdown(self) -> None:
        """完全关闭客户端"""
        self.logger.info("正在关闭监控客户端...")

        # 停止监控
        self.stop_monitoring()

        # 停止网络组件
        self.stop_server_discovery()
        self.disconnect_from_server()

        # 强制关闭WebSocket事件循环
        try:
            if (
                self.websocket_client.loop
                and not self.websocket_client.loop.is_closed()
            ):
                # 停止事件循环
                self.websocket_client.loop.call_soon_threadsafe(
                    self.websocket_client.loop.stop
                )
                self.logger.info("事件循环已停止")
        except Exception as e:
            self.logger.error(f"停止事件循环失败: {e}")

        self.logger.info("监控客户端已关闭")

    def set_auto_discover(self, enabled: bool) -> None:
        """
        设置自动服务器发现

        Args:
            enabled: 是否启用自动发现
        """
        self.auto_discover_enabled = enabled

        if enabled and not self.connected_to_server:
            self.start_server_discovery()
        elif not enabled:
            self.stop_server_discovery()

    def manual_server_scan(self) -> List[tuple]:
        """
        手动扫描服务器

        Returns:
            发现的服务器列表
        """
        return self.server_discovery.scan_network()

    def stop_scan(self) -> None:
        """停止当前的扫描"""
        self.server_discovery.stop_scan()

    def send_status_update(self, status: str) -> bool:
        """
        发送状态更新到服务器

        Args:
            status: 状态信息

        Returns:
            是否发送成功
        """
        if not self.connected_to_server:
            return False

        try:
            if (
                self.websocket_client.loop
                and not self.websocket_client.loop.is_closed()
            ):
                future = asyncio.run_coroutine_threadsafe(
                    self.websocket_client.send_status_update(status),
                    self.websocket_client.loop,
                )
                return future.result(timeout=5.0)
        except Exception as e:
            self.logger.error(f"发送状态更新失败: {e}")

        return False
