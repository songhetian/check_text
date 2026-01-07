"""
安全登录管理器
使用CustomTkinter的现代化登录界面，加强验证安全
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Optional, Callable, Tuple
import customtkinter as ctk
from shared.config import ConfigManager
from shared.auth_utils import hash_password, verify_password


class LoginValidator:
    """登录验证器"""

    def __init__(self, config_manager: ConfigManager):
        self.config_manager = config_manager
        self.max_login_attempts = 5
        self.lockout_duration = 300  # 5分钟锁定时间
        self.failed_attempts = {}  # 存储失败尝试 {username: [timestamp, count]}

    def validate_credentials(self, username: str, password: str) -> Tuple[bool, str]:
        """
        验证用户凭据

        Args:
            username: 用户名
            password: 密码

        Returns:
            (是否成功, 错误信息)
        """
        # 基本验证
        if not username or not password:
            return False, "用户名和密码不能为空"

        if len(username.strip()) == 0 or len(password) == 0:
            return False, "用户名和密码不能为空"

        # 检查是否被锁定
        if self._is_user_locked(username):
            return False, "账户已被锁定，请稍后再试"

        # 从配置文件加载用户数据（实际应用中应从服务器验证）
        user_data = self._load_user_data()

        if username not in user_data:
            self._record_failed_attempt(username)
            return False, "用户名或密码错误"

        stored_hash = user_data[username]

        if verify_password(password, stored_hash):
            # 验证成功，清除失败记录
            if username in self.failed_attempts:
                del self.failed_attempts[username]
            return True, ""
        else:
            self._record_failed_attempt(username)
            return False, "用户名或密码错误"

    def _load_user_data(self) -> dict:
        """从配置文件加载用户数据"""
        try:
            config = self.config_manager.load_user_config()
            return config.get("users", {})
        except Exception:
            # 如果配置文件不存在或损坏，返回空字典
            return {}

    def _is_user_locked(self, username: str) -> bool:
        """检查用户是否被锁定"""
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


class SecureLoginDialog:
    """安全登录对话框"""

    def __init__(self, parent: ctk.CTk = None, title: str = "登录"):
        self.parent = parent
        self.result = None
        self.validator = LoginValidator(ConfigManager())

        # 创建顶层窗口
        self.dialog = ctk.CTkToplevel(parent) if parent else ctk.CTk()
        self.dialog.title(title)
        self.dialog.geometry("400x500")
        self.dialog.resizable(False, False)

        # 设置为模态对话框
        if parent:
            self.dialog.transient(parent)
            self.dialog.grab_set()

        # 居中显示
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() // 2) - (400 // 2)
        y = (self.dialog.winfo_screenheight() // 2) - (500 // 2)
        self.dialog.geometry(f"+{x}+{y}")

        self._create_widgets()
        self._load_saved_credentials()

    def _create_widgets(self):
        """创建界面组件"""
        # 主框架
        main_frame = ctk.CTkFrame(self.dialog, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=30, pady=30)

        # 标题
        title_label = ctk.CTkLabel(
            main_frame,
            text="欢迎使用\n屏幕监控系统",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title_label.pack(pady=(0, 30))

        # 用户名输入
        username_label = ctk.CTkLabel(
            main_frame, text="用户名", font=ctk.CTkFont(size=14)
        )
        username_label.pack(anchor="w", pady=(0, 5))

        self.username_entry = ctk.CTkEntry(
            main_frame,
            placeholder_text="请输入用户名",
            font=ctk.CTkFont(size=14),
            height=40,
        )
        self.username_entry.pack(fill="x", pady=(0, 20))
        self.username_entry.bind("<Return>", lambda e: self.password_entry.focus())

        # 密码输入
        password_label = ctk.CTkLabel(
            main_frame, text="密码", font=ctk.CTkFont(size=14)
        )
        password_label.pack(anchor="w", pady=(0, 5))

        self.password_entry = ctk.CTkEntry(
            main_frame,
            placeholder_text="请输入密码",
            font=ctk.CTkFont(size=14),
            height=40,
            show="*",
        )
        self.password_entry.pack(fill="x", pady=(0, 5))
        self.password_entry.bind("<Return>", lambda e: self._on_login())

        # 显示/隐藏密码复选框
        self.show_password_var = ctk.BooleanVar()
        self.show_password_checkbox = ctk.CTkCheckBox(
            main_frame,
            text="显示密码",
            variable=self.show_password_var,
            command=self._toggle_password_visibility,
            font=ctk.CTkFont(size=12),
        )
        self.show_password_checkbox.pack(anchor="w", pady=(5, 20))

        # 记住密码复选框
        self.remember_var = ctk.BooleanVar()
        self.remember_checkbox = ctk.CTkCheckBox(
            main_frame,
            text="记住密码",
            variable=self.remember_var,
            font=ctk.CTkFont(size=12),
        )
        self.remember_checkbox.pack(anchor="w", pady=(0, 20))

        # 错误信息标签
        self.error_label = ctk.CTkLabel(
            main_frame, text="", text_color="red", font=ctk.CTkFont(size=12)
        )
        self.error_label.pack(anchor="w", pady=(0, 10))

        # 登录按钮
        self.login_button = ctk.CTkButton(
            main_frame,
            text="登录",
            command=self._on_login,
            font=ctk.CTkFont(size=14, weight="bold"),
            height=40,
            fg_color="#3b82f6",
            hover_color="#2563eb",
        )
        self.login_button.pack(fill="x", pady=(0, 10))

        # 取消按钮
        self.cancel_button = ctk.CTkButton(
            main_frame,
            text="取消",
            command=self._on_cancel,
            font=ctk.CTkFont(size=14),
            height=40,
            fg_color="transparent",
            border_width=2,
            text_color="#6b7280",
        )
        self.cancel_button.pack(fill="x")

        # 绑定关闭事件
        self.dialog.protocol("WM_DELETE_WINDOW", self._on_cancel)

        # 默认聚焦到用户名输入框
        self.username_entry.focus()

    def _load_saved_credentials(self):
        """加载已保存的凭据"""
        try:
            config = ConfigManager().load_user_config()
            saved_username = config.get("last_username", "")
            saved_password = config.get("encrypted_password", "")
            remember = config.get("remember_password", False)

            if saved_username:
                self.username_entry.insert(0, saved_username)

            if saved_password and remember:
                # 解密密码（简单实现，实际应用中应使用更强的加密）
                try:
                    import base64
                    import json
                    from cryptography.fernet import Fernet

                    # 尝试解密
                    key = config.get("encryption_key", "")
                    if key:
                        f = Fernet(key.encode())
                        decrypted = f.decrypt(saved_password.encode()).decode()
                        self.password_entry.insert(0, decrypted)
                        self.remember_var.set(True)
                except:
                    # 如果解密失败，不填入密码
                    pass

        except Exception as e:
            print(f"加载保存的凭据失败: {e}")

    def _toggle_password_visibility(self):
        """切换密码显示/隐藏"""
        if self.show_password_var.get():
            self.password_entry.configure(show="")
        else:
            self.password_entry.configure(show="*")

    def _on_login(self):
        """处理登录事件"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get()

        # 禁用登录按钮，防止重复点击
        self.login_button.configure(state="disabled", text="验证中...")

        # 在后台线程中执行验证，避免阻塞UI
        def validate_login():
            success, message = self.validator.validate_credentials(username, password)

            # 在主线程中更新UI
            self.dialog.after(
                0, self._handle_login_result, success, message, username, password
            )

        threading.Thread(target=validate_login, daemon=True).start()

    def _handle_login_result(
        self, success: bool, message: str, username: str, password: str
    ):
        """处理登录结果"""
        # 重新启用登录按钮
        self.login_button.configure(state="normal", text="登录")

        if success:
            # 保存凭据（如果用户选择记住密码）
            if self.remember_var.get():
                self._save_credentials(username, password)

            # 保存最后登录的用户名
            config = ConfigManager().load_user_config()
            config["last_username"] = username
            config["remember_password"] = self.remember_var.get()
            ConfigManager().save_user_config(config)

            # 设置结果并关闭对话框
            self.result = (username, password)
            self.dialog.destroy()
        else:
            # 显示错误信息
            self.error_label.configure(text=message)
            # 清空密码输入框
            self.password_entry.delete(0, "end")
            # 重新聚焦到密码输入框
            self.password_entry.focus()

    def _save_credentials(self, username: str, password: str):
        """保存用户凭据"""
        try:
            # 加密密码
            from cryptography.fernet import Fernet
            import base64

            # 生成或获取加密密钥
            config = ConfigManager().load_user_config()
            key = config.get("encryption_key", "")

            if not key:
                key = Fernet.generate_key().decode()
                config["encryption_key"] = key

            f = Fernet(key.encode())
            encrypted_password = f.encrypt(password.encode()).decode()

            # 保存到配置
            config["encrypted_password"] = encrypted_password
            config["remember_password"] = True

            ConfigManager().save_user_config(config)

        except ImportError:
            # 如果cryptography库不可用，使用简单的base64编码（不安全，仅作备选）
            import base64

            config = ConfigManager().load_user_config()
            config["encrypted_password"] = base64.b64encode(password.encode()).decode()
            config["remember_password"] = True
            config["encryption_method"] = "base64"  # 标记使用的方法
            ConfigManager().save_user_config(config)
        except Exception as e:
            print(f"保存凭据失败: {e}")

    def _on_cancel(self):
        """处理取消事件"""
        self.result = None
        self.dialog.destroy()

    def show(self) -> Optional[Tuple[str, str]]:
        """显示对话框并返回结果"""
        self.dialog.wait_window()
        return self.result


def secure_login(parent: ctk.CTk = None) -> Optional[Tuple[str, str]]:
    """
    显示安全登录对话框

    Args:
        parent: 父窗口

    Returns:
        (用户名, 密码) 如果登录成功，否则返回 None
    """
    dialog = SecureLoginDialog(parent)
    return dialog.show()


# 使用示例
if __name__ == "__main__":
    # 测试登录对话框
    app = ctk.CTk()
    app.withdraw()  # 隐藏主窗口

    result = secure_login(app)
    if result:
        username, password = result
        print(f"登录成功: {username}")
    else:
        print("登录取消")

    app.destroy()
