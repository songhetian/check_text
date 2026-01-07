"""
安全用户身份管理器
提供安全的用户身份验证和管理功能
"""

import json
import os
import logging
from typing import Optional, Dict, Any
from pathlib import Path
import threading
import time

from shared.config import ConfigManager
from shared.auth_utils import verify_password


class SecureIdentityManager:
    """安全的用户身份管理器"""

    def __init__(self, config_manager: ConfigManager = None):
        self.config_manager = config_manager or ConfigManager()
        self.logger = logging.getLogger(__name__)

        # 用户状态
        self._current_user: Optional[Dict[str, Any]] = None
        self._session_token: Optional[str] = None
        self._session_expiry: Optional[float] = None

        # 登录限制
        self.max_login_attempts = 5
        self.lockout_duration = 300  # 5分钟
        self.failed_attempts = {}  # {username: (timestamp, count)}

        # 线程锁
        self._lock = threading.Lock()

    def authenticate_user(
        self, username: str, password: str, server_verification_func=None
    ) -> bool:
        """
        验证用户身份

        Args:
            username: 用户名
            password: 密码
            server_verification_func: 服务器验证函数

        Returns:
            验证是否成功
        """
        with self._lock:
            # 基本验证
            if not username or not password:
                self.logger.warning("登录失败：用户名或密码为空")
                return False

            username = username.strip()
            if not username:
                self.logger.warning("登录失败：用户名无效")
                return False

            # 检查账户是否被锁定
            if self._is_account_locked(username):
                self.logger.warning(f"账户 {username} 已被锁定")
                return False

            # 验证凭据
            is_valid = False
            error_msg = ""

            if server_verification_func:
                # 通过服务器验证
                try:
                    user_info = server_verification_func(username, password)
                    if (
                        user_info
                        and isinstance(user_info, dict)
                        and "error" not in user_info
                    ):
                        is_valid = True
                        self._current_user = user_info
                    else:
                        error_msg = (
                            user_info.get("error", "验证失败")
                            if isinstance(user_info, dict)
                            else "验证失败"
                        )
                except Exception as e:
                    self.logger.error(f"服务器验证失败: {e}")
                    error_msg = str(e)
            else:
                # 本地验证（备用方案）
                is_valid, error_msg = self._verify_local_credentials(username, password)
                if is_valid:
                    self._current_user = {"user_name": username, "role": "user"}

            if is_valid:
                # 验证成功，清除失败记录
                if username in self.failed_attempts:
                    del self.failed_attempts[username]

                # 生成会话令牌
                self._generate_session_token(username)

                # 更新最后登录时间
                self._update_last_login(username)

                self.logger.info(f"用户 {username} 登录成功")
                return True
            else:
                # 验证失败，记录失败尝试
                self._record_failed_attempt(username)
                self.logger.warning(f"用户 {username} 登录失败: {error_msg}")
                return False

    def _verify_local_credentials(
        self, username: str, password: str
    ) -> tuple[bool, str]:
        """验证本地保存的凭据"""
        try:
            # 从配置文件加载用户数据
            user_data = self._load_local_users()

            if username not in user_data:
                return False, "用户不存在"

            stored_hash = user_data[username]

            if verify_password(password, stored_hash):
                return True, ""
            else:
                return False, "密码错误"

        except Exception as e:
            self.logger.error(f"本地验证失败: {e}")
            return False, str(e)

    def _load_local_users(self) -> Dict[str, str]:
        """加载本地用户数据"""
        try:
            config = self.config_manager.load_user_config()
            return config.get("users", {})
        except Exception:
            return {}

    def _is_account_locked(self, username: str) -> bool:
        """检查账户是否被锁定"""
        if username not in self.failed_attempts:
            return False

        timestamp, count = self.failed_attempts[username]

        # 检查是否超过锁定时间
        if time.time() - timestamp > self.lockout_duration:
            del self.failed_attempts[username]
            return False

        # 检查失败次数
        return count >= self.max_login_attempts

    def _record_failed_attempt(self, username: str):
        """记录失败的登录尝试"""
        current_time = time.time()

        if username in self.failed_attempts:
            timestamp, count = self.failed_attempts[username]
            # 如果超过锁定时间，重置计数
            if current_time - timestamp > self.lockout_duration:
                count = 0

            self.failed_attempts[username] = (current_time, count + 1)
        else:
            self.failed_attempts[username] = (current_time, 1)

    def _generate_session_token(self, username: str):
        """生成会话令牌"""
        import uuid
        import time
        from shared.utils import generate_id

        self._session_token = generate_id()
        # 会话有效期：24小时
        self._session_expiry = time.time() + (24 * 3600)

        # 保存会话信息到配置
        config = self.config_manager.load_user_config()
        config["current_session"] = {
            "token": self._session_token,
            "username": username,
            "expiry": self._session_expiry,
        }
        self.config_manager.save_user_config(config)

    def _update_last_login(self, username: str):
        """更新最后登录时间"""
        try:
            config = self.config_manager.load_user_config()
            config["last_login"] = time.time()
            config["last_user"] = username
            self.config_manager.save_user_config(config)
        except Exception as e:
            self.logger.error(f"更新最后登录时间失败: {e}")

    def is_authenticated(self) -> bool:
        """检查用户是否已认证"""
        if not self._session_token:
            # 尝试从配置恢复会话
            self._restore_session()

        if not self._session_token or not self._session_expiry:
            return False

        # 检查会话是否过期
        if time.time() > self._session_expiry:
            self.logout()
            return False

        return True

    def _restore_session(self):
        """从配置恢复会话"""
        try:
            config = self.config_manager.load_user_config()
            session_data = config.get("current_session", {})

            if not session_data:
                return

            token = session_data.get("token")
            expiry = session_data.get("expiry")
            username = session_data.get("username")

            if token and expiry and username:
                if time.time() <= expiry:
                    self._session_token = token
                    self._session_expiry = expiry
                    # 重新加载用户信息
                    self._current_user = {"user_name": username}
                else:
                    # 会话已过期，清理配置
                    del config["current_session"]
                    self.config_manager.save_user_config(config)
        except Exception as e:
            self.logger.error(f"恢复会话失败: {e}")

    def get_current_user(self) -> Optional[Dict[str, Any]]:
        """获取当前用户信息"""
        if not self.is_authenticated():
            return None
        return self._current_user

    def get_username(self) -> Optional[str]:
        """获取当前用户名"""
        user = self.get_current_user()
        return user.get("user_name") if user else None

    def logout(self):
        """登出用户"""
        with self._lock:
            # 清除会话信息
            self._session_token = None
            self._session_expiry = None
            self._current_user = None

            # 从配置中清除会话
            config = self.config_manager.load_user_config()
            if "current_session" in config:
                del config["current_session"]
            self.config_manager.save_user_config(config)

            self.logger.info("用户已登出")

    def change_password(
        self,
        username: str,
        old_password: str,
        new_password: str,
        server_change_func=None,
    ) -> bool:
        """
        修改密码

        Args:
            username: 用户名
            old_password: 旧密码
            new_password: 新密码
            server_change_func: 服务器修改密码函数

        Returns:
            是否成功
        """
        # 验证旧密码
        if not self.authenticate_user(username, old_password):
            self.logger.warning(f"修改密码失败：旧密码验证失败 - {username}")
            return False

        # 密码强度验证
        if not self._validate_password_strength(new_password):
            self.logger.warning(f"修改密码失败：密码强度不足 - {username}")
            return False

        success = False
        if server_change_func:
            # 通过服务器修改
            try:
                success = server_change_func(username, old_password, new_password)
            except Exception as e:
                self.logger.error(f"服务器修改密码失败: {e}")
                return False
        else:
            # 本地修改（备用方案）
            success = self._update_local_password(username, new_password)

        if success:
            self.logger.info(f"用户 {username} 密码修改成功")
            return True
        else:
            self.logger.warning(f"用户 {username} 密码修改失败")
            return False

    def _validate_password_strength(self, password: str) -> bool:
        """验证密码强度"""
        if len(password) < 6:
            return False

        # 检查是否包含字母和数字
        has_letter = any(c.isalpha() for c in password)
        has_digit = any(c.isdigit() for c in password)

        return has_letter and has_digit

    def _update_local_password(self, username: str, new_password: str) -> bool:
        """更新本地密码"""
        try:
            import json
            from shared.auth_utils import hash_password

            # 加载现有用户数据
            config = self.config_manager.load_user_config()
            users = config.get("users", {})

            # 更新密码哈希
            users[username] = hash_password(new_password)
            config["users"] = users

            # 保存配置
            self.config_manager.save_user_config(config)
            return True

        except Exception as e:
            self.logger.error(f"更新本地密码失败: {e}")
            return False

    def get_login_status(self) -> Dict[str, Any]:
        """获取登录状态信息"""
        is_auth = self.is_authenticated()
        username = self.get_username()

        return {
            "is_authenticated": is_auth,
            "username": username,
            "session_valid": is_auth,
            "session_expiry": self._session_expiry if is_auth else None,
            "login_attempts_remaining": (
                max(
                    0,
                    self.max_login_attempts
                    - self.failed_attempts.get(username, (0, 0))[1],
                )
                if username in self.failed_attempts
                else self.max_login_attempts
            ),
        }

    def clear_failed_attempts(self, username: str = None):
        """清除失败尝试记录"""
        if username:
            if username in self.failed_attempts:
                del self.failed_attempts[username]
        else:
            self.failed_attempts.clear()


# 单例模式的全局身份管理器
class GlobalIdentityManager:
    """全局身份管理器（单例模式）"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._manager = SecureIdentityManager()
        return cls._instance

    def __getattr__(self, name):
        """代理到内部管理器"""
        return getattr(self._manager, name)


# 便捷函数
def get_identity_manager() -> SecureIdentityManager:
    """获取全局身份管理器实例"""
    return GlobalIdentityManager()


def is_user_authenticated() -> bool:
    """检查用户是否已认证"""
    return get_identity_manager().is_authenticated()


def get_current_username() -> Optional[str]:
    """获取当前用户名"""
    return get_identity_manager().get_username()


def logout_current_user():
    """登出当前用户"""
    get_identity_manager().logout()


def get_login_status() -> Dict[str, Any]:
    """获取登录状态"""
    return get_identity_manager().get_login_status()
