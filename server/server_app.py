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
        # 初始化循环引用
        self.loop: Optional[asyncio.AbstractEventLoop] = None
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
        self.logger.info("正在初始化音频通知器...")
        self.audio_notifier = AudioNotifier(self.config.get("audio", {}))

        self.logger.info("正在初始化监控服务器...")
        self.monitoring_server = MonitoringServer(self.config_manager, self.log_manager)

        # 设置服务器组件的依赖
        self.monitoring_server.set_audio_notifier(self.audio_notifier)
        self.monitoring_server.set_history_manager(
            self.db_manager
        )  # 使用数据库管理器作为历史管理器

        # 应用状态
        self.running = False
        self.shutdown_event = asyncio.Event()
        self.logger.info("ServerApplication 初始化完成")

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

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        """设置异步事件循环"""
        self.loop = loop

    def _run_async(self, coro):
        """在事件循环中安全运行协程 (线程安全)"""
        if self.loop and self.loop.is_running():
            return asyncio.run_coroutine_threadsafe(coro, self.loop)
        else:
            # 如果循环没运行，尝试直接创建任务
            try:
                self.logger.warning("事件循环未运行或不可用，尝试直接创建任务")
                return asyncio.create_task(coro)
            except RuntimeError:
                self.logger.error("无法在当前线程创建异步任务，且后台循环未就绪")
                return None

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
                    "user_id": client.user_id,
                    "ip_address": client.ip_address,
                    "connection_time": client.connection_time.isoformat() if client.connection_time else "",
                    "last_activity": client.last_activity.isoformat() if client.last_activity else "",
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

    def add_monitor_text(self, text: str, match_type: str = "contains", alert_sound: Optional[str] = None) -> bool:
        """添加监控文字"""
        try:
            # 直接通过数据库管理器添加，避免配置更新过程中的清空问题
            # 使用None作为created_by，避免外键约束问题
            created_by = None  # 数据库会设为NULL
            
            text_id = self.db_manager.add_monitor_text(text, match_type, created_by, 0, None, alert_sound)
            
            if text_id:
                # 重新加载配置以同步内存
                self.config = self.config_manager.load_config()
                # 广播配置更新 (线程安全)
                self._run_async(self.monitoring_server.broadcast_config(self.config))
                self.logger.info(f"添加监控文字成功: {text} ({match_type})")
                return True
            else:
                self.logger.error(f"添加监控文字失败: {text}")
                return False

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
                # 广播更新 (线程安全)
                self._run_async(self.monitoring_server.broadcast_config(self.config))
                return True
            return False
        except Exception as e:
            self.logger.error(f"更新监控文字失败: {e}")
            return False

    def update_monitor_text(self, text_id: str, **kwargs) -> bool:
        """更新监控文字"""
        try:
            success = self.db_manager.update_monitor_text(text_id, **kwargs)
            if success:
                # 重新加载配置以同步内存
                self.config = self.config_manager.load_config()
                # 广播更新 (线程安全)
                self._run_async(self.monitoring_server.broadcast_config(self.config))
                return True
            return False
        except Exception as e:
            self.logger.error(f"更新监控文字失败: {e}")
            return False

    # ==================== 用户管理接口 ====================

    def add_user(self, user_name: str, password: str, role: str = 'user',
                 display_name: str = None, dept_id: str = None, allowed_depts: list = None,
                 current_admin_role: str = 'admin') -> bool:
        """添加用户"""
        from shared.auth_utils import hash_password

        # 验证管理员操作权限
        is_valid, error_msg = self.db_manager.validate_admin_operation(current_admin_role, role)
        if not is_valid:
            self.logger.error(f"权限验证失败: {error_msg}")
            return False

        p_hash = hash_password(password)
        return self.db_manager.add_user(user_name, p_hash, role, display_name, dept_id, allowed_depts)

    def update_user(self, user_id: str, current_admin_role: str = 'admin', allowed_depts: list = None, **kwargs) -> bool:
        """更新用户信息 (带权限验证)"""
        # 1. 获取目标用户信息
        target_user = self.db_manager.get_user_by_id(user_id)
        if not target_user:
            self.logger.error("用户不存在")
            return False

        # 2. 验证操作权限 (管理范围)
        if not self.db_manager.can_admin_manage_user(current_admin_role, allowed_depts, target_user.get("dept_id")):
            self.logger.error("无权修改该部门的用户")
            return False

        # 3. 验证角色变更 (如果涉及)
        if "role" in kwargs:
            is_valid, error_msg = self.db_manager.validate_admin_operation(current_admin_role, kwargs["role"])
            if not is_valid:
                self.logger.error(f"权限验证失败: {error_msg}")
                return False

        # 4. 防止部门管理员修改其他管理员 (dept_admin 不能修改 admin 或其他 dept_admin)
        # 简化逻辑：dept_admin 只能修改 user 角色
        if current_admin_role == 'dept_admin':
            if target_user.get("role") in ['admin', 'dept_admin'] and target_user.get("user_id") != kwargs.get("user_id"):
                 # 注意：如果是修改自己？通常不允许修改自己的权限/部门，只允许改密码等。
                 # 这里简单起见，dept_admin 只能修改 user 角色。
                 self.logger.error("部门管理员不能修改管理员账号")
                 return False

        if "password" in kwargs:
            from shared.auth_utils import hash_password
            kwargs["password_hash"] = hash_password(kwargs.pop("password"))

        success = self.db_manager.update_user(user_id, **kwargs)

        # 如果是停用账号且更新成功，尝试断开该用户的 WebSocket 连接
        if success and kwargs.get("is_active") is False:
            if target_user.get("user_name"):
                 self._run_async(self.monitoring_server.disconnect_user(target_user.get("user_name")))

        return success

    def delete_users(self, user_ids: list, current_admin_role: str = 'admin', allowed_depts: list = None) -> int:
        """批量删除用户 (带权限验证)"""
        # 验证所有目标用户
        valid_ids = []
        for uid in user_ids:
            target_user = self.db_manager.get_user_by_id(uid)
            if not target_user: continue

            # 权限检查
            if not self.db_manager.can_admin_manage_user(current_admin_role, allowed_depts, target_user.get("dept_id")):
                self.logger.warning(f"跳过无权删除的用户 ID: {uid}")
                continue

            # dept_admin 不能删除管理员
            if current_admin_role == 'dept_admin' and target_user.get("role") in ['admin', 'dept_admin']:
                self.logger.warning(f"跳过无权删除的管理员 ID: {uid}")
                continue

            valid_ids.append(uid)

        if not valid_ids:
            return 0

        return self.db_manager.delete_users_batch(valid_ids)

    def get_users(self, admin_role: str = 'admin', allowed_depts: list = None,
                  search_name: str = None, dept_id: str = None, role: str = None,
                  status: bool = None, page: int = 1, page_size: int = 20) -> list:
        """获取用户列表 (带权限过滤、搜索和分页)"""
        return self.db_manager.get_users_list(
            admin_role, allowed_depts, search_name, dept_id, role, status, page, page_size
        )

    def get_users_count(self, admin_role: str = 'admin', allowed_depts: list = None,
                        search_name: str = None, dept_id: str = None, role: str = None,
                        status: bool = None) -> int:
        """获取符合条件的用户总数"""
        return self.db_manager.get_users_count(
            admin_role, allowed_depts, search_name, dept_id, role, status
        )

    # ==================== 部门管理接口 ====================

    def get_departments(self) -> list:
        """获取所有部门"""
        return self.db_manager.get_departments()

    def add_department(self, name: str, parent_id: str = None, description: str = None) -> bool:
        """添加部门"""
        return self.db_manager.add_department(name, parent_id, description) is not None

    def update_department(self, dept_id: str, **kwargs) -> bool:
        """更新部门"""
        return self.db_manager.update_department(dept_id, **kwargs)

    def delete_department(self, dept_id: str) -> bool:
        """删除部门"""
        return self.db_manager.delete_department(dept_id)

    def get_admin_viewable_departments(self, admin_role: str, allowed_depts: list = None) -> list:
        """
        获取管理员可查看的部门列表

        Args:
            admin_role: 管理员角色
            allowed_depts: 管理员的 allowed_depts 列表

        Returns:
            list: 部门列表
        """
        all_depts = self.get_departments()

        # 超级管理员可以看到所有部门
        if admin_role == 'admin':
            return all_depts

        # 部门管理员只能看到被授权的部门
        if admin_role == 'dept_admin' and allowed_depts:
            return [d for d in all_depts if d['dept_id'] in allowed_depts]

        return []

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

    # ==================== 提示音库管理 ====================

    def get_sound_library(self) -> list:
        """获取提示音库"""
        return self.db_manager.get_sound_files()

    def add_sound_to_library(self, name: str, path: str, is_default: bool = False) -> bool:
        """添加提示音到库"""
        return self.db_manager.add_sound_file(name, path, is_default) is not None

    def remove_sound_from_library(self, sound_id: str) -> bool:
        """从库中删除提示音"""
        return self.db_manager.delete_sound_file(sound_id)

    def set_as_default_sound(self, sound_id: str) -> bool:
        """设置为默认提示音"""
        return self.db_manager.set_default_sound(sound_id)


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
