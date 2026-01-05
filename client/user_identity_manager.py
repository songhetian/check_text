"""
用户身份管理器
"""

import os
import json
import logging
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Optional
from pathlib import Path

from shared.config import ConfigManager


class UserIdentityManager:
    """用户身份管理器"""

    def __init__(self, config_manager: Optional[ConfigManager] = None):
        """
        初始化用户身份管理器

        Args:
            config_manager: 配置管理器实例
        """
        self.config_manager = config_manager or ConfigManager()
        self.logger = logging.getLogger(__name__)
        self._user_name: Optional[str] = None
        self._password: Optional[str] = None

    def get_user_name(self) -> Optional[str]:
        """
        获取用户姓名

        Returns:
            用户姓名，如果未设置则返回None
        """
        if self._user_name:
            return self._user_name

        # 尝试从配置文件加载
        self._user_name = self.load_user_config().get("user_name")
        return self._user_name

    def get_password(self) -> Optional[str]:
        """获取用户密码"""
        if self._password:
            return self._password
        return self.load_user_config().get("password")

    def set_user_name(self, name: str) -> bool:
        """
        设置用户姓名

        Args:
            name: 用户姓名

        Returns:
            是否设置成功
        """
        # 使用统一的验证方法
        is_valid, error_msg = self.validate_user_name(name)
        if not is_valid:
            self.logger.error(f"用户姓名验证失败: {error_msg}")
            return False

        name = name.strip()
        self._user_name = name

        # 保存到配置文件
        if self.save_user_config(name):
            self.logger.info(f"用户姓名已设置: {name}")
            return True
        else:
            self.logger.error("保存用户姓名失败")
            return False

    def prompt_for_login(self, parent: Optional[tk.Tk] = None) -> Optional[tuple[str, str]]:
        """
        弹出对话框提示用户输入账号和密码

        Args:
            parent: 父窗口

        Returns:
            (用户名, 密码)，如果取消则返回None
        """
        try:
            # 如果没有父窗口，创建一个临时的根窗口
            temp_root = None
            if parent is None:
                temp_root = tk.Tk()
                temp_root.withdraw()
                parent = temp_root

            # 使用自定义登录对话框
            from server.server_gui import LoginDialog as BaseLoginDialog

            # 由于依赖关系，我们在这里实现一个简单的本地 LoginDialog 或者修改 BaseLoginDialog
            # 为了简单起见，我们在内部定义一个
            class ClientLoginDialog:
                def __init__(self, inner_parent, saved_username="", saved_password="", remember=False):
                    self.result = None
                    self.dialog = tk.Toplevel(inner_parent)
                    self.dialog.title("客户端登录")
                    self.dialog.geometry("350x280")
                    self.dialog.resizable(False, False)
                    self.dialog.configure(bg="#f8fafc")
                    self.dialog.grab_set()

                    # 居中显示
                    self.dialog.update_idletasks()
                    width = self.dialog.winfo_width()
                    height = self.dialog.winfo_height()
                    x = (self.dialog.winfo_screenwidth() // 2) - (width // 2)
                    y = (self.dialog.winfo_screenheight() // 2) - (height // 2)
                    self.dialog.geometry(f'+{x}+{y}')

                    # 样式
                    style = ttk.Style(self.dialog)
                    style.configure("Login.TFrame", background="#f8fafc")
                    style.configure("Login.TLabel", background="#f8fafc", foreground="#1e293b", font=("Microsoft YaHei", 10))

                    main_frame = ttk.Frame(self.dialog, style="Login.TFrame", padding=20)
                    main_frame.pack(fill=tk.BOTH, expand=True)

                    tk.Label(
                        main_frame, text="欢迎使用监控系统", font=("Microsoft YaHei", 14, "bold"),
                        bg="#f8fafc", fg="#2563eb"
                    ).pack(pady=(0, 20))

                    # 账号
                    f1 = ttk.Frame(main_frame, style="Login.TFrame")
                    f1.pack(fill=tk.X, pady=8)
                    ttk.Label(f1, text="账号:", style="Login.TLabel", width=6).pack(side=tk.LEFT)

                    e1_border = tk.Frame(f1, bg="white", highlightthickness=1, highlightbackground="#e2e8f0", padx=5, pady=5)
                    e1_border.pack(side=tk.LEFT, fill=tk.X, expand=True)
                    self.e1 = tk.Entry(e1_border, font=("Microsoft YaHei", 11), relief="flat")
                    self.e1.pack(fill=tk.X)
                    if saved_username:
                        self.e1.insert(0, saved_username)

                    # 密码
                    f2 = ttk.Frame(main_frame, style="Login.TFrame")
                    f2.pack(fill=tk.X, pady=8)
                    ttk.Label(f2, text="密码:", style="Login.TLabel", width=6).pack(side=tk.LEFT)

                    e2_border = tk.Frame(f2, bg="white", highlightthickness=1, highlightbackground="#e2e8f0", padx=5, pady=5)
                    e2_border.pack(side=tk.LEFT, fill=tk.X, expand=True)
                    self.e2 = tk.Entry(e2_border, show="*", font=("Microsoft YaHei", 11), relief="flat")
                    self.e2.pack(fill=tk.X)
                    if saved_password:
                        self.e2.insert(0, saved_password)

                    # 记住密码
                    self.remember_var = tk.BooleanVar(value=remember)
                    self.cb = tk.Checkbutton(
                        main_frame, text="记住密码", variable=self.remember_var,
                        bg="#f8fafc", font=("Microsoft YaHei", 9),
                        fg="#64748b", activebackground="#f8fafc", highlightthickness=0
                    )
                    self.cb.pack(anchor=tk.W, pady=5)

                    # 按钮
                    btn_frame = ttk.Frame(main_frame, style="Login.TFrame")
                    btn_frame.pack(fill=tk.X, pady=15)

                    self.ok_btn = tk.Button(
                        btn_frame, text="登录", command=self.on_ok,
                        bg="#2563eb", fg="white", font=("Microsoft YaHei", 10, "bold"),
                        relief="flat", pady=8, cursor="hand2"
                    )
                    self.ok_btn.pack(fill=tk.X)

                    self.e2.bind("<Return>", lambda e: self.on_ok())
                    self.e1.bind("<Return>", lambda e: self.e2.focus_set())

                def on_ok(self):
                    u = self.e1.get().strip()
                    p = self.e2.get().strip()
                    if u and p:
                        self.result = (u, p, self.remember_var.get())
                        self.dialog.destroy()
                    else:
                        messagebox.showwarning("警告", "账号和密码不能为空")

            # 加载保存的配置
            config = self.load_user_config()
            saved_u = config.get("user_name", "")
            saved_p = config.get("password", "")
            remember = config.get("remember_password", False)

            # 解密密码 (如果有)
            if saved_p and remember:
                try:
                    import base64
                    saved_p = base64.b64decode(saved_p.encode()).decode()
                except:
                    saved_p = ""

            dialog = ClientLoginDialog(parent, saved_u, saved_p, remember)
            parent.wait_window(dialog.dialog)

            if temp_root:
                temp_root.destroy()

            if dialog.result:
                u, p, rem = dialog.result
                self._user_name = u
                self._password = p

                # 保存配置
                save_data = {
                    "user_name": u,
                    "remember_password": rem
                }

                if rem:
                    # 加密存储密码
                    import base64
                    save_data["password"] = base64.b64encode(p.encode()).decode()
                else:
                    save_data["password"] = ""

                self.save_user_config(save_data)
                return (u, p)

            return None

        except Exception as e:
            self.logger.error(f"登录对话框异常: {e}")
            return None

    def ensure_user_identity(self, parent: Optional[tk.Tk] = None) -> Optional[tuple[str, str]]:
        """
        确保用户身份已设置，如果未设置则提示登录

        Args:
            parent: 父窗口

        Returns:
            (用户名, 密码)
        """
        # 首先尝试获取已保存的凭据
        config = self.load_user_config()
        u = config.get("user_name")
        p = config.get("password")

        if u and p:
            self._user_name = u
            self._password = p
            return u, p

        # 如果没有保存的凭据，提示登录
        self.logger.info("未找到登录凭据，提示登录")

        while True:
            result = self.prompt_for_login(parent)

            if result:
                return result

            # 用户取消了输入，询问是否退出
            try:
                temp_root = None
                if parent is None:
                    temp_root = tk.Tk()
                    temp_root.withdraw()
                    parent = temp_root

                result = messagebox.askyesno(
                    "确认",
                    "必须先登录才能开始监控。是否重新输入？\n选择'否'将退出程序。",
                    parent=parent,
                )

                if temp_root:
                    temp_root.destroy()

                if not result:
                    return None  # 用户选择退出

            except Exception as e:
                self.logger.error(f"显示确认对话框失败: {e}")
                return None

    def load_user_config(self) -> dict:
        """
        从配置文件加载用户配置

        Returns:
            配置字典
        """
        try:
            return self.config_manager.load_user_config()
        except Exception as e:
            self.logger.error(f"加载用户配置失败: {e}")
            return {}

    def save_user_config(self, config_data: dict) -> bool:
        """
        保存用户配置到文件
        """
        try:
            # 加载现有配置并更新
            current_config = self.config_manager.load_user_config()
            current_config.update(config_data)
            return self.config_manager.save_user_config(current_config)
        except Exception as e:
            self.logger.error(f"保存用户配置失败: {e}")
            return False

    def clear_user_config(self) -> bool:
        """
        清除内容用户配置
        """
        try:
            self._user_name = None
            self._password = None

            # 清除配置文件
            user_config = self.config_manager.load_user_config()
            user_config.pop("user_name", None)
            user_config.pop("password", None)
            user_config.pop("last_login", None)

            if self.config_manager.save_user_config(user_config):
                self.logger.info("用户配置已彻底清除")
                return True
        except Exception as e:
            self.logger.error(f"清除用户配置失败: {e}")
        return False

    def validate_user_name(self, name: str) -> tuple[bool, str]:
        """
        验证用户姓名格式

        Args:
            name: 用户姓名

        Returns:
            (是否有效, 错误信息)
        """
        if not name:
            return False, "姓名不能为空"

        name = name.strip()

        if not name:
            return False, "姓名不能只包含空格"

        if len(name) < 1:
            return False, "姓名至少需要1个字符"

        if len(name) > 50:
            return False, "姓名不能超过50个字符"

        # 检查是否包含非法字符
        illegal_chars = ["<", ">", ":", '"', "|", "?", "*", "\\", "/"]
        for char in illegal_chars:
            if char in name:
                return False, f"姓名不能包含字符: {char}"

        return True, ""

    def get_user_display_name(self) -> str:
        """
        获取用户显示名称

        Returns:
            用户显示名称，如果未设置则返回默认值
        """
        name = self.get_user_name()
        return name if name else "未知用户"
