"""
基于数据库的配置管理器
"""

import logging
import json
import shutil
import copy
from pathlib import Path
from typing import Dict, Any, Optional
from shared.database_manager import DatabaseManager
from shared.utils import get_app_dir


class DatabaseConfigManager:
    """基于数据库的配置管理器"""

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.logger = logging.getLogger(__name__)
        self.config_dir = get_app_dir() / "config"
        self.config_dir.mkdir(exist_ok=True)

        # 默认配置
        self.default_config = {
            "server": {"host": "0.0.0.0", "port": 8765, "max_clients": 50},
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000],
            },
            "monitor": {"texts": [], "match_modes": ["contains", "exact", "regex"]},
            "audio": {"enabled": True, "volume": 50, "notification_interval": 5},
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,  # 50MB
                "max_backup_count": 5,
            },
        }

        # 初始化默认配置
        self._init_default_configs()

    def _init_default_configs(self):
        """初始化默认配置到数据库"""
        try:
            # 检查是否已有配置
            existing_config = self.db_manager.load_config("main_config")

            if not existing_config:
                # 保存默认配置
                self.db_manager.save_config(
                    "main_config", self.default_config, "system", "主要系统配置"
                )
                self.logger.info("已初始化默认配置到数据库")

            # 初始化监控文字（如果数据库中没有）
            monitor_texts = self.db_manager.get_monitor_texts()
            if not monitor_texts:
                # 添加一些示例监控文字
                self.db_manager.add_monitor_text(
                    "错误", "contains", "admin_01", 10, "系统错误监控"
                )
                self.db_manager.add_monitor_text(
                    "异常", "contains", "admin_01", 9, "系统异常监控"
                )
                self.db_manager.add_monitor_text(
                    "警告", "contains", "admin_01", 8, "系统警告监控"
                )
                self.logger.info("已初始化默认监控文字")

        except Exception as e:
            self.logger.error(f"初始化默认配置失败: {e}")

    def load_config(self, config_name: str = "main_config") -> Dict[str, Any]:
        """从数据库加载配置"""
        try:
            config = self.db_manager.load_config(config_name)

            if config:
                # 合并监控文字到配置中
                monitor_texts = self.db_manager.get_monitor_texts(enabled_only=False)
                config["monitor"]["texts"] = [
                    {
                        "id": text["text_id"],
                        "text": text["text_content"],
                        "match_type": text["match_type"],
                        "enabled": text["is_enabled"],
                        "alert_sound": text["alert_sound"],
                        "priority": text["priority"],
                        "description": text["description"],
                    }
                    for text in monitor_texts
                ]

                self.logger.info(f"从数据库加载配置成功: {config_name}")
                return config
            else:
                self.logger.warning(f"配置 {config_name} 不存在，返回默认配置")
                return self.default_config.copy()

        except Exception as e:
            self.logger.error(f"从数据库加载配置失败: {e}")
            return self.default_config.copy()

    def save_config(
        self, config: Dict[str, Any], config_name: str = "main_config"
    ) -> bool:
        """保存配置到数据库"""
        try:
            # 验证配置
            if not self.validate_config(config):
                self.logger.error("配置验证失败，拒绝保存")
                return False

            # 分离监控文字配置 (使用深拷贝避免修改原始配置对象)
            config_copy = copy.deepcopy(config)
            monitor_texts = config_copy.get("monitor", {}).pop("texts", [])

            # 保存主配置
            success = self.db_manager.save_config(
                config_name, config_copy, "system", "主要系统配置"
            )

            if success:
                # 更新监控文字
                self._update_monitor_texts(monitor_texts)
                self.logger.info(f"配置保存到数据库成功: {config_name}")
                return True
            else:
                return False

        except Exception as e:
            self.logger.error(f"保存配置到数据库失败: {e}")
            return False

    def _update_monitor_texts(self, monitor_texts: list):
        """更新监控文字"""
        try:
            # 获取现有的监控文字
            existing_texts = {
                text["text_id"]: text
                for text in self.db_manager.get_monitor_texts(enabled_only=False)
            }

            # 处理新的监控文字列表
            current_ids = set()

            for text_config in monitor_texts:
                text_id = text_config.get("id")

                if text_id and text_id in existing_texts:
                    # 更新现有文字
                    current_ids.add(text_id)
                    self.db_manager.update_monitor_text(
                        text_id,
                        text_content=text_config.get("text"),
                        match_type=text_config.get("match_type"),
                        is_enabled=text_config.get("enabled"),
                        priority=text_config.get("priority"),
                        description=text_config.get("description"),
                        alert_sound=text_config.get("alert_sound")
                    )
                else:
                    # 添加新文字
                    new_id = self.db_manager.add_monitor_text(
                        text_config.get("text", ""),
                        text_config.get("match_type", "contains"),
                        "config_update",
                        text_config.get("priority", 0),
                        text_config.get("description", ""),
                        text_config.get("alert_sound")
                    )
                    if new_id:
                        current_ids.add(new_id)

            # 谨慎删除：只有当传入的列表明确包含现有ID时，才删除不再存在的文字
            # 这可以防止在添加新文字时意外清空整个列表
            has_existing_ids = any(
                text_config.get("id") and text_config.get("id") in existing_texts
                for text_config in monitor_texts
            )
            
            if has_existing_ids:
                for text_id in existing_texts:
                    if text_id not in current_ids:
                        self.db_manager.remove_monitor_text(text_id)

        except Exception as e:
            self.logger.error(f"更新监控文字失败: {e}")

    def validate_config(self, config: Dict[str, Any]) -> bool:
        """验证配置文件格式"""
        try:
            # 检查必需的顶级键
            required_keys = ["server", "client", "monitor", "audio", "logging"]
            for key in required_keys:
                if key not in config:
                    self.logger.error(f"配置文件缺少必需的键: {key}")
                    return False

            # 验证服务器配置
            server_config = config["server"]
            if not isinstance(server_config.get("port"), int) or not (
                1 <= server_config["port"] <= 65535
            ):
                self.logger.error("服务器端口配置无效")
                return False

            # 验证客户端配置
            client_config = config["client"]
            scan_interval = client_config.get("scan_interval", 3)
            if not isinstance(scan_interval, int) or not (1 <= scan_interval <= 10):
                self.logger.error("扫描间隔配置无效")
                return False

            # 验证音频配置
            audio_config = config["audio"]
            volume = audio_config.get("volume", 50)
            if not isinstance(volume, int) or not (0 <= volume <= 100):
                self.logger.error("音量配置无效")
                return False

            return True

        except (KeyError, TypeError) as e:
            self.logger.error(f"配置验证失败: {e}")
            return False

    def add_monitor_text(
        self,
        text: str,
        match_type: str = "contains",
        priority: int = 0,
        description: str = None,
        alert_sound: str = None,
    ) -> bool:
        """添加监控文字"""
        try:
            text_id = self.db_manager.add_monitor_text(
                text, match_type, "manual_add", priority, description, alert_sound
            )
            if text_id:
                self.logger.info(f"添加监控文字成功: {text} ({match_type})")
                return True
            return False
        except Exception as e:
            self.logger.error(f"添加监控文字失败: {e}")
            return False

    def remove_monitor_text(self, text_id: str) -> bool:
        """删除监控文字"""
        try:
            success = self.db_manager.remove_monitor_text(text_id)
            if success:
                self.logger.info(f"删除监控文字成功: {text_id}")
            return success
        except Exception as e:
            self.logger.error(f"删除监控文字失败: {e}")
            return False

    def update_monitor_text(self, text_id: str, **kwargs) -> bool:
        """更新监控文字"""
        try:
            success = self.db_manager.update_monitor_text(text_id, **kwargs)
            if success:
                self.logger.info(f"更新监控文字成功: {text_id}")
            return success
        except Exception as e:
            self.logger.error(f"更新监控文字失败: {e}")
            return False

    def get_monitor_texts(self, enabled_only: bool = True) -> list:
        """获取监控文字列表"""
        try:
            return self.db_manager.get_monitor_texts(enabled_only)
        except Exception as e:
            self.logger.error(f"获取监控文字失败: {e}")
            return []

    def get_server_config(self) -> Dict[str, Any]:
        """获取服务器配置"""
        config = self.load_config()
        return config.get("server", self.default_config["server"])

    def get_client_config(self) -> Dict[str, Any]:
        """获取客户端配置"""
        config = self.load_config()
        return config.get("client", self.default_config["client"])

    def get_audio_config(self) -> Dict[str, Any]:
        """获取音频配置"""
        config = self.load_config()
        return config.get("audio", self.default_config["audio"])

    def update_server_config(self, server_config: Dict[str, Any]) -> bool:
        """更新服务器配置"""
        try:
            config = self.load_config()
            config["server"].update(server_config)
            return self.save_config(config)
        except Exception as e:
            self.logger.error(f"更新服务器配置失败: {e}")
            return False

    def update_client_config(self, client_config: Dict[str, Any]) -> bool:
        """更新客户端配置"""
        try:
            config = self.load_config()
            config["client"].update(client_config)
            return self.save_config(config)
        except Exception as e:
            self.logger.error(f"更新客户端配置失败: {e}")
            return False

    def update_audio_config(self, audio_config: Dict[str, Any]) -> bool:
        """更新音频配置"""
        try:
            config = self.load_config()
            config["audio"].update(audio_config)
            return self.save_config(config)
        except Exception as e:
            self.logger.error(f"更新音频配置失败: {e}")
            return False

    # ==================== 用户本地配置接口 (文件存储) ====================

    def get_user_config_path(self) -> Path:
        """获取用户本地配置文件路径"""
        return self.config_dir / "user.json"

    def load_user_config(self) -> Dict[str, Any]:
        """加载用户本地配置 (如记住密码)"""
        user_config_file = self.get_user_config_path()

        if not user_config_file.exists():
            return {}

        try:
            with open(user_config_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            self.logger.error(f"加载用户本地配置失败: {e}")
            return {}

    def save_user_config(self, config: Dict[str, Any]) -> bool:
        """保存用户本地配置"""
        user_config_file = self.get_user_config_path()
        try:
            # 创建备份
            if user_config_file.exists():
                backup_file = user_config_file.with_suffix(".json.bak")
                shutil.copy2(user_config_file, backup_file)

            with open(user_config_file, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            self.logger.error(f"保存用户本地配置失败: {e}")
            return False
