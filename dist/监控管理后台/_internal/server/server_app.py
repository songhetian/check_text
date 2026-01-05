"""
服务器主应用程序
"""

import asyncio
import logging
import signal
import sys
import json
from pathlib import Path
from typing import Optional

from shared.database_manager import DatabaseManager
from shared.database_config_manager import DatabaseConfigManager
from shared.logging_config import LogManager
from server.websocket_server import MonitoringServer
from server.audio_notifier import AudioNotifier
from shared.utils import get_resource_path


class ServerApplication:
    """服务器应用程序"""

    def __init__(self):
        # 初始化日志管理器
        self.log_manager = LogManager()
        self.logger = self.log_manager.setup_logging("server")

        # 加载数据库配置
        db_config = self._load_database_config()

        # 初始化数据库管理器
        self.db_manager = DatabaseManager(db_config)

        # 初始化配置管理器（基于数据库）
        self.config_manager = DatabaseConfigManager(self.db_manager)

        # 加载配置
        self.config = self.config_manager.load_config()

        # 初始化其他组件
        self.audio_notifier = AudioNotifier(self.config.get("audio", {}))
        self.monitoring_server = MonitoringServer(self.config_manager, self.log_manager)

        # 设置服务器组件的依赖
        self.monitoring_server.set_audio_notifier(self.audio_notifier)
        self.monitoring_server.set_history_manager(
            self.db_manager
        )  # 使用数据库管理器作为历史管理器

        # 应用状态
        self.running = False
        self.shutdown_event = asyncio.Event()

        # GUI回调函数
        self.gui_callbacks = {
            "on_match_event": None,
            "on_client_connect": None,
            "on_client_disconnect": None,
        }

    def _load_database_config(self) -> dict:
        """加载数据库配置"""
        db_config_path = Path(get_resource_path("config/database.json"))

        if db_config_path.exists():
            try:
                with open(db_config_path, "r", encoding="utf-8") as f:
                    db_config = json.load(f)
                return db_config
            except Exception as e:
                self.logger.error(f"加载数据库配置失败: {e}")

        # 默认 MySQL 配置
        return {
            "host": "localhost",
            "port": 3306,
            "user": "root",
            "password": "",
            "database": "screen_monitor"
        }

    @property
    def history_manager(self):
        """历史管理器属性"""
        return self.db_manager

    def set_gui_callback(self, event_type: str, callback):
        """设置GUI回调函数"""
        if event_type in self.gui_callbacks:
            self.gui_callbacks[event_type] = callback

    def notify_gui(self, event_type: str, *args, **kwargs):
        """通知GUI更新"""
        callback = self.gui_callbacks.get(event_type)
        if callback:
            try:
                callback(*args, **kwargs)
            except Exception as e:
                self.logger.error(f"GUI回调失败: {e}")

    async def start(self, host: Optional[str] = None, port: Optional[int] = None):
        """启动服务器应用"""
        if self.running:
            self.logger.warning("服务器已在运行")
            return

        try:
            self.logger.info("正在启动屏幕监控服务器...")

            # 启动WebSocket服务器
            await self.monitoring_server.start_server(host, port)

            # 设置信号处理
            self._setup_signal_handlers()

            self.running = True
            self.logger.info("服务器启动完成")

            # 等待关闭信号
            await self.shutdown_event.wait()

        except Exception as e:
            self.logger.error(f"启动服务器失败: {e}")
            raise

    async def stop(self):
        """停止服务器应用"""
        if not self.running:
            return

        self.logger.info("正在停止服务器...")

        try:
            # 停止WebSocket服务器
            await self.monitoring_server.stop_server()

            self.running = False
            self.shutdown_event.set()

            self.logger.info("服务器已停止")

        except Exception as e:
            self.logger.error(f"停止服务器时发生错误: {e}")

    def _setup_signal_handlers(self):
        """设置信号处理器"""

        def signal_handler(signum, frame):
            self.logger.info(f"接收到信号 {signum}，准备关闭服务器...")
            asyncio.create_task(self.stop())

        # 设置信号处理
        if sys.platform != "win32":
            signal.signal(signal.SIGINT, signal_handler)
            signal.signal(signal.SIGTERM, signal_handler)

    def get_server_status(self) -> dict:
        """获取服务器状态"""
        return {
            "running": self.running,
            "client_count": self.monitoring_server.get_client_count(),
            "connected_clients": [
                {
                    "client_id": client.client_id,
                    "user_name": client.user_name,
                    "ip_address": client.ip_address,
                    "connection_time": client.connection_time.isoformat(),
                    "status": client.status,
                }
                for client in self.monitoring_server.get_connected_clients()
            ],
            "config": self.config,
        }

    async def update_config(self, new_config: dict):
        """更新配置"""
        try:
            # 验证配置
            if not self.config_manager.validate_config(new_config):
                raise ValueError("配置验证失败")

            # 保存配置
            if not self.config_manager.save_config(new_config):
                raise ValueError("保存配置失败")

            # 更新内部配置
            self.config = new_config

            # 广播配置到所有客户端
            await self.monitoring_server.broadcast_config(new_config)

            # 更新音频通知器配置
            if "audio" in new_config:
                self.audio_notifier.update_config(new_config["audio"])

            self.logger.info("配置更新成功")
            return True

        except Exception as e:
            self.logger.error(f"更新配置失败: {e}")
            return False

    def add_monitor_text(self, text: str, match_type: str = "contains", alert_sound: str = None) -> bool:
        """添加监控文字"""
        try:
            monitor_texts = self.config.get("monitor", {}).get("texts", [])

            # 检查是否已存在
            for existing_text in monitor_texts:
                if (
                    existing_text.get("text") == text
                    and existing_text.get("match_type") == match_type
                ):
                    self.logger.warning(f"监控文字已存在: {text}")
                    return False

            # 添加新的监控文字
            new_text = {
                "id": f"text_{len(monitor_texts) + 1}",
                "text": text,
                "match_type": match_type,
                "enabled": True,
                "alert_sound": alert_sound,
            }

            monitor_texts.append(new_text)

            # 更新配置
            if "monitor" not in self.config:
                self.config["monitor"] = {}
            self.config["monitor"]["texts"] = monitor_texts

            # 异步更新配置
            asyncio.create_task(self.update_config(self.config))

            self.logger.info(f"添加监控文字: {text} ({match_type})")
            return True

        except Exception as e:
            self.logger.error(f"添加监控文字失败: {e}")
            return False

    def remove_monitor_text(self, text_id: str) -> bool:
        """删除监控文字"""
        try:
            success = self.db_manager.remove_monitor_text(text_id)
            if success:
                # 重新加载配置以同步内存
                self.config = self.config_manager.load_config()
                # 广播更新
                asyncio.create_task(self.monitoring_server.broadcast_config(self.config))
                return True
            return False
        except Exception as e:
            self.logger.error(f"删除监控文字失败: {e}")
            return False

    # ==================== 用户管理接口 ====================

    def add_user(self, user_name: str, password: str, role: str = 'user', display_name: str = None) -> bool:
        """添加用户"""
        from shared.auth_utils import hash_password
        p_hash = hash_password(password)
        return self.db_manager.add_user(user_name, p_hash, role, display_name)

    def delete_users(self, user_ids: list) -> int:
        """批量删除用户"""
        return self.db_manager.delete_users_batch(user_ids)

    def get_users(self) -> list:
        """获取所有用户"""
        return self.db_manager.get_users_list()

    # ==================== 远程控制接口 ====================

    async def toggle_monitoring(self, client_id: str, enabled: bool):
        """启用或停用特定客户端的监控"""
        command = "start_monitoring" if enabled else "stop_monitoring"
        success = await self.monitoring_server.send_control_command(client_id, command)
        if success:
            self.logger.info(f"成功下发指令 {command} 到客户端 {client_id}")
        return success

    def play_test_notification(self, sound_type: str = "default") -> bool:
        """播放测试通知"""
        return self.audio_notifier.test_audio(sound_type)


async def main():
    """主函数"""
    app = ServerApplication()

    try:
        await app.start()
    except KeyboardInterrupt:
        print("\n接收到中断信号，正在关闭服务器...")
    except Exception as e:
        print(f"服务器运行时发生错误: {e}")
    finally:
        await app.stop()


if __name__ == "__main__":
    # 在Windows上设置事件循环策略
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    asyncio.run(main())
