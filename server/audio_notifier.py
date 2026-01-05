"""
音频通知模块
"""

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, Optional
import os
import sys
from shared.utils import get_resource_path


class AudioNotifier:
    """音频通知器"""

    def __init__(self, config: Optional[Dict] = None):
        self.logger = logging.getLogger(__name__)

        # 默认配置
        self.config = config or {
            "enabled": True,
            "volume": 50,
            "notification_interval": 5,
        }

        self.enabled = self.config.get("enabled", True)
        self.volume = self.config.get("volume", 50)
        self.notification_interval = self.config.get("notification_interval", 5)

        # 通知历史记录（用于防止重复通知）
        self.last_notifications: Dict[str, datetime] = {}

        # 音频系统初始化
        self.audio_system = self._detect_audio_system()
        self.logger.info(f"音频系统: {self.audio_system}")

    def _detect_audio_system(self) -> str:
        """检测可用的音频系统"""
        try:
            # 尝试导入pygame
            import pygame

            pygame.mixer.init()
            return "pygame"
        except ImportError:
            pass

        try:
            # 尝试导入playsound
            import playsound

            return "playsound"
        except ImportError:
            pass

        # 使用系统默认音频
        if sys.platform.startswith("win"):
            return "windows"
        elif sys.platform.startswith("darwin"):
            return "macos"
        elif sys.platform.startswith("linux"):
            return "linux"
        else:
            return "none"

    def play_notification(self, sound_type: str = "default") -> bool:
        """播放通知音频"""
        if not self.enabled:
            self.logger.debug("音频通知已禁用")
            return False

        # 检查通知间隔
        if not self._can_play_notification(sound_type):
            self.logger.debug(f"通知间隔限制，跳过音频: {sound_type}")
            return False

        # 记录通知时间
        self.last_notifications[sound_type] = datetime.now()

        # 在后台线程播放音频
        threading.Thread(
            target=self._play_audio_async, args=(sound_type,), daemon=True
        ).start()

        return True

    def _can_play_notification(self, sound_type: str) -> bool:
        """检查是否可以播放通知"""
        if sound_type not in self.last_notifications:
            return True

        last_time = self.last_notifications[sound_type]
        time_diff = datetime.now() - last_time
        return time_diff.total_seconds() >= self.notification_interval

    def _play_audio_async(self, sound_type: str):
        """异步播放音频"""
        try:
            if self.audio_system == "pygame":
                self._play_with_pygame(sound_type)
            elif self.audio_system == "playsound":
                self._play_with_playsound(sound_type)
            elif self.audio_system == "windows":
                self._play_with_windows(sound_type)
            elif self.audio_system == "macos":
                self._play_with_macos(sound_type)
            elif self.audio_system == "linux":
                self._play_with_linux(sound_type)
            else:
                self.logger.warning("没有可用的音频系统")

        except Exception as e:
            self.logger.error(f"播放音频失败: {e}")

    def _play_with_pygame(self, sound_type: str):
        """使用pygame播放音频"""
        try:
            import pygame

            sound_file = self._get_sound_file(sound_type)
            if sound_file and os.path.exists(sound_file):
                sound = pygame.mixer.Sound(sound_file)
                # 设置音量 (0.0 - 1.0)
                sound.set_volume(self.volume / 100.0)
                sound.play()

                # 等待播放完成
                while pygame.mixer.get_busy():
                    time.sleep(0.1)
            else:
                # 使用系统默认声音
                self._play_system_beep()

        except Exception as e:
            self.logger.error(f"pygame播放失败: {e}")
            self._play_system_beep()

    def _play_with_playsound(self, sound_type: str):
        """使用playsound播放音频"""
        try:
            import playsound

            sound_file = self._get_sound_file(sound_type)
            if sound_file and os.path.exists(sound_file):
                playsound.playsound(sound_file, block=False)
            else:
                self._play_system_beep()

        except Exception as e:
            self.logger.error(f"playsound播放失败: {e}")
            self._play_system_beep()

    def _play_with_windows(self, sound_type: str):
        """在Windows系统播放音频"""
        try:
            import winsound

            sound_file = self._get_sound_file(sound_type)
            if sound_file and os.path.exists(sound_file):
                winsound.PlaySound(
                    sound_file, winsound.SND_FILENAME | winsound.SND_ASYNC
                )
            else:
                # 播放系统提示音
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

        except Exception as e:
            self.logger.error(f"Windows音频播放失败: {e}")

    def _play_with_macos(self, sound_type: str):
        """在macOS系统播放音频"""
        try:
            sound_file = self._get_sound_file(sound_type)
            if sound_file and os.path.exists(sound_file):
                os.system(f"afplay '{sound_file}' &")
            else:
                # 播放系统提示音
                os.system("osascript -e 'beep'")

        except Exception as e:
            self.logger.error(f"macOS音频播放失败: {e}")

    def _play_with_linux(self, sound_type: str):
        """在Linux系统播放音频"""
        try:
            sound_file = self._get_sound_file(sound_type)
            if sound_file and os.path.exists(sound_file):
                # 尝试使用aplay或paplay
                if os.system("which aplay > /dev/null 2>&1") == 0:
                    os.system(f"aplay '{sound_file}' &")
                elif os.system("which paplay > /dev/null 2>&1") == 0:
                    os.system(f"paplay '{sound_file}' &")
                else:
                    self._play_system_beep()
            else:
                self._play_system_beep()

        except Exception as e:
            self.logger.error(f"Linux音频播放失败: {e}")

    def _play_system_beep(self):
        """播放系统提示音"""
        try:
            if sys.platform.startswith("win"):
                import winsound

                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            else:
                # Unix系统使用bell字符
                print("\a", end="", flush=True)
        except Exception as e:
            self.logger.error(f"系统提示音播放失败: {e}")

    def _get_default_sound(self) -> str:
        """获取默认提示音路径"""
        return get_resource_path("sounds/notification.wav")

    def _get_sound_file(self, sound_type: str) -> Optional[str]:
        """获取音频文件路径"""
        # 如果 sound_type 是 None 或空，返回默认
        if not sound_type:
            return self._get_default_sound()

        # 1. 检查是否是绝对路径且存在
        if os.path.isabs(sound_type) and os.path.exists(sound_type):
            return sound_type

        # 2. 检查是否是服务器中心资源库中的文件名 (不带路径分隔符)
        if "/" not in sound_type and "\\" not in sound_type:
            asset_path = os.path.join("server", "assets", "sounds", sound_type)
            if os.path.exists(asset_path):
                return os.path.abspath(asset_path)

        # 3. 如果是已存在的相对路径且是音频后缀
        if os.path.exists(sound_type) and (sound_type.lower().endswith(('.wav', '.mp3'))):
            return os.path.abspath(sound_type)

        sound_files = {
            "default": get_resource_path("sounds/notification.wav"),
            "match": get_resource_path("sounds/match.wav"),
            "error": get_resource_path("sounds/error.wav"),
            "connect": get_resource_path("sounds/connect.wav"),
            "disconnect": get_resource_path("sounds/disconnect.wav"),
        }

        sound_file = sound_files.get(sound_type)

        if not sound_file:
            # 如果没找到，尝试从数据库获取默认提示音
            try:
                # 注意：这里需要能访问数据库，或者在初始化时传入默认路径
                # 简单处理：如果 sound_type 是 default，或者找不到，先看配置里的默认
                pass
            except:
                pass

            sound_file = sound_files.get("default")

        # 检查文件是否存在
        if os.path.exists(sound_file):
            return sound_file

        # 尝试在不同目录查找
        possible_paths = [
            sound_file,
            f"assets/{sound_file}",
            f"resources/{sound_file}",
            os.path.join(os.path.dirname(__file__), "..", sound_file),
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return path

        return None

    def set_volume(self, volume: int):
        """设置音量 (0-100)"""
        if 0 <= volume <= 100:
            self.volume = volume
            self.config["volume"] = volume
            self.logger.info(f"音量设置为: {volume}%")
        else:
            self.logger.warning(f"无效的音量值: {volume}")

    def set_notification_interval(self, interval: int):
        """设置通知间隔（秒）"""
        if interval >= 0:
            self.notification_interval = interval
            self.config["notification_interval"] = interval
            self.logger.info(f"通知间隔设置为: {interval}秒")
        else:
            self.logger.warning(f"无效的通知间隔: {interval}")

    def set_enabled(self, enabled: bool):
        """启用或禁用音频通知"""
        self.enabled = enabled
        self.config["enabled"] = enabled
        status = "启用" if enabled else "禁用"
        self.logger.info(f"音频通知已{status}")

    def is_muted(self) -> bool:
        """检查是否静音"""
        return not self.enabled

    def mute(self):
        """静音"""
        self.set_enabled(False)

    def unmute(self):
        """取消静音"""
        self.set_enabled(True)

    def test_audio(self, sound_type: str = "default") -> bool:
        """测试音频播放"""
        self.logger.info(f"测试音频播放: {sound_type}")

        # 临时忽略间隔限制
        original_interval = self.notification_interval
        self.notification_interval = 0

        result = self.play_notification(sound_type)

        # 恢复间隔设置
        self.notification_interval = original_interval

        return result

    def get_config(self) -> Dict:
        """获取当前配置"""
        return self.config.copy()

    def update_config(self, config: Dict):
        """更新配置"""
        if "enabled" in config:
            self.set_enabled(config["enabled"])
        if "volume" in config:
            self.set_volume(config["volume"])
        if "notification_interval" in config:
            self.set_notification_interval(config["notification_interval"])
