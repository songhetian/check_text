"""
配置管理模块
"""

import json
import os
import logging
import shutil
from typing import Dict, Any, Optional
from pathlib import Path
from shared.utils import RetryHelper, get_resource_path, get_app_dir


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_dir: str = "config"):
        self.config_dir = get_app_dir() / config_dir
        self.config_dir.mkdir(exist_ok=True)
        self.logger = logging.getLogger(__name__)

        # 默认配置
        self.default_config = {
            "server": {"host": "0.0.0.0", "port": 8765, "max_clients": 200},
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

    def load_config(self, config_name: str = "main") -> Dict[str, Any]:
        """加载配置文件，带错误恢复机制"""
        config_file = self.config_dir / f"{config_name}.json"

        if not config_file.exists():
            self.logger.info(f"配置文件 {config_file} 不存在，使用默认配置")
            # 尝试创建默认配置文件
            try:
                self.save_config(self.default_config, config_name)
            except Exception as e:
                self.logger.warning(f"无法创建默认配置文件: {e}")
            return self.default_config.copy()

        # 尝试多种恢复策略
        for attempt in range(3):
            try:
                with open(config_file, "r", encoding="utf-8") as f:
                    config = json.load(f)

                # 验证配置
                if self.validate_and_fix_config(config):
                    self.logger.info(f"成功加载配置文件: {config_file}")
                    return config
                else:
                    self.logger.warning("配置文件验证失败，尝试恢复")
                    # 尝试从备份恢复
                    if self._restore_from_backup(config_file):
                        continue
                    else:
                        break

            except json.JSONDecodeError as e:
                self.logger.error(f"配置文件JSON格式错误 (尝试 {attempt + 1}/3): {e}")
                # 尝试从备份恢复
                if self._restore_from_backup(config_file):
                    continue
                elif attempt == 2:  # 最后一次尝试
                    self.logger.error("所有恢复尝试失败，使用默认配置")
                    break

            except (IOError, OSError, PermissionError) as e:
                self.logger.error(f"读取配置文件失败 (尝试 {attempt + 1}/3): {e}")
                if attempt < 2:
                    # 等待一段时间后重试
                    import time

                    time.sleep(
                        RetryHelper.exponential_backoff(
                            attempt, base_delay=0.5, max_delay=2.0
                        )
                    )
                else:
                    self.logger.error("无法读取配置文件，使用默认配置")
                    break

            except Exception as e:
                self.logger.error(f"加载配置文件时发生未知错误: {e}")
                break

        # 如果所有尝试都失败，返回默认配置
        self.logger.info("使用默认配置")
        return self.default_config.copy()

    def save_config(self, config: Dict[str, Any], config_name: str = "main") -> bool:
        """保存配置文件，带错误恢复机制"""
        config_file = self.config_dir / f"{config_name}.json"

        # 验证配置
        if not self.validate_and_fix_config(config):
            self.logger.error("配置验证失败，拒绝保存")
            return False

        # 尝试多种保存策略
        for attempt in range(3):
            try:
                # 创建备份
                backup_created = False
                if config_file.exists():
                    backup_created = self._create_backup(config_file)

                # 原子写入：先写入临时文件，然后重命名
                temp_file = config_file.with_suffix(".json.tmp")

                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)

                # 原子重命名
                if config_file.exists():
                    config_file.unlink()
                temp_file.rename(config_file)

                self.logger.info(f"配置文件保存成功: {config_file}")
                return True

            except (IOError, OSError, PermissionError) as e:
                self.logger.error(f"保存配置文件失败 (尝试 {attempt + 1}/3): {e}")

                # 清理临时文件
                temp_file = config_file.with_suffix(".json.tmp")
                if temp_file.exists():
                    try:
                        temp_file.unlink()
                    except Exception:
                        pass

                if attempt < 2:
                    # 等待后重试
                    import time

                    time.sleep(
                        RetryHelper.exponential_backoff(
                            attempt, base_delay=0.5, max_delay=2.0
                        )
                    )
                else:
                    # 尝试保存到备用位置
                    return self._save_to_fallback_location(config, config_name)

            except Exception as e:
                self.logger.error(f"保存配置文件时发生未知错误: {e}")
                break

        return False

    def _create_backup(self, config_file: Path) -> bool:
        """创建配置文件备份"""
        try:
            backup_file = config_file.with_suffix(".json.bak")
            shutil.copy2(config_file, backup_file)
            self.logger.debug(f"创建备份文件: {backup_file}")
            return True
        except Exception as e:
            self.logger.warning(f"创建备份文件失败: {e}")
            return False

    def _restore_from_backup(self, config_file: Path) -> bool:
        """从备份恢复配置文件"""
        backup_file = config_file.with_suffix(".json.bak")
        if backup_file.exists():
            try:
                shutil.copy2(backup_file, config_file)
                self.logger.info(f"从备份恢复配置文件: {backup_file}")
                return True
            except Exception as e:
                self.logger.error(f"从备份恢复失败: {e}")
        return False

    def _save_to_fallback_location(
        self, config: Dict[str, Any], config_name: str
    ) -> bool:
        """保存到备用位置"""
        try:
            # 尝试保存到用户临时目录
            import tempfile

            temp_dir = Path(tempfile.gettempdir()) / "screen_monitor_config"
            temp_dir.mkdir(exist_ok=True)

            fallback_file = temp_dir / f"{config_name}.json"
            with open(fallback_file, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2, ensure_ascii=False)

            self.logger.warning(f"配置已保存到备用位置: {fallback_file}")
            return True

        except Exception as e:
            self.logger.error(f"保存到备用位置也失败: {e}")
            return False

    def validate_config(self, config: Dict[str, Any]) -> bool:
        """验证配置文件格式，严格验证不自动修复"""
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

    def validate_and_fix_config(self, config: Dict[str, Any]) -> bool:
        """验证配置文件格式，带错误恢复和自动修复"""
        try:
            # 检查必需的顶级键
            required_keys = ["server", "client", "monitor", "audio", "logging"]
            for key in required_keys:
                if key not in config:
                    self.logger.error(f"配置文件缺少必需的键: {key}")
                    # 尝试自动修复：添加默认值
                    if key in self.default_config:
                        config[key] = self.default_config[key].copy()
                        self.logger.info(f"自动添加缺失的配置键: {key}")
                    else:
                        return False

            # 验证并修复服务器配置
            server_config = config["server"]
            if not isinstance(server_config.get("port"), int) or not (
                1 <= server_config["port"] <= 65535
            ):
                self.logger.warning("服务器端口配置无效，使用默认值")
                server_config["port"] = self.default_config["server"]["port"]

            # 验证并修复客户端配置
            client_config = config["client"]
            scan_interval = client_config.get("scan_interval", 3)
            if not isinstance(scan_interval, int) or not (1 <= scan_interval <= 10):
                self.logger.warning("扫描间隔配置无效，使用默认值")
                client_config["scan_interval"] = self.default_config["client"][
                    "scan_interval"
                ]

            # 验证并修复音频配置
            audio_config = config["audio"]
            volume = audio_config.get("volume", 50)
            if not isinstance(volume, int) or not (0 <= volume <= 100):
                self.logger.warning("音量配置无效，使用默认值")
                audio_config["volume"] = self.default_config["audio"]["volume"]

            return True

        except (KeyError, TypeError) as e:
            self.logger.error(f"配置验证失败: {e}")
            return False

    def get_user_config_path(self) -> Path:
        """获取用户配置文件路径"""
        return self.config_dir / "user.json"

    def load_user_config(self) -> Dict[str, Any]:
        """加载用户配置，带错误恢复"""
        user_config_file = self.get_user_config_path()

        if not user_config_file.exists():
            return {}

        for attempt in range(2):
            try:
                with open(user_config_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                self.logger.error(f"加载用户配置失败 (尝试 {attempt + 1}/2): {e}")
                if attempt == 0:
                    # 尝试从备份恢复
                    if self._restore_from_backup(user_config_file):
                        continue
                break
            except Exception as e:
                self.logger.error(f"加载用户配置时发生未知错误: {e}")
                break

        return {}

    def save_user_config(self, config: Dict[str, Any]) -> bool:
        """保存用户配置，带错误恢复"""
        user_config_file = self.get_user_config_path()

        for attempt in range(2):
            try:
                # 创建备份
                if user_config_file.exists():
                    self._create_backup(user_config_file)

                with open(user_config_file, "w", encoding="utf-8") as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)
                return True

            except (IOError, OSError, PermissionError) as e:
                self.logger.error(f"保存用户配置失败 (尝试 {attempt + 1}/2): {e}")
                if attempt == 0:
                    import time

                    time.sleep(0.5)

            except Exception as e:
                self.logger.error(f"保存用户配置时发生未知错误: {e}")
                break

        return False
