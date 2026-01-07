"""
服务器用户界面模块
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import threading
import asyncio
import base64
import io
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from PIL import Image, ImageTk
import logging
import windnd
import sys
import sys
import os
import json

# 将项目根目录添加到 sys.path
root_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_path not in sys.path:
    sys.path.insert(0, root_path)

from server.server_app import ServerApplication
from shared.models import MatchRecord, RecordFilter
from shared.utils import sanitize_filename
from shared.auth_utils import validate_login_type


class ServerGUI:
    """服务器图形用户界面"""

    def __init__(self):
        try:
            self.app = ServerApplication()
            # 确保日志能够传播到 server 主日志器
            self.logger = logging.getLogger("server.gui")

            if self.app and self.app.monitoring_server:
                # 设置GUI回调
                self.app.monitoring_server.set_gui_callback(self.on_match_event)
        except Exception as e:
            # 如果初始化失败（例如数据库配置错误），保存错误以便后续在 create_gui 中显示
            self._init_error = e
            self.app = None
            self.logger = logging.getLogger(__name__)
            self.logger.error(f"服务器应用初始化失败: {e}")

        # GUI组件
        self.root = None
        self.notebook = None

        # 状态变量
        self.server_running = False
        self.current_screenshot = None
        self.screenshot_data = None

        # 定时器
        self.update_timer = None

        # 事件循环
        self.loop = None
        self.loop_thread = None

    def _load_local_prefs(self) -> dict:
        """加载本地GUI首选项"""
        try:
            from shared.utils import get_resource_path
            # 使用 config 目录下的 gui_preferences.json
            pref_path = get_resource_path("config/gui_preferences.json")
            if os.path.exists(pref_path):
                with open(pref_path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            self.logger.error(f"加载本地首选项失败: {e}")
        return {}

    def _save_local_prefs(self, prefs: dict):
        """保存本地GUI首选项"""
        try:
            from shared.utils import get_resource_path
            config_dir = os.path.dirname(get_resource_path("config/gui_preferences.json"))
            if not os.path.exists(config_dir):
                os.makedirs(config_dir)

            pref_path = os.path.join(config_dir, "gui_preferences.json")
            with open(pref_path, "w", encoding="utf-8") as f:
                json.dump(prefs, f, indent=4)
        except Exception as e:
            self.logger.error(f"保存本地首选项失败: {e}")

    def create_gui(self) -> bool:
        """创建GUI界面"""
        self.root = tk.Tk()
        self.root.withdraw() # 启动时隐藏主窗口，登录成功后再显示
        self.root.title("屏幕监控管理后台")
        self.root.geometry("1400x850")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # 尝试移除图标 (设置为 None 或空可能不起作用，但在某些环境能生效)
        try:
            self.root.iconbitmap(None)
            # 如果还是显示，可以尝试设置一个小透明图标，但这里优先遵从“移除”逻辑
        except: pass

        # 检查初始化错误
        if hasattr(self, "_init_error"):
            messagebox.showerror("启动失败", f"程序初始化失败，请检查配置或数据库连接：\n\n{self._init_error}")
            # 不要在这里 destroy，让调用者处理
            return False

        # 设置全局样式
        self._setup_styles()

        # --- 管理员登录验证 ---
        if not self.show_login_dialog():
            return False

        self.create_menu()
        self.create_toolbar()
        self.create_main_interface()

        # 注册拖拽上传
        windnd.hook_dropfiles(self.root, func=self.on_file_drop)

        # 启动事件循环线程
        self.start_event_loop()

        # 启动定时更新
        self.start_update_timer()

        # 修复进入页面没数据的问题：初始加载一次
        self.root.after(500, self.initial_data_load)

        return True

    def show_login_dialog(self) -> bool:
        """显示登录对话框"""
        # 加载保存的凭据
        saved_prefs = self._load_local_prefs()

        login_dialog = LoginDialog(self.root, self.app, saved_prefs)
        self.root.wait_window(login_dialog.dialog)

        if login_dialog.success:
            self.current_admin = login_dialog.user_info

            # 处理记住密码
            if login_dialog.remember_var.get():
                # 保存凭据 (简单的 base64 混淆)
                username = login_dialog.username
                password = login_dialog.password
                try:
                    enc_pwd = base64.b64encode(password.encode()).decode()
                    self._save_local_prefs({
                        "saved_username": username,
                        "saved_password": enc_pwd,
                        "remember_me": True
                    })
                except Exception as e:
                    self.logger.error(f"保存凭据失败: {e}")
            else:
                # 清除凭据，但保留其他可能的首选项
                prefs = self._load_local_prefs()
                if "saved_username" in prefs: del prefs["saved_username"]
                if "saved_password" in prefs: del prefs["saved_password"]
                prefs["remember_me"] = False
                self._save_local_prefs(prefs)

            self.logger.info(f"管理员登录成功: {self.current_admin['user_name']} ({self.current_admin['role']})")
            return True
        return False

    def initial_data_load(self):
        """初始数据加载"""
        self.refresh_clients()
        self.refresh_users()
        self.refresh_departments()
        self.refresh_sound_library()
        self.refresh_monitor_config()

    def _setup_styles(self):
        """设置统一的GUI样式"""
        style = ttk.Style()
        # 使用 'clam' 主题作为基础，它比默认的更易于自定义
        if sys.platform.startswith("win"):
            style.theme_use("vista")
        else:
            style.theme_use("clam")

        # 定义颜色
        self.colors = {
            "bg": "#f0f2f5",
            "fg": "#262626",
            "text": "#262626",
            "text_secondary": "#70757a",
            "primary": "#3D5AFE",
            "primary_hover": "#2979FF",
            "error": "#ff4d4f",
            "white": "#ffffff",
            "border": "#d9d9d9"
        }

        # 字体
        self.fonts = {
            "title": ("Microsoft YaHei", 18, "bold"),
            "normal": ("Microsoft YaHei", 10),
            "small": ("Microsoft YaHei", 9),
            "button": ("Microsoft YaHei", 10, "bold")
        }

        # 配置通用样式
        style.configure("TFrame", background=self.colors["bg"])
        style.configure("Card.TFrame", background=self.colors["white"], relief="flat")

        style.configure("TLabel", background=self.colors["bg"], foreground=self.colors["fg"], font=self.fonts["normal"])
        style.configure("Title.TLabel", background=self.colors["white"], font=self.fonts["title"], foreground=self.colors["primary"])

        style.configure("TEntry", fieldbackground=self.colors["white"], relief="flat")

        # 按钮样式
        style.configure("Primary.TButton",
                        padding=(20, 10),
                        background=self.colors["primary"],
                        foreground="white",
                        font=self.fonts["button"])
        # 选项卡样式 (保留以防其他组件用到，但主导航已改)
        style.configure("TNotebook.Tab", padding=[12, 4], font=("Microsoft YaHei", 9))

        # 侧边栏按钮样式
        style.configure("Nav.TButton", font=("Microsoft YaHei", 10), padding=(10, 8))

        # 按钮样式
        style.configure("Action.TButton", font=("Microsoft YaHei", 9))
        # 状态标签样式
        style.configure("Status.TLabel", font=("Microsoft YaHei", 10, "bold"))
        style.configure("Info.TLabel", font=("Microsoft YaHei", 9))

        # 下拉框样式优化 - 去除边框，统一背景
        style.configure("Premium.TCombobox",
                        padding=5,
                        relief="flat",
                        background=self.colors["white"],
                        fieldbackground=self.colors["white"],
                        arrowcolor=self.colors["primary"])
        style.map("Premium.TCombobox",
                  fieldbackground=[("readonly", self.colors["white"])],
                  selectbackground=[("readonly", self.colors["primary"])])

        # 针对工具栏按钮的特殊样式
        try:
            # Vista/Windows 类型的主题对 Button 的 foreground 支持有限，但我们尝试设置
            style.configure("Start.TButton", foreground="green", font=("Microsoft YaHei", 9, "bold"))
            style.configure("Stop.TButton", foreground="red", font=("Microsoft YaHei", 9, "bold"))
        except:
            pass

        # 匹配类型映射
        self.match_types = {
            "包含": "contains",
            "精确匹配": "exact",
            "正则匹配": "regex"
        }
        self.match_types_rev = {v: k for k, v in self.match_types.items()}

        # 复选框样式
        style.configure("TCheckbutton", background=self.colors["white"], font=("Microsoft YaHei", 9))

    def create_menu(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # 服务器菜单
        server_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="服务器", menu=server_menu)
        server_menu.add_command(label="启动服务器", command=self.start_server)
        server_menu.add_command(label="停止服务器", command=self.stop_server)
        server_menu.add_separator()
        server_menu.add_command(label="退出", command=self.on_closing)

        # 配置菜单
        config_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="配置", menu=config_menu)
        config_menu.add_command(label="音频设置", command=self.show_audio_config)
        config_menu.add_command(label="服务器设置", command=self.show_server_config)

        # 帮助菜单
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self.show_about)

    def create_toolbar(self):
        """创建工具栏"""
        toolbar = ttk.Frame(self.root)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=5, pady=2)

        # 服务器控制按钮
        self.start_btn = ttk.Button(
            toolbar, text="▶ 启动服务器", command=self.start_server, style="Start.TButton"
        )
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(
            toolbar, text="■ 停止服务器", command=self.stop_server, state=tk.DISABLED, style="Stop.TButton"
        )
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        # 分隔符
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        # 状态标签
        self.status_label = ttk.Label(toolbar, text="服务器未启动", foreground="#f44336", style="Status.TLabel")
        self.status_label.pack(side=tk.LEFT, padx=10)

        # 客户端计数
        self.client_count_label = ttk.Label(toolbar, text="连接客户端: 0")
        self.client_count_label.pack(side=tk.RIGHT, padx=10)

    def create_main_interface(self):
        """创建主界面 (改为左右布局)"""
        # 整体容器
        self.main_container = tk.Frame(self.root, bg=self.colors["bg"])
        self.main_container.pack(fill=tk.BOTH, expand=True)

        # 左侧导航栏 - 使用更深邃的灰蓝黑背景，显得更专业高级
        self.sidebar = tk.Frame(self.main_container, bg="#111827", width=220)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        # 导航标语/LOGO区域
        logo_frame = tk.Frame(self.sidebar, bg="#111827", height=80)
        logo_frame.pack(fill=tk.X)
        tk.Label(logo_frame, text="监控管理端", bg="#111827", fg="#f3f4f6",
                 font=("Microsoft YaHei", 12, "bold")).pack(pady=25)

        # 内容区域 (右侧)
        self.content_container = tk.Frame(self.main_container, bg=self.colors["bg"])
        self.content_container.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # 顶部标题栏
        self.top_strip = tk.Frame(self.content_container, bg="white", height=60)
        self.top_strip.pack(side=tk.TOP, fill=tk.X)
        self.top_strip.pack_propagate(False)
        self.view_title_label = tk.Label(self.top_strip, text="概览/客户端状态", bg="white",
                                        font=("Microsoft YaHei", 12, "bold"), fg=self.colors["primary"])
        self.view_title_label.pack(side=tk.LEFT, padx=30, pady=15)

        # 动态内容承载 Frame
        self.content_frame = tk.Frame(self.content_container, bg=self.colors["bg"])
        self.content_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        # 导航项配置
        self.nav_items = [
            ("📱 客户端状态", "clients"),
            ("🏢 部门管理", "depts"),
            ("👤 用户管理", "users"),
            ("🔧 规则配置", "config"),
            ("📢 提示音库", "sounds"),
            ("📸 屏幕快照", "screenshots"),
            ("📜 历史匹配", "history"),
            ("📑 系统日志", "logs")
        ]

        self.nav_buttons = {}
        for text, view_id in self.nav_items:
            # 使用更大的 11pt 加粗字体，增加 disabledforeground 以防置灰看不清
            btn = tk.Button(self.sidebar, text=text, font=("Microsoft YaHei", 11, "bold"),
                           bg="#111827", fg="#e5e7eb", relief="flat", anchor="w",
                           padx=35, pady=12, cursor="hand2", bd=0,
                           disabledforeground="white",
                           command=lambda v=view_id: self.switch_view(v))
            btn.pack(fill=tk.X, pady=1)
            btn.bind("<Enter>", lambda e, b=btn: self._on_nav_hover(b, True))
            btn.bind("<Leave>", lambda e, b=btn: self._on_nav_hover(b, False))
            self.nav_buttons[view_id] = btn

        # 默认视图
        self.current_view = None
        self.switch_view("clients")

    def _on_nav_hover(self, btn, is_enter):
        if btn["state"] == tk.DISABLED: return # 当前选中态不处理
        if is_enter:
            btn.configure(bg="#1f2937", fg="white")
        else:
            btn.configure(bg="#111827", fg="#e5e7eb")

    def switch_view(self, view_id):
        """切换视图内容"""
        if self.current_view == view_id:
            return

        # 更新导航按钮样式
        for vid, btn in self.nav_buttons.items():
            if vid == view_id:
                # 选中的背景颜色改为更鲜明的专业蓝，并确保文字为纯白色
                btn.configure(bg="#2563eb", fg="white", state=tk.DISABLED, disabledforeground="white")
            else:
                btn.configure(bg="#111827", fg="#e5e7eb", state=tk.NORMAL)

        # 清理旧内容
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        # 更新标题并渲染新视图
        titles = {dict(self.nav_items).get(t): t for _, t in self.nav_items} # 倒排一下获取中文
        title_map = {v: k for k, v in dict(self.nav_items).items()} # 算了直接用 ID 映射
        # 这里为了简单直接拼
        title_text = next((item[0] for item in self.nav_items if item[1] == view_id), "管理后台")
        self.view_title_label.config(text=title_text)

        # 路由分发
        if view_id == "clients":
            self.create_clients_view()
            self.refresh_clients()
        elif view_id == "depts":
            self.create_departments_view()
            self.refresh_departments()
        elif view_id == "users":
            self.create_users_view()
            self.refresh_users()
        elif view_id == "config":
            self.create_config_view()
            self.refresh_monitor_config()
        elif view_id == "sounds":
            self.create_sounds_view()
            self.refresh_sound_library()
        elif view_id == "screenshots":
            self.create_screenshot_view()
            # 截图通常由用户操作，这里可选
        elif view_id == "history":
            self.create_history_view()
            self.refresh_history()
        elif view_id == "logs":
            self.create_logs_view()
            self.refresh_logs()

        self.current_view = view_id

    def create_clients_view(self):
        """创建客户端状态视图"""
        clients_frame = ttk.Frame(self.content_frame)
        clients_frame.pack(fill=tk.BOTH, expand=True)

        # 统计面板
        stats_bar = tk.Frame(clients_frame, bg="white", pady=10)
        stats_bar.pack(fill=tk.X, padx=5)

        self.total_online_label = tk.Label(stats_bar, text="在线总数: 0", font=("Microsoft YaHei", 10, "bold"), bg="white", fg=self.colors["primary"])
        self.total_online_label.pack(side=tk.LEFT, padx=10)

        self.total_monitoring_label = tk.Label(stats_bar, text="正在监控: 0", font=("Microsoft YaHei", 10, "bold"), bg="white", fg="#059669")
        self.total_monitoring_label.pack(side=tk.LEFT, padx=10)

        # 客户端列表
        list_frame = ttk.Frame(clients_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 创建Treeview
        columns = ("用户姓名", "IP地址", "连接时间", "监控状态", "最后活动")
        self.clients_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=10
        )

        # 设置列标题
        for col in columns:
            self.clients_tree.heading(col, text=col)
            if col == "监控状态":
                width = 120
            else:
                width = 150
            self.clients_tree.column(col, width=width, anchor="center")

        # 添加滚动条
        clients_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.clients_tree.yview
        )
        self.clients_tree.configure(yscrollcommand=clients_scrollbar.set)

        self.clients_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        clients_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 客户端操作按钮
        btn_frame = ttk.Frame(clients_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Button(btn_frame, text="刷新连接列表", command=self.refresh_clients,
                  bg="#4caf50", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="▶ 启动远程监控", command=lambda: self.control_client_monitoring(True),
                  bg=self.colors["primary"], fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="■ 停止远程监控", command=lambda: self.control_client_monitoring(False),
                  bg="#f44336", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)

    def create_config_view(self):
        """创建配置管理视图"""
        config_frame = ttk.Frame(self.content_frame)
        config_frame.pack(fill=tk.BOTH, expand=True)

        # 监控文字配置
        monitor_frame = ttk.LabelFrame(config_frame, text="监控文字配置")
        monitor_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 监控文字列表
        list_frame = ttk.Frame(monitor_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("监控文字", "匹配类型", "状态", "提示音")
        self.monitor_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=8
        )

        for col in columns:
            self.monitor_tree.heading(col, text=col, anchor=tk.CENTER)
            width = 150 if col == "提示音" else 100
            self.monitor_tree.column(col, width=width, anchor=tk.CENTER)

        monitor_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.monitor_tree.yview
        )
        self.monitor_tree.configure(yscrollcommand=monitor_scrollbar.set)

        self.monitor_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        monitor_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 操作按钮
        btn_frame = ttk.Frame(monitor_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        # 初始加载提示音映射
        sounds = self.app.get_sound_library()
        self.sound_name_to_path = {s["sound_name"]: s["raw_filename"] for s in sounds}

        tk.Button(btn_frame, text="添加规则", command=self.show_add_rule_dialog,
                  bg=self.colors["primary"], fg="white", relief="flat",
                  font=("Microsoft YaHei", 9, "bold"), padx=15).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="编辑规则", command=self.show_edit_rule_dialog,
                  bg="#ff9800", fg="white", relief="flat",
                  font=("Microsoft YaHei", 9, "bold"), padx=15).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="删除选中", command=self.remove_monitor_text,
                  bg="#f44336", fg="white", relief="flat",
                  font=("Microsoft YaHei", 9), padx=10).pack(side=tk.LEFT, padx=2)

        tk.Button(btn_frame, text="刷新列表", command=self.refresh_monitor_config,
                  bg="#4caf50", fg="white", relief="flat",
                  font=("Microsoft YaHei", 9), padx=10).pack(side=tk.LEFT, padx=2)

    def create_logs_view(self):
        """创建日志查看视图"""
        logs_frame = ttk.Frame(self.content_frame)
        logs_frame.pack(fill=tk.BOTH, expand=True)

        # 日志显示区域
        log_frame = ttk.LabelFrame(logs_frame, text="系统日志")
        log_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=20, state=tk.DISABLED
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 日志控制按钮
        log_btn_frame = ttk.Frame(logs_frame)
        log_btn_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(log_btn_frame, text="刷新日志", command=self.refresh_logs).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(log_btn_frame, text="清空显示", command=self.clear_log_display).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(log_btn_frame, text="保存日志", command=self.save_logs).pack(
            side=tk.LEFT, padx=2
        )

    def create_screenshot_view(self):
        """创建截图查看视图"""
        screenshot_frame = ttk.Frame(self.content_frame)
        screenshot_frame.pack(fill=tk.BOTH, expand=True)

        # 通知显示区域
        notification_frame = ttk.LabelFrame(screenshot_frame, text="匹配通知")
        notification_frame.pack(fill=tk.X, padx=5, pady=5)

        self.notification_label = ttk.Label(
            notification_frame,
            text="暂无匹配通知",
            font=("Arial", 12),
            foreground="gray",
        )
        self.notification_label.pack(pady=10)

        # 截图显示区域
        image_frame = ttk.LabelFrame(screenshot_frame, text="截图预览")
        image_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 创建Canvas用于显示图片
        canvas_frame = ttk.Frame(image_frame)
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.screenshot_canvas = tk.Canvas(canvas_frame, bg="white")
        canvas_scrollbar_v = ttk.Scrollbar(
            canvas_frame, orient=tk.VERTICAL, command=self.screenshot_canvas.yview
        )
        canvas_scrollbar_h = ttk.Scrollbar(
            canvas_frame, orient=tk.HORIZONTAL, command=self.screenshot_canvas.xview
        )

        self.screenshot_canvas.configure(
            yscrollcommand=canvas_scrollbar_v.set, xscrollcommand=canvas_scrollbar_h.set
        )

        self.screenshot_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        canvas_scrollbar_v.pack(side=tk.RIGHT, fill=tk.Y)
        canvas_scrollbar_h.pack(side=tk.BOTTOM, fill=tk.X)

        # 截图控制按钮
        screenshot_btn_frame = ttk.Frame(screenshot_frame)
        screenshot_btn_frame.pack(fill=tk.X, padx=5, pady=5)

        self.download_btn = ttk.Button(
            screenshot_btn_frame,
            text="下载截图",
            command=self.download_screenshot,
            state=tk.DISABLED,
        )
        self.download_btn.pack(side=tk.LEFT, padx=2)

        ttk.Button(
            screenshot_btn_frame, text="清空显示", command=self.clear_screenshot
        ).pack(side=tk.LEFT, padx=2)

    def create_history_view(self):
        """创建历史记录视图"""
        history_frame = ttk.Frame(self.content_frame)
        history_frame.pack(fill=tk.BOTH, expand=True)

        # 筛选条件
        filter_frame = ttk.LabelFrame(history_frame, text="筛选条件")
        filter_frame.pack(fill=tk.X, padx=5, pady=5)

        filter_row1 = ttk.Frame(filter_frame)
        filter_row1.pack(fill=tk.X, padx=5, pady=2)

        ttk.Label(filter_row1, text="用户姓名:").pack(side=tk.LEFT)
        self.filter_user_var = tk.StringVar()
        ttk.Entry(filter_row1, textvariable=self.filter_user_var, width=15).pack(
            side=tk.LEFT, padx=5
        )

        ttk.Label(filter_row1, text="匹配类型:").pack(side=tk.LEFT, padx=(10, 0))
        self.filter_type_var = tk.StringVar()
        filter_type_combo = ttk.Combobox(
            filter_row1,
            textvariable=self.filter_type_var,
            values=["", "contains", "exact", "regex"],
            width=10,
        )
        filter_type_combo.pack(side=tk.LEFT, padx=5)

        ttk.Button(filter_row1, text="搜索", command=self.search_history).pack(
            side=tk.LEFT, padx=10
        )
        ttk.Button(filter_row1, text="清空", command=self.clear_history_filter).pack(
            side=tk.LEFT, padx=2
        )

        # 历史记录列表
        history_list_frame = ttk.LabelFrame(history_frame, text="历史记录")
        history_list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("时间", "用户姓名", "匹配文字", "匹配类型", "操作")
        self.history_tree = ttk.Treeview(
            history_list_frame, columns=columns, show="headings", height=12
        )

        for col in columns:
            self.history_tree.heading(col, text=col)
            if col == "时间":
                self.history_tree.column(col, width=150)
            elif col == "匹配文字":
                self.history_tree.column(col, width=200)
            else:
                self.history_tree.column(col, width=100)

        history_scrollbar = ttk.Scrollbar(
            history_list_frame, orient=tk.VERTICAL, command=self.history_tree.yview
        )
        self.history_tree.configure(yscrollcommand=history_scrollbar.set)

        self.history_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        history_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 绑定双击事件
        self.history_tree.bind("<Double-1>", self.show_history_detail)

        # 历史记录操作按钮
        history_btn_frame = ttk.Frame(history_frame)
        history_btn_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Button(history_btn_frame, text="查看记录详情", command=self.show_history_detail,
                  bg=self.colors["primary"], fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(history_btn_frame, text="导出历史数据", command=self.export_history,
                  bg="#9c27b0", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(history_btn_frame, text="刷新列表", command=self.refresh_history,
                  bg="#4caf50", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)

    def create_users_view(self):
        """创建用户管理视图 (增强版：含搜索、筛选、分页)"""
        users_frame = ttk.Frame(self.content_frame)
        users_frame.pack(fill=tk.BOTH, expand=True)

        # --- 1. 顶部搜索筛选栏 ---
        filter_frame = tk.Frame(users_frame, bg="white", pady=10)
        filter_frame.pack(fill=tk.X, padx=5, pady=(0, 10))

        # 姓名/账号搜索
        tk.Label(filter_frame, text=" 🔍 搜索:", bg="white", font=self.fonts["small"]).pack(side=tk.LEFT, padx=(10, 2))
        self.user_search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=self.user_search_var, width=15)
        search_entry.pack(side=tk.LEFT, padx=5)
        search_entry.bind("<Return>", lambda e: self.refresh_users(page=1))

        # 部门筛选
        tk.Label(filter_frame, text=" 🏢 部门:", bg="white", font=self.fonts["small"]).pack(side=tk.LEFT, padx=(10, 2))
        self.user_filter_dept_var = tk.StringVar(value="全部")
        depts = self.app.get_departments()
        self.user_dept_map = {d["dept_name"]: d["dept_id"] for d in depts}
        dept_list = ["全部"] + list(self.user_dept_map.keys())
        dept_combo = ttk.Combobox(filter_frame, textvariable=self.user_filter_dept_var, values=dept_list,
                                  state="readonly", width=12, style="Premium.TCombobox")
        dept_combo.pack(side=tk.LEFT, padx=5)

        # 角色筛选
        tk.Label(filter_frame, text=" 👥 角色:", bg="white", font=self.fonts["small"]).pack(side=tk.LEFT, padx=(10, 2))
        self.user_filter_role_var = tk.StringVar(value="全部")
        role_list = ["全部", "超级管理员", "管理员", "普通用户"]
        role_combo = ttk.Combobox(filter_frame, textvariable=self.user_filter_role_var, values=role_list,
                                  state="readonly", width=10, style="Premium.TCombobox")
        role_combo.pack(side=tk.LEFT, padx=5)

        # 状态筛选
        tk.Label(filter_frame, text=" ⚡ 状态:", bg="white", font=self.fonts["small"]).pack(side=tk.LEFT, padx=(10, 2))
        self.user_filter_status_var = tk.StringVar(value="全部")
        status_list = ["全部", "启用", "禁用"]
        status_combo = ttk.Combobox(filter_frame, textvariable=self.user_filter_status_var, values=status_list,
                                    state="readonly", width=8, style="Premium.TCombobox")
        status_combo.pack(side=tk.LEFT, padx=5)

        # 操作按钮
        tk.Button(filter_frame, text=" 搜索 ", command=lambda: self.refresh_users(page=1),
                  bg=self.colors["primary"], fg="white", relief="flat", font=self.fonts["small"]).pack(side=tk.LEFT, padx=5)
        tk.Button(filter_frame, text=" 重置 ", command=self.reset_user_filters,
                  bg="#90a4ae", fg="white", relief="flat", font=self.fonts["small"]).pack(side=tk.LEFT, padx=5)

        # --- 2. 用户列表区域 ---
        list_frame = tk.Frame(users_frame, bg="white")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5)

        columns = ("用户名", "角色", "显示名称", "所属部门", "状态", "创建时间")
        self.users_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=15
        )

        for col in columns:
            self.users_tree.heading(col, text=col, anchor=tk.CENTER)
            self.users_tree.column(col, width=120, anchor=tk.CENTER)

        users_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.users_tree.yview
        )
        self.users_tree.configure(yscrollcommand=users_scrollbar.set)

        self.users_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        users_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # --- 3. 底部翻页工具栏 ---
        self.user_page = 1
        self.user_page_size = 20
        self.user_total_count = 0

        pagination_frame = tk.Frame(users_frame, bg=self.colors["bg"], height=40)
        pagination_frame.pack(fill=tk.X, padx=5, pady=5)

        self.page_info_label = tk.Label(pagination_frame, text="共 0 条记录，第 1/1 页",
                                       bg=self.colors["bg"], font=self.fonts["small"])
        self.page_info_label.pack(side=tk.LEFT, padx=10)

        tk.Button(pagination_frame, text="◀ 上一页", command=lambda: self.change_user_page(-1),
                  relief="flat", bg="white", padx=10).pack(side=tk.RIGHT, padx=2)
        tk.Button(pagination_frame, text="下一页 ▶", command=lambda: self.change_user_page(1),
                  relief="flat", bg="white", padx=10).pack(side=tk.RIGHT, padx=5)

        # 用户操作按钮
        btn_frame = ttk.Frame(users_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Button(btn_frame, text="刷新列表", command=self.refresh_users,
                  bg="#4caf50", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="添加账号", command=self.show_add_user_dialog,
                  bg=self.colors["primary"], fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="编辑资料", command=self.show_edit_user_dialog,
                  bg="#ff9800", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="账号删除", command=self.delete_selected_users,
                  bg="#f44336", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)

    def create_departments_view(self):
        """创建部门管理视图"""
        depts_frame = ttk.Frame(self.content_frame)
        depts_frame.pack(fill=tk.BOTH, expand=True)

        list_frame = ttk.LabelFrame(depts_frame, text="组织架构")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("部门名称", "上级部门", "描述", "创建时间")
        self.depts_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=15
        )

        for col in columns:
            self.depts_tree.heading(col, text=col, anchor=tk.CENTER)
            self.depts_tree.column(col, width=150, anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.depts_tree.yview)
        self.depts_tree.configure(yscrollcommand=scrollbar.set)

        self.depts_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        btn_frame = ttk.Frame(depts_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Button(btn_frame, text="刷新部门", command=self.refresh_departments,
                  bg="#4caf50", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="新增部门", command=self.show_add_dept_dialog,
                  bg=self.colors["primary"], fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="编辑部门", command=self.show_edit_dept_dialog,
                  bg="#ff9800", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="删除部门", command=self.delete_selected_dept,
                  bg="#f44336", fg="white", relief="flat", padx=10).pack(side=tk.LEFT, padx=2)

    def create_sounds_view(self):
        """创建提示音管理视图"""
        sounds_frame = ttk.Frame(self.content_frame)
        sounds_frame.pack(fill=tk.BOTH, expand=True)

        # 提示音文件列表
        list_frame = ttk.LabelFrame(sounds_frame, text="提示音库")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # 内部存储 ID 但不显示在表头
        columns = ("提示音名称", "文件路径", "是否默认")
        self.sound_tree = ttk.Treeview(list_frame, columns=columns, show="headings")

        for col in columns:
            self.sound_tree.heading(col, text=col, anchor=tk.CENTER)
            width = 150 if col != "文件路径" else 350
            self.sound_tree.column(col, width=width, anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.sound_tree.yview)
        self.sound_tree.configure(yscrollcommand=scrollbar.set)

        self.sound_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 0), pady=5)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=5)

        # 操作按钮区
        btn_frame = ttk.Frame(sounds_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        tk.Button(btn_frame, text="添加提示音", command=self.add_sound_file_to_lib,
                  bg=self.colors["primary"], fg="white", relief="flat", padx=15).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text=" 播放提示音 ", command=self.preview_selected_sound,
                  bg="#4caf50", fg="white", relief="flat", padx=15, font=("Microsoft YaHei", 9, "bold")).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="设为默认", command=self.set_selected_as_default,
                  bg="#2196f3", fg="white", relief="flat", padx=15).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="删除选中", command=self.delete_selected_sound,
                  bg="#f44336", fg="white", relief="flat", padx=15).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="刷新列表", command=self.refresh_sound_library,
                  bg="#757575", fg="white", relief="flat", padx=15).pack(side=tk.RIGHT, padx=5)

        # 初始加载
        self.root.after(100, self.refresh_sound_library)

    def refresh_sound_library(self):
        """刷新并加载提示音库"""
        if not hasattr(self, "sound_tree"):
            return

        # 清空
        for item in self.sound_tree.get_children():
            self.sound_tree.delete(item)

        # 加载
        sounds = self.app.get_sound_library()
        self.sound_name_to_path = {} # 保存名称到路径的映射
        for s in sounds:
            # 将 ID 存储在 iid 中，values 中不再包含 ID
            self.sound_tree.insert("", tk.END, iid=s["sound_id"], values=(
                s["sound_name"], s["file_path"], "是" if s["is_default"] else "否"
            ))
            self.sound_name_to_path[s["sound_name"]] = s["file_path"]

        # 同步下拉框
        if hasattr(self, "alert_sound_combo"):
            self.alert_sound_combo["values"] = ["默认"] + [s["sound_name"] for s in sounds]

    def add_sound_file_to_lib(self):
        """选择文件并入库"""
        paths = filedialog.askopenfilenames(
            title="添加提示音",
            filetypes=[("音频文件", "*.wav *.mp3 *.ogg"), ("所有文件", "*.*")]
        )
        if paths:
            for p in paths:
                self.app.add_sound_to_library(os.path.basename(p), p)
            self.refresh_sound_library()

    def preview_selected_sound(self):
        """播放选中的声音"""
        sel = self.sound_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个提示音文件")
            return

        path = self.sound_tree.item(sel[0], "values")[1] # 路径现在是 index 1
        if os.path.exists(path):
            self.app.play_test_notification(path)
        else:
            messagebox.showerror("错误", f"找不到音频文件: {path}")

    def set_selected_as_default(self):
        """设为系统默认"""
        sel = self.sound_tree.selection()
        if not sel: return
        sid = sel[0] # 使用 iid
        if self.app.set_as_default_sound(sid):
            self.refresh_sound_library()

    def delete_selected_sound(self):
        """删除记录"""
        sel = self.sound_tree.selection()
        if not sel: return
        if not messagebox.askyesno("确认", "确定删除选中的提示音配置吗？"): return
        sid = sel[0] # 使用 iid
        if self.app.remove_sound_from_library(sid):
            self.refresh_sound_library()

    def start_event_loop(self):
        """启动异步事件循环"""

        def run_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        self.loop_thread = threading.Thread(target=run_loop, daemon=True)
        self.loop_thread.start()

        # 将 loop 传递给 app
        import time
        # 等待一小会儿确保 loop 已在线程中创建
        for _ in range(10):
            if hasattr(self, 'loop') and self.loop:
                self.app.set_loop(self.loop)
                break
            time.sleep(0.1)

    def start_update_timer(self):
        """启动定时更新"""
        self.update_gui()
        self.update_timer = self.root.after(
            2000, self.start_update_timer
        )  # 每2秒更新一次

    def update_gui(self):
        """更新GUI显示"""
        try:
            # 更新服务器状态
            if self.server_running:
                status = self.app.get_server_status()
                client_count = status.get("client_count", 0)
                if hasattr(self, "client_count_label") and self.client_count_label and self.client_count_label.winfo_exists():
                    self.client_count_label.config(text=f"连接客户端: {client_count}")

                # 更新客户端列表
                self.refresh_clients()

        except Exception as e:
            self.logger.error(f"更新GUI失败: {e}")

    def on_match_event(self, *args, **kwargs):
        """处理服务器事件回调（支持多种事件类型）"""
        try:
            # 解析事件类型
            if len(args) > 0:
                event_type = args[0]
            else:
                event_type = kwargs.get("event_type")

            if event_type == "match_event":
                # 处理匹配事件
                user_name = args[1] if len(args) > 1 else kwargs.get("user_name")
                matched_text = args[2] if len(args) > 2 else kwargs.get("matched_text")
                screenshot_data = args[3] if len(args) > 3 else kwargs.get("screenshot_data")
                
                # 在主线程中更新GUI
                self.root.after(
                    0,
                    self.show_match_notification,
                    user_name,
                    matched_text,
                    screenshot_data,
                )
            
            elif event_type == "client_status_update":
                # 处理客户端状态更新事件（如登录成功）
                client_id = args[1] if len(args) > 1 else kwargs.get("client_id")
                status = args[2] if len(args) > 2 else kwargs.get("status")
                
                self.logger.info(f"收到客户端状态更新: client_id={client_id}, status={status}")
                
                # 在主线程中刷新客户端列表
                self.root.after(0, self.refresh_clients)
            
            else:
                self.logger.warning(f"未知事件类型: {event_type}")
        
        except Exception as e:
            self.logger.error(f"处理事件回调失败: {e}")

    def start_server(self):
        """启动服务器"""
        if self.server_running:
            return

        def start_async():
            try:
                # 设置管理员名称用于广播
                admin_info = getattr(self, "current_admin", {})
                self.app.monitoring_server.admin_name = admin_info.get("display_name") or admin_info.get("user_name") or "未知"

                asyncio.run_coroutine_threadsafe(self.app.start(), self.loop)
                self.server_running = True

                # 更新GUI状态
                self.root.after(0, self._update_server_status, True)

            except Exception as e:
                self.logger.error(f"启动服务器失败: {e}")
                self.root.after(
                    0, lambda: messagebox.showerror("错误", f"启动服务器失败: {e}")
                )

        threading.Thread(target=start_async, daemon=True).start()

    def stop_server(self):
        """停止服务器"""
        if not self.server_running:
            return

        def stop_async():
            try:
                asyncio.run_coroutine_threadsafe(self.app.stop(), self.loop)
                self.server_running = False

                # 更新GUI状态
                self.root.after(0, self._update_server_status, False)

            except Exception as e:
                self.logger.error(f"停止服务器失败: {e}")
                self.root.after(
                    0, lambda: messagebox.showerror("错误", f"停止服务器失败: {e}")
                )

        threading.Thread(target=stop_async, daemon=True).start()

    def _update_server_status(self, running: bool):
        """更新服务器状态显示"""
        if not hasattr(self, "status_label") or not self.status_label or not self.status_label.winfo_exists():
            return

        if running:
            admin_info = getattr(self, "current_admin", {})
            admin_name = admin_info.get("display_name") or admin_info.get("user_name") or "未知"
            self.status_label.config(text=f"服务器运行中 (管理员: {admin_name})", foreground="green")
            if hasattr(self, "start_btn") and self.start_btn and self.start_btn.winfo_exists():
                self.start_btn.config(state=tk.DISABLED)
            if hasattr(self, "stop_btn") and self.stop_btn and self.stop_btn.winfo_exists():
                self.stop_btn.config(state=tk.NORMAL)
        else:
            self.status_label.config(text="服务器未启动", foreground="red")
            if hasattr(self, "start_btn") and self.start_btn and self.start_btn.winfo_exists():
                self.start_btn.config(state=tk.NORMAL)
            if hasattr(self, "stop_btn") and self.stop_btn and self.stop_btn.winfo_exists():
                self.stop_btn.config(state=tk.DISABLED)
            if hasattr(self, "client_count_label") and self.client_count_label and self.client_count_label.winfo_exists():
                self.client_count_label.config(text="连接客户端: 0")

    def refresh_clients(self):
        """刷新客户端列表"""
        try:
            if not hasattr(self, "clients_tree") or not self.clients_tree or not self.clients_tree.winfo_exists():
                return

            # 清空现有项目
            for item in self.clients_tree.get_children():
                self.clients_tree.delete(item)

            if not self.server_running:
                return

            # 获取客户端状态
            status = self.app.get_server_status()
            clients = status.get("connected_clients", [])

            # --- 权限过滤 ---
            current_admin = getattr(self, "current_admin", {})
            role = current_admin.get("role", "admin")
            allowed_depts = current_admin.get("allowed_depts", [])

            # 超级管理员可以看到所有客户端
            if role == "dept_admin" and allowed_depts:
                filtered_clients = []
                for client in clients:
                    user_name = client.get("user_name")
                    
                    # 未登录的客户端部门管理员看不到（因为无法确定部门）
                    if not user_name or user_name == "待登录":
                        continue
                    
                    # 获取用户部门ID
                    try:
                        user_dept_id = self.app.db_manager.get_user_dept_id(user_name)
                    except:
                        continue
                    
                    # 只显示属于该管理员权限范围内的用户
                    if user_dept_id in allowed_depts:
                        filtered_clients.append(client)
                        
                clients = filtered_clients
            # ----------------

            online_count = len(clients)
            monitoring_count = 0

            for client in clients:
                # 格式化显示信息
                user_name = client.get("user_name", "未知用户")
                ip_address = client.get("ip_address", "未知")
                connection_time = client.get("connection_time", "")
                last_activity = client.get("last_activity", "")

                # 时间格式化
                def fmt_time(t_str):
                    if not t_str: return ""
                    try:
                        dt = datetime.fromisoformat(t_str.replace("Z", "+00:00"))
                        return dt.strftime("%H:%M:%S")
                    except: return t_str

                connection_time = fmt_time(connection_time)
                last_activity = fmt_time(last_activity)

                raw_status = client.get("status", "connected")
                if raw_status == "monitoring":
                    status_display = "🟢 正在监控"
                    monitoring_count += 1
                else:
                    status_display = "⚪ 待机中"

                # 插入到树形控件
                self.clients_tree.insert(
                    "",
                    tk.END,
                    values=(
                        user_name,
                        ip_address,
                        connection_time,
                        status_display,
                        last_activity,
                    ),
                    tags=(raw_status,)
                )

            # 更新统计标签
            if hasattr(self, "total_online_label") and self.total_online_label.winfo_exists():
                self.total_online_label.config(text=f"在线总数: {online_count}")
            if hasattr(self, "total_monitoring_label") and self.total_monitoring_label.winfo_exists():
                self.total_monitoring_label.config(text=f"正在监控: {monitoring_count}")

            # 设置标签颜色
            self.clients_tree.tag_configure("monitoring", foreground="#059669")
            self.clients_tree.tag_configure("connected", foreground="#64748b")

        except Exception as e:
            self.logger.error(f"刷新客户端列表失败: {e}")

    def control_client_monitoring(self, enabled: bool):
        """下发监控开关指令"""
        selection = self.clients_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个客户端")
            return

        item = self.clients_tree.item(selection[0])
        client_id = item["values"][0]

        def run_async():
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self.app.toggle_monitoring(client_id, enabled), self.loop
                )
                success = future.result(timeout=5.0)
                if success:
                    cmd_str = "启动" if enabled else "停止"
                    self.root.after(0, lambda: messagebox.showinfo("成功", f"指令已下发: {cmd_str}"))
                else:
                    self.root.after(0, lambda: messagebox.showerror("错误", "指令下发失败"))
            except Exception as e:
                self.logger.error(f"控制客户端失败: {e}")
                self.root.after(0, lambda: messagebox.showerror("错误", f"指令下开失败: {e}"))

        threading.Thread(target=run_async, daemon=True).start()

    def refresh_users(self, page=None):
        """刷新用户列表 (支持高级搜索、筛选和分页)"""
        if not hasattr(self, "users_tree"):
            return

        try:
            if page is not None:
                self.user_page = page

            # 获取当前管理员身份，用于后端权限透传
            admin_role = getattr(self, "current_admin", {}).get("role", "admin")
            allowed_depts = getattr(self, "current_admin", {}).get("allowed_depts", None)

            # 获取过滤参数
            search_name = getattr(self, "user_search_var", tk.StringVar()).get().strip()
            dept_name = getattr(self, "user_filter_dept_var", tk.StringVar(value="全部")).get()
            dept_id = getattr(self, "user_dept_map", {}).get(dept_name) if dept_name != "全部" else None

            role_cn = getattr(self, "user_filter_role_var", tk.StringVar(value="全部")).get()
            role_map = {"普通用户": "user", "管理员": "dept_admin", "超级管理员": "admin"}
            role = role_map.get(role_cn) # "全部" will be None

            status_val = getattr(self, "user_filter_status_var", tk.StringVar(value="全部")).get()
            status = True if status_val == "启用" else (False if status_val == "禁用" else None)

            # 获取总数和数据
            self.user_total_count = self.app.get_users_count(
                admin_role=admin_role, allowed_depts=allowed_depts,
                search_name=search_name, dept_id=dept_id, role=role, status=status
            )
            users = self.app.get_users(
                admin_role=admin_role, allowed_depts=allowed_depts,
                search_name=search_name, dept_id=dept_id, role=role, status=status,
                page=self.user_page, page_size=self.user_page_size
            )

            # 更新 UI 表格
            for item in self.users_tree.get_children():
                self.users_tree.delete(item)

            for u in users:
                status_text = "✅ 启用" if u["is_active"] else "❌ 禁用"
                # 处理时间格式，防止 AttributeError
                created_at_fmt = ""
                if u["created_at"]:
                    if isinstance(u["created_at"], str):
                        created_at_fmt = u["created_at"][:16] # 简单截取
                    else:
                        created_at_fmt = u["created_at"].strftime("%Y-%m-%d %H:%M")

                self.users_tree.insert("", tk.END, iid=u["user_id"], values=(
                    u["user_name"], u["role"], u["display_name"],
                    u["dept_name"], status_text, created_at_fmt
                ))

            # 更新分页标签
            if hasattr(self, "page_info_label"):
                total_pages = max(1, (self.user_total_count + self.user_page_size - 1) // self.user_page_size)
                if self.user_page > total_pages: self.user_page = total_pages
                self.page_info_label.config(text=f"共 {self.user_total_count} 条记录，第 {self.user_page}/{total_pages} 页")

        except Exception as e:
            self.logger.error(f"刷新用户列表失败: {e}")

    def change_user_page(self, delta):
        """翻页逻辑"""
        new_page = getattr(self, "user_page", 1) + delta
        total_pages = max(1, (getattr(self, "user_total_count", 0) + getattr(self, "user_page_size", 20) - 1) // getattr(self, "user_page_size", 20))
        if 1 <= new_page <= total_pages:
            self.refresh_users(page=new_page)

    def reset_user_filters(self):
        """重置搜索条件"""
        if hasattr(self, "user_search_var"): self.user_search_var.set("")
        if hasattr(self, "user_filter_dept_var"): self.user_filter_dept_var.set("全部")
        if hasattr(self, "user_filter_role_var"): self.user_filter_role_var.set("全部")
        if hasattr(self, "user_filter_status_var"): self.user_filter_status_var.set("全部")
        self.refresh_users(page=1)

    def refresh_departments(self):
        """刷新部门列表"""
        if not hasattr(self, "depts_tree"):
            return

        try:
            for item in self.depts_tree.get_children():
                self.depts_tree.delete(item)

            depts = self.app.get_departments()
            # 获取 ID 到名称的映射
            id_to_name = {d["dept_id"]: d["dept_name"] for d in depts}

            for dept in depts:
                p_name = id_to_name.get(dept["parent_id"], "无")
                self.depts_tree.insert("", tk.END, iid=dept["dept_id"], values=(
                    dept["dept_name"],
                    p_name,
                    dept["description"] or "",
                    dept["created_at"].strftime("%Y-%m-%d %H:%M") if dept["created_at"] else ""
                ))
        except Exception as e:
            if hasattr(self, "depts_tree"):
                self.logger.error(f"刷新部门列表失败: {e}")

    def show_add_user_dialog(self):
        """显示添加用户对话框"""
        dialog = UserAddEditDialog(self.root, self.app, self)
        self.root.wait_window(dialog.dialog)
        if dialog.success: self.refresh_users()

    def show_edit_user_dialog(self):
        """显示编辑用户对话框"""
        sel = self.users_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个账号")
            return

        user_id = sel[0]
        # 获取当前用户数据
        users = self.app.get_users()
        user_data = next((u for u in users if u["user_id"] == user_id), None)
        if not user_data: return

        dialog = UserAddEditDialog(self.root, self.app, self, user_data=user_data)
        self.root.wait_window(dialog.dialog)
        if dialog.success: self.refresh_users()

    def show_add_dept_dialog(self):
        """显示添加部门对话框"""
        dialog = DeptAddEditDialog(self.root, self.app, self)
        self.root.wait_window(dialog.dialog)
        if dialog.success: self.refresh_departments()

    def show_edit_dept_dialog(self):
        """显示编辑部门对话框"""
        sel = self.depts_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个部门")
            return

        dept_id = sel[0]
        # 获取当前部门数据
        depts = self.app.get_departments()
        dept_data = next((d for d in depts if d["dept_id"] == dept_id), None)
        if not dept_data: return

        dialog = DeptAddEditDialog(self.root, self.app, self, dept_data=dept_data)
        self.root.wait_window(dialog.dialog)
        if dialog.success: self.refresh_departments()

    def delete_selected_dept(self):
        """删除选中部门"""
        sel = self.depts_tree.selection()
        if not sel:
            messagebox.showwarning("警告", "请选择要删除的部门")
            return

        if not messagebox.askyesno("确认", "确定要删除选中的部门吗？\n注意：包含子部门或用户的部门可能无法删除"):
            return

        if self.app.delete_department(sel[0]):
            self.refresh_departments()
        else:
            messagebox.showerror("错误", "删除失败，请检查部门是否为空")

    def delete_selected_users(self):
        """删除选中的用户"""
        selection = self.users_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请选择要删除的用户")
            return

        if not messagebox.askyesno("确认", "确定要删除选中的用户吗？"):
            return

        user_ids = list(selection) # 使用 iid 直接作为 user_id

        # 获取当前管理员信息
        current_admin = getattr(self, "current_admin", {})
        current_admin_role = current_admin.get("role", "admin")
        allowed_depts = current_admin.get("allowed_depts", [])

        count = self.app.delete_users(user_ids, current_admin_role=current_admin_role, allowed_depts=allowed_depts)
        messagebox.showinfo("提示", f"成功删除 {count} 个用户")
        self.refresh_users()

    def send_test_message(self):
        """发送测试消息"""
        messagebox.showinfo("提示", "这是一个测试消息")

    def select_alert_sound(self):
        """选择提示音文件"""
        filename = filedialog.askopenfilename(
            title="选择提示音",
            filetypes=[("音频文件", "*.wav *.mp3"), ("所有文件", "*.*")]
        )
        if filename:
            self.alert_sound_var.set(filename)

    def on_file_drop(self, files):
        """处理文件拖拽事件"""
        if not files:
            return

        try:
            # windnd 返回的是字节流列表
            file_path = files[0].decode('gbk')

            # 检查是否为音频文件
            if file_path.lower().endswith(('.wav', '.mp3')):
                # 切换到配置管理的选项卡 (如果需要)
                # self.notebook.select(...)
                self.alert_sound_var.set(file_path)
                self.logger.info(f"通过拖拽自动设置提示音: {file_path}")
            else:
                messagebox.showwarning("警告", "仅支持 .wav 或 .mp3 格式的音频文件")
        except Exception as e:
            self.logger.error(f"处理拖拽文件失败: {e}")

    def show_add_rule_dialog(self):
        """显示添加规则对话框"""
        dialog = RuleAddEditDialog(self.root, self.app, self)
        self.root.wait_window(dialog.dialog)
        if dialog.success:
            self.refresh_monitor_config()

    def show_edit_rule_dialog(self):
        """显示编辑规则对话框"""
        selection = self.monitor_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要编辑的规则")
            return

        text_id = selection[0]
        # 获取规则详情 (通过 IID 获取 Treeview 的 values)
        item = self.monitor_tree.item(text_id)
        values = item["values"]

        # 匹配类型需要把中文转回英文以获取索引
        rule_data = {
            "id": text_id,
            "text": values[0],
            "match_type": values[1],
            "status": values[2],
            "alert_sound": values[3]
        }

        dialog = RuleAddEditDialog(self.root, self.app, self, rule_data)
        self.root.wait_window(dialog.dialog)
        if dialog.success:
            self.refresh_monitor_config()

    def start_update_timer(self):
        """启动定时更新"""
        self._update_loop()

    def _update_loop(self):
        """定时更新循环"""
        try:
            if self.server_running:
                # 只有当当前视图是"客户端状态"时才频繁刷新列表
                if self.current_view == "clients":
                     self.refresh_clients()

                # 更新状态栏统计信息
                self._update_status_bar()
        except Exception as e:
            pass # 避免定时器错误刷屏
        finally:
            # 每2秒刷新一次
            if self.root:
                self.root.after(2000, self._update_loop)

    def _update_status_bar(self):
        """更新状态栏信息"""
        try:
            if hasattr(self, "client_count_label") and self.client_count_label.winfo_exists():
                count = self.app.get_server_status().get("client_count", 0)
                self.client_count_label.config(text=f"连接客户端: {count}")
        except: pass

    def add_monitor_text(self):
        """添加监控文字 (过时模式, 保留防止报错)"""
        pass

    def remove_monitor_text(self):
        """删除监控文字"""
        selection = self.monitor_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要删除的监控文字")
            return

        text_id = selection[0]

        try:
            success = self.app.remove_monitor_text(text_id)
            if success:
                self.refresh_monitor_config()
                messagebox.showinfo("成功", "监控文字删除成功")
            else:
                messagebox.showerror("错误", "删除监控文字失败")
        except Exception as e:
            messagebox.showerror("错误", f"删除监控文字失败: {e}")

    def refresh_monitor_config(self):
        """刷新监控配置显示"""
        try:
            if not hasattr(self, "monitor_tree"):
                return

            # 清空现有项目
            for item in self.monitor_tree.get_children():
                self.monitor_tree.delete(item)

            # 获取配置
            config = self.app.config
            monitor_texts = config.get("monitor", {}).get("texts", [])

            for text_config in monitor_texts:
                text_id = text_config.get("id", "")
                text = text_config.get("text", "")
                match_type_en = text_config.get("match_type", "contains")
                match_type = self.match_types_rev.get(match_type_en, match_type_en)

                is_enabled = text_config.get("enabled", True)
                status = "启用" if is_enabled else "禁用"
                alert_sound = text_config.get("alert_sound", "默认") or "默认"

                self.monitor_tree.insert(
                    "", tk.END, iid=text_id, values=(text, match_type, status, alert_sound)
                )

        except Exception as e:
            self.logger.error(f"刷新监控配置失败: {e}")

    def refresh_logs(self):
        """刷新日志显示"""
        try:
            if not hasattr(self, "log_text"):
                return

            # 这里应该从日志文件读取最新日志
            # 暂时显示示例日志
            self.log_text.config(state=tk.NORMAL)
            self.log_text.insert(
                tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] 日志刷新\n"
            )
            self.log_text.config(state=tk.DISABLED)
            self.log_text.see(tk.END)
        except Exception as e:
            self.logger.error(f"刷新日志失败: {e}")

    def clear_log_display(self):
        """清空日志显示"""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    def save_logs(self):
        """保存日志到文件"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            )
            if filename:
                content = self.log_text.get(1.0, tk.END)
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(content)
                messagebox.showinfo("成功", "日志保存成功")
        except Exception as e:
            messagebox.showerror("错误", f"保存日志失败: {e}")

    def show_match_notification(
        self, user_name: str, matched_text: str, screenshot_data: bytes
    ):
        """显示匹配通知"""
        try:
            # 更新通知标签
            notification_text = f"用户：{user_name} - 匹配文字：{matched_text}"
            self.notification_label.config(text=notification_text, foreground="red")

            # 显示截图
            if screenshot_data:
                self.display_screenshot(screenshot_data)
                self.screenshot_data = screenshot_data
                self.current_user_name = user_name
                self.current_matched_text = matched_text
                self.current_timestamp = datetime.now()
                self.download_btn.config(state=tk.NORMAL)

            # 切换到截图选项卡
            self.notebook.select(3)  # 截图查看选项卡

        except Exception as e:
            self.logger.error(f"显示匹配通知失败: {e}")

    def display_screenshot(self, screenshot_data: bytes):
        """显示截图"""
        try:
            # 解码截图数据
            if isinstance(screenshot_data, str):
                # Base64编码的数据
                screenshot_data = base64.b64decode(screenshot_data)

            # 打开图像
            image = Image.open(io.BytesIO(screenshot_data))

            # 调整图像大小以适应显示
            canvas_width = self.screenshot_canvas.winfo_width()
            canvas_height = self.screenshot_canvas.winfo_height()

            if canvas_width > 1 and canvas_height > 1:
                # 计算缩放比例
                scale_x = canvas_width / image.width
                scale_y = canvas_height / image.height
                scale = min(scale_x, scale_y, 1.0)  # 不放大，只缩小

                if scale < 1.0:
                    new_width = int(image.width * scale)
                    new_height = int(image.height * scale)
                    image = image.resize(
                        (new_width, new_height), Image.Resampling.LANCZOS
                    )

            # 转换为Tkinter可用的格式
            self.current_screenshot = ImageTk.PhotoImage(image)

            # 清空Canvas并显示图像
            self.screenshot_canvas.delete("all")
            self.screenshot_canvas.create_image(
                0, 0, anchor=tk.NW, image=self.current_screenshot
            )

            # 更新滚动区域
            self.screenshot_canvas.configure(
                scrollregion=self.screenshot_canvas.bbox("all")
            )

        except Exception as e:
            self.logger.error(f"显示截图失败: {e}")
            messagebox.showerror("错误", f"显示截图失败: {e}")

    def download_screenshot(self):
        """下载截图"""
        if not self.screenshot_data:
            messagebox.showwarning("警告", "没有可下载的截图")
            return

        try:
            # 生成文件名
            timestamp_str = self.current_timestamp.strftime("%Y%m%d%H%M%S")
            safe_user_name = sanitize_filename(
                getattr(self, "current_user_name", "未知用户")
            )
            safe_matched_text = sanitize_filename(
                getattr(self, "current_matched_text", "匹配文字")
            )
            default_filename = (
                f"{safe_user_name}_{safe_matched_text}_{timestamp_str}.png"
            )

            filename = filedialog.asksaveasfilename(
                initialname=default_filename,
                defaultextension=".png",
                filetypes=[("PNG文件", "*.png"), ("所有文件", "*.*")],
            )

            if filename:
                with open(filename, "wb") as f:
                    f.write(self.screenshot_data)
                messagebox.showinfo("成功", "截图下载成功")

        except Exception as e:
            messagebox.showerror("错误", f"下载截图失败: {e}")

    def clear_screenshot(self):
        """清空截图显示"""
        self.screenshot_canvas.delete("all")
        self.current_screenshot = None
        self.screenshot_data = None
        self.notification_label.config(text="暂无匹配通知", foreground="gray")
        self.download_btn.config(state=tk.DISABLED)

    def search_history(self):
        """搜索历史记录"""
        try:
            user_name = self.filter_user_var.get().strip() or None
            match_type = self.filter_type_var.get().strip() or None

            # 获取历史记录
            records = self.app.history_manager.search_records(
                user_name=user_name, match_type=match_type, limit=100
            )

            # 清空现有项目
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)

            # 显示搜索结果
            for record in records:
                timestamp_str = record.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                self.history_tree.insert(
                    "",
                    tk.END,
                    values=(
                        timestamp_str,
                        record.user_name,
                        (
                            record.matched_text[:50] + "..."
                            if len(record.matched_text) > 50
                            else record.matched_text
                        ),
                        record.match_type,
                        "查看详情",
                    ),
                )

        except Exception as e:
            self.logger.error(f"搜索历史记录失败: {e}")
            messagebox.showerror("错误", f"搜索历史记录失败: {e}")

    def clear_history_filter(self):
        """清空历史记录筛选条件"""
        self.filter_user_var.set("")
        self.filter_type_var.set("")
        self.refresh_history()

    def refresh_history(self):
        """刷新历史记录"""
        try:
            if not hasattr(self, "history_tree"):
                return

            # 获取最新的历史记录
            records = self.app.history_manager.get_all_records(limit=100)

            # 清空现有项目
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)

            # 显示记录
            for record in records:
                timestamp_str = record.timestamp.strftime("%Y-%m-%d %H:%M:%S")
                self.history_tree.insert(
                    "",
                    tk.END,
                    values=(
                        timestamp_str,
                        record.user_name,
                        (
                            record.matched_text[:50] + "..."
                            if len(record.matched_text) > 50
                            else record.matched_text
                        ),
                        record.match_type,
                        "查看详情",
                    ),
                )

        except Exception as e:
            self.logger.error(f"刷新历史记录失败: {e}")

    def show_history_detail(self, event=None):
        """显示历史记录详情"""
        selection = self.history_tree.selection()
        if not selection:
            return

        # 这里应该显示详细的历史记录信息，包括完整截图
        messagebox.showinfo("信息", "历史记录详情功能待完善")

    def export_history(self):
        """导出历史记录"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV文件", "*.csv"), ("所有文件", "*.*")],
            )
            if filename:
                # 获取所有记录
                records = self.app.history_manager.get_all_records(limit=1000)

                import csv

                with open(filename, "w", newline="", encoding="utf-8") as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(
                        [
                            "时间",
                            "用户姓名",
                            "匹配文字",
                            "原始文字",
                            "匹配类型",
                            "客户端ID",
                            "IP地址",
                        ]
                    )

                    for record in records:
                        writer.writerow(
                            [
                                record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                                record.user_name,
                                record.matched_text,
                                record.original_text,
                                record.match_type,
                                record.client_id,
                                record.ip_address,
                            ]
                        )

                messagebox.showinfo("成功", "历史记录导出成功")

        except Exception as e:
            messagebox.showerror("错误", f"导出历史记录失败: {e}")

    def show_audio_config(self):
        """显示音频配置对话框"""
        AudioConfigDialog(self.root, self.app.audio_notifier)

    def show_server_config(self):
        """显示服务器配置对话框"""
        ServerConfigDialog(self.root, self.app)

    def show_about(self):
        """显示关于对话框"""
        messagebox.showinfo(
            "关于", "屏幕监控服务器 v1.0\n\n基于Python和Tkinter开发的分布式屏幕监控系统"
        )

    def on_closing(self):
        """窗口关闭事件"""
        if self.server_running:
            if messagebox.askokcancel("退出", "服务器正在运行，确定要退出吗？"):
                self.stop_server()
                self.root.after(1000, self._force_quit)  # 1秒后强制退出
        else:
            self._force_quit()

    def _force_quit(self):
        """强制退出"""
        try:
            if self.update_timer:
                self.root.after_cancel(self.update_timer)

            if self.loop and self.loop.is_running():
                self.loop.call_soon_threadsafe(self.loop.stop)

            self.root.quit()
            self.root.destroy()
        except:
            pass

    def run(self):
        """运行GUI"""
        print("正在启动 GUI 界面...")
        self.logger.info("创建 GUI 界面...")
        if not self.create_gui():
            try:
                if self.root:
                    self.root.destroy()
            except Exception:
                pass
            return

        # 暂时不隐藏主窗口，排查闪退/不显示问题
        # self.root.withdraw()
        self.root.update()

        self.logger.info("登录成功，进入主界面")
        self.root.deiconify()
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self._force_quit()
            self._force_quit()



class AudioConfigDialog:
    """音频配置对话框"""

    def __init__(self, parent, audio_notifier):
        self.audio_notifier = audio_notifier

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("音频设置")
        self.dialog.geometry("400x300")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.create_widgets()
        self.load_config()

    def create_widgets(self):
        """创建控件"""
        # 启用/禁用
        enable_frame = ttk.Frame(self.dialog)
        enable_frame.pack(fill=tk.X, padx=10, pady=5)

        self.enabled_var = tk.BooleanVar()
        ttk.Checkbutton(
            enable_frame, text="启用音频通知", variable=self.enabled_var
        ).pack(side=tk.LEFT)

        # 音量设置
        volume_frame = ttk.LabelFrame(self.dialog, text="音量设置")
        volume_frame.pack(fill=tk.X, padx=10, pady=5)

        self.volume_var = tk.IntVar()
        volume_scale = ttk.Scale(
            volume_frame,
            from_=0,
            to=100,
            variable=self.volume_var,
            orient=tk.HORIZONTAL,
        )
        volume_scale.pack(fill=tk.X, padx=5, pady=5)

        self.volume_label = ttk.Label(volume_frame, text="音量: 50%")
        self.volume_label.pack()

        volume_scale.configure(command=self.update_volume_label)

        # 通知间隔
        interval_frame = ttk.LabelFrame(self.dialog, text="通知间隔")
        interval_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(interval_frame, text="间隔时间(秒):").pack(side=tk.LEFT, padx=5)
        self.interval_var = tk.IntVar()
        ttk.Spinbox(
            interval_frame, from_=0, to=60, textvariable=self.interval_var, width=10
        ).pack(side=tk.LEFT, padx=5)

        # 测试按钮
        test_frame = ttk.Frame(self.dialog)
        test_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Button(test_frame, text="测试音频", command=self.test_audio).pack(
            side=tk.LEFT, padx=5
        )

        # 按钮
        btn_frame = ttk.Frame(self.dialog)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        ttk.Button(btn_frame, text="确定", command=self.save_config).pack(
            side=tk.RIGHT, padx=5
        )
        ttk.Button(btn_frame, text="取消", command=self.dialog.destroy).pack(
            side=tk.RIGHT, padx=5
        )

    def load_config(self):
        """加载配置"""
        config = self.audio_notifier.get_config()
        self.enabled_var.set(config.get("enabled", True))
        self.volume_var.set(config.get("volume", 50))
        self.interval_var.set(config.get("notification_interval", 5))
        self.update_volume_label()

    def update_volume_label(self, value=None):
        """更新音量标签"""
        volume = self.volume_var.get()
        self.volume_label.config(text=f"音量: {volume}%")

    def test_audio(self):
        """测试音频"""
        self.audio_notifier.test_audio()

    def save_config(self):
        """保存配置"""
        config = {
            "enabled": self.enabled_var.get(),
            "volume": self.volume_var.get(),
            "notification_interval": self.interval_var.get(),
        }
        self.audio_notifier.update_config(config)
        messagebox.showinfo("成功", "音频配置保存成功")
        self.dialog.destroy()


class ServerConfigDialog:
    """服务器配置对话框"""

    def __init__(self, parent, app):
        self.app = app

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("服务器设置")
        self.dialog.geometry("400x250")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.create_widgets()
        self.load_config()

    def create_widgets(self):
        """创建控件"""
        # 服务器地址
        addr_frame = ttk.LabelFrame(self.dialog, text="服务器地址")
        addr_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(addr_frame, text="主机:").grid(
            row=0, column=0, sticky=tk.W, padx=5, pady=2
        )
        self.host_var = tk.StringVar()
        ttk.Entry(addr_frame, textvariable=self.host_var, width=20).grid(
            row=0, column=1, padx=5, pady=2
        )

        ttk.Label(addr_frame, text="端口:").grid(
            row=1, column=0, sticky=tk.W, padx=5, pady=2
        )
        self.port_var = tk.IntVar()
        ttk.Spinbox(
            addr_frame, from_=1000, to=65535, textvariable=self.port_var, width=20
        ).grid(row=1, column=1, padx=5, pady=2)

        # 连接限制
        limit_frame = ttk.LabelFrame(self.dialog, text="连接限制")
        limit_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(limit_frame, text="最大客户端数:").grid(
            row=0, column=0, sticky=tk.W, padx=5, pady=2
        )
        self.max_clients_var = tk.IntVar()
        ttk.Spinbox(
            limit_frame, from_=1, to=100, textvariable=self.max_clients_var, width=20
        ).grid(row=0, column=1, padx=5, pady=2)

        # 按钮
        btn_frame = ttk.Frame(self.dialog)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        ttk.Button(btn_frame, text="确定", command=self.save_config).pack(
            side=tk.RIGHT, padx=5
        )
        ttk.Button(btn_frame, text="取消", command=self.dialog.destroy).pack(
            side=tk.RIGHT, padx=5
        )

    def load_config(self):
        """加载配置"""
        config = self.app.config
        server_config = config.get("server", {})

        self.host_var.set(server_config.get("host", "0.0.0.0"))
        self.port_var.set(server_config.get("port", 8765))
        self.max_clients_var.set(server_config.get("max_clients", 10))

    def save_config(self):
        """保存配置"""
        try:
            config = self.app.config.copy()
            if "server" not in config:
                config["server"] = {}

            config["server"]["host"] = self.host_var.get()
            config["server"]["port"] = self.port_var.get()
            config["server"]["max_clients"] = self.max_clients_var.get()

            # 异步更新配置
            asyncio.run_coroutine_threadsafe(
                self.app.update_config(config),
                (
                    self.app.loop
                    if hasattr(self.app, "loop")
                    else asyncio.get_event_loop()
                ),
            )

            messagebox.showinfo("成功", "服务器配置保存成功\n重启服务器后生效")
            self.dialog.destroy()

        except Exception as e:
            messagebox.showerror("错误", f"保存配置失败: {e}")


class LoginDialog:
    """登录对话框"""

    def __init__(self, parent, app: ServerApplication, gui=None):
        self.app = app
        self.gui = gui
        self.success = False
        self.user_info = None

        try:
            logging.getLogger("server.gui").info("正在创建登录对话框窗口...")
            self.dialog = tk.Toplevel(parent)
            self.dialog.title("管理后台登录")
            width, height = 400, 520
            self.dialog.geometry(f"{width}x{height}")
            self.dialog.resizable(False, False)

            self.dialog.withdraw() # 暂时隐藏以计算位置

            # 动态居中显示
            self.dialog.update_idletasks()

            # 使用硬编码的预计尺寸计算
            ww, wh = width, height

            # 计算屏幕居中位置
            screen_width = self.dialog.winfo_screenwidth()
            screen_height = self.dialog.winfo_screenheight()

            # 优先相对于父窗口居中 (如果父窗口可见)
            if parent and parent.winfo_viewable():
                pw, ph = parent.winfo_width(), parent.winfo_height()
                px, py = parent.winfo_rootx(), parent.winfo_rooty()
                x = px + (pw - ww) // 2
                y = py + (ph - wh) // 2
            else:
                x = (screen_width - ww) // 2
                y = (screen_height - wh) // 2

            # 增加对极端情况的检查，防止坐标为负(虽然在此分辨率下少见)
            x = max(0, x)
            y = max(0, y)

            self.dialog.geometry(f"+{int(x)}+{int(y)}")
            self.dialog.deiconify() # 恢复显示

            self.dialog.transient(parent)
            self.dialog.deiconify() # 强制显示
            self.dialog.lift()
            self.dialog.focus_force()
            self.dialog.grab_set()
            self.dialog.update() # 确保渲染

            # 加载记住的密码
            self.remember_var = tk.BooleanVar(value=False)
            self.saved_config = self.app.config_manager.load_user_config()
            self.saved_user = self.saved_config.get("last_login", {})
            if self.saved_user.get("remember"):
                self.remember_var.set(True)

            logging.getLogger("server.gui").info("正在初始化登录界面控件...")
            self.create_widgets()
            logging.getLogger("server.gui").info("登录对话框准备就绪")

            # 确保窗口关闭时能正确返回
            self.dialog.protocol("WM_DELETE_WINDOW", self.on_cancel)
        except Exception as e:
            logging.getLogger("server.gui").error(f"初始化登录对话框失败: {e}")
            raise

    def on_cancel(self):
        """取消登录"""
        logging.getLogger("server.gui").info("用户关闭了登录窗口")
        self.dialog.destroy()

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        """绘制带圆角的矩形"""
        # 使用更多的控制点来让 smooth=True 效果更好
        points = [
            x1+radius, y1, x1+radius, y1,
            x2-radius, y1, x2-radius, y1,
            x2, y1, x2, y1+radius, x2, y1+radius,
            x2, y2-radius, x2, y2-radius,
            x2, y2, x2-radius, y2, x2-radius, y2,
            x1+radius, y2, x1+radius, y2,
            x1, y2, x1, y2-radius, x1, y2-radius,
            x1, y1+radius, x1, y1+radius,
            x1, y1
        ]
        return canvas.create_polygon(points, **kwargs, smooth=True)

    def _create_rounded_entry(self, parent, x, y, width, height, font, initial_text="", show=None, colors=None):
        """创建一个圆角输入框组合"""
        canvas = tk.Canvas(parent, width=width, height=height, bg=colors["white"], highlightthickness=0, bd=0)
        canvas.place(x=x, y=y)

        # 绘制背景圆角矩形 (带边框)
        self._draw_rounded_rect(canvas, 1, 1, width-2, height-2, 12, fill=colors["white"], outline="#e0e0e0", width=1)

        # 放置真实的 Entry
        entry = tk.Entry(canvas, font=font, bd=0, bg=colors["white"], show=show,
                        highlightthickness=0, insertbackground=colors["primary"])
        # 在 Canvas 中居中放置 Entry，稍微偏移一点留白
        canvas.create_window(width//2, height//2, window=entry, width=width-24)

        # 绑定焦点事件来改变边框颜色
        def on_focus_in(e):
            self._draw_rounded_rect(canvas, 1, 1, width-2, height-2, 12, fill=colors["white"], outline=colors["primary"], width=1)
        def on_focus_out(e):
            self._draw_rounded_rect(canvas, 1, 1, width-2, height-2, 12, fill=colors["white"], outline="#e0e0e0", width=1)

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)

        if initial_text:
            entry.insert(0, initial_text)
        return entry

    def create_widgets(self):
        """创建现代感登录控件 (超柔和圆角版)"""
        try:
            # 获取样式配置
            colors = self.gui.colors if self.gui and hasattr(self.gui, "colors") else {
                "bg": "#f8f9fa", "primary": "#3D5AFE", "white": "#ffffff", "primary_hover": "#2979FF",
                "text": "#333333", "text_secondary": "#70757a"
            }
            fonts = self.gui.fonts if self.gui and hasattr(self.gui, "fonts") else {
                "title": ("Microsoft YaHei", 18, "bold"),
                "normal": ("Microsoft YaHei", 10),
                "small": ("Microsoft YaHei", 9),
                "button": ("Microsoft YaHei", 11, "bold")
            }

            self.dialog.configure(bg=colors["bg"])

            # 使用 Canvas 绘制主卡片和阴影
            main_canvas = tk.Canvas(self.dialog, bg=colors["bg"], highlightthickness=0)
            main_canvas.pack(fill=tk.BOTH, expand=True)

            # 渲染更加平滑对称的阴影效果
            for i in range(12, 0, -1):
                c_val = min(255, 235 + i)
                sh_color = "#%02x%02x%02x" % (c_val, c_val, min(255, c_val + 2))
                self._draw_rounded_rect(main_canvas, 15-i//2, 15-i//2, 385+i//2, 515+i//2, 24+i, fill=sh_color, outline="")

            # 主卡片 (白色背景)
            self._draw_rounded_rect(main_canvas, 15, 15, 385, 515, 24, fill=colors["white"], outline="#f1f3f4")

            # 顶部装饰条或图标空间
            main_canvas.create_oval(175, 45, 225, 95, fill=colors["bg"], outline="")
            main_canvas.create_text(200, 70, text="🔒", font=("Segoe UI Symbol", 20))

            # 标题与描述 (略微下移以避开圆角边缘)
            main_canvas.create_text(200, 130, text="管理系统登录", font=fonts["title"], fill=colors["text"])
            main_canvas.create_text(200, 160, text="安全连接已建立，请输入凭据", font=fonts["small"], fill=colors["text_secondary"])

            # 布局起点
            start_y = 210

            # 账号 Label
            main_canvas.create_text(40, start_y, text="管理员账号", font=fonts["small"], anchor=tk.W, fill=colors["text_secondary"])
            # 账号输入框 (圆角)
            self.user_entry = self._create_rounded_entry(main_canvas, 40, start_y+10, 320, 45, fonts["normal"],
                                                       initial_text=self.saved_user.get("username", "admin"),
                                                       colors=colors)

            # 密码 Label
            mid_y = start_y + 80
            main_canvas.create_text(40, mid_y, text="登录密码", font=fonts["small"], anchor=tk.W, fill=colors["text_secondary"])
            # 密码输入框 (圆角)
            initial_pwd = self.saved_user.get("password", "") if self.saved_user.get("remember") else ""
            self.pwd_entry = self._create_rounded_entry(main_canvas, 40, mid_y+10, 320, 45, fonts["normal"],
                                                      initial_text=initial_pwd, show="*",
                                                      colors=colors)
            self.pwd_entry.bind("<Return>", lambda e: self.on_login())

            # 记住密码和选项区域
            opt_y = mid_y + 70
            remember_frame = tk.Frame(main_canvas, bg=colors["white"])
            main_canvas.create_window(40, opt_y, window=remember_frame, anchor=tk.W)

            # 自定义 Checkbutton 样式适配
            remember_cb = ttk.Checkbutton(remember_frame, text="记住密码", variable=self.remember_var, style="TCheckbutton")
            remember_cb.pack(side=tk.LEFT)

            # 登录按钮 (圆角封装)
            btn_y = opt_y + 50
            btn_canvas = tk.Canvas(main_canvas, width=320, height=50, bg=colors["white"], highlightthickness=0, cursor="hand2")
            main_canvas.create_window(200, btn_y + 25, window=btn_canvas)

            def draw_btn(color):
                btn_canvas.delete("all")
                self._draw_rounded_rect(btn_canvas, 0, 0, 320, 50, 15, fill=color, outline="")
                btn_canvas.create_text(160, 25, text="立 即 登 录", font=fonts["button"], fill="white")

            draw_btn(colors["primary"])

            # 按钮交互
            btn_canvas.bind("<Enter>", lambda e: draw_btn(colors["primary_hover"]))
            btn_canvas.bind("<Leave>", lambda e: draw_btn(colors["primary"]) )
            btn_canvas.bind("<Button-1>", lambda e: self.on_login())

            # 底部备案或版本提示
            main_canvas.create_text(200, 440, text="© 2026 ScreenGuard Pro 监控系统", font=("Segoe UI", 8), fill="#bdc1c6")

        except Exception as e:
            logging.getLogger("server.gui").error(f"创建登录控件失败: {e}")
            import traceback
            logging.getLogger("server.gui").error(traceback.format_exc())
            raise

    def on_login(self):
        """处理登录逻辑"""
        username = self.user_entry.get().strip()
        password = self.pwd_entry.get().strip()

        if not username or not password:
            messagebox.showwarning("警告", "请输入账号和密码", parent=self.dialog)
            return

        # 调用数据库校验
        user = self.app.db_manager.verify_user(username, password)
        if user:
            # 只有 admin 角色可以登录服务端
            if user.get("role") == "admin":
                self.success = True
                self.user_info = user

                # 处理记住密码
                user_config = self.saved_config
                if self.remember_var.get():
                    user_config["last_login"] = {
                        "username": username,
                        "password": password,
                        "remember": True
                    }
                else:
                    user_config["last_login"] = {
                        "username": username,
                        "remember": False
                    }
                self.app.config_manager.save_user_config(user_config)

                # 登录成功提示
                display_name = user.get("display_name") or username
                messagebox.showinfo("登录成功", f"欢迎回来，{display_name}！", parent=self.dialog)

                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "权限不足：只有管理员可以登录后台", parent=self.dialog)
        else:
            messagebox.showerror("错误", "账号或密码错误", parent=self.dialog)


class UserAddEditDialog:
    """账号新增/编辑对话框 - 旗舰圆角版"""
    def __init__(self, parent, app, gui, user_data=None):
        self.parent = parent
        self.app = app
        self.gui = gui
        self.user_data = user_data # 如果有数据则是编辑模式
        self.success = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("账号资料编辑" if user_data else "新增系统账号")

        width, height = 480, 820
        self.dialog.geometry(f"{width}x{height}")
        self.dialog.resizable(True, True)
        self.dialog.transient(parent)

        if parent and parent.winfo_viewable():
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
            self.dialog.geometry(f"+{px+(pw-width)//2}+{py+(ph-height)//2}")

        self.dialog.configure(bg="#f8f9fa")
        self.dialog.focus_force()
        self.dialog.grab_set()

        self.create_widgets()

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        points = [x1+radius, y1, x1+radius, y1, x2-radius, y1, x2-radius, y1, x2, y1, x2, y1+radius, x2, y1+radius,
                  x2, y2-radius, x2, y2-radius, x2, y2, x2-radius, y2, x2-radius, y2, x1+radius, y2, x1+radius, y2,
                  x1, y2, x1, y2-radius, x1, y2-radius, x1, y1+radius, x1, y1+radius, x1, y1]
        return canvas.create_polygon(points, **kwargs, smooth=True)


    def create_widgets(self):
        self.colors = self.gui.colors
        self.fonts = self.gui.fonts

        self.main_canvas = tk.Canvas(self.dialog, bg="#f8f9fa", highlightthickness=0)
        self.main_canvas.pack(fill=tk.BOTH, expand=True)

        # 绑定调整大小事件
        self.main_canvas.bind("<Configure>", self._on_resize)

        # --- 1. 初始化所有控件 (不放置) ---

        # 用户名
        self.user_entry = tk.Entry(self.main_canvas, font=self.fonts["normal"], bd=0, bg="white",
                                 highlightthickness=0, insertbackground=self.colors["primary"])
        self.user_entry.insert(0, self.user_data["user_name"] if self.user_data else "")
        if self.user_data: self.user_entry.config(state="disabled", disabledbackground="white")

        # 密码
        self.pwd_entry = tk.Entry(self.main_canvas, font=self.fonts["normal"], bd=0, bg="white", show="*",
                                highlightthickness=0, insertbackground=self.colors["primary"])

        # 显示名称
        self.display_entry = tk.Entry(self.main_canvas, font=self.fonts["normal"], bd=0, bg="white",
                                    highlightthickness=0, insertbackground=self.colors["primary"])
        if self.user_data: self.display_entry.insert(0, self.user_data["display_name"] or "")

        # 角色
        self.role_var = tk.StringVar(value="普通用户")
        self.role_combo = ttk.Combobox(self.main_canvas, textvariable=self.role_var,
                                     values=["超级管理员", "管理员", "普通用户"],
                                     state="readonly", font=self.fonts["normal"], style="Premium.TCombobox")
        self.role_combo.bind("<<ComboboxSelected>>", self._on_role_changed_event) # 改名避免冲突

        role_map_rev = {"user": "普通用户", "dept_admin": "管理员", "admin": "超级管理员"}
        if self.user_data: self.role_var.set(role_map_rev.get(self.user_data["role"], "普通用户"))

        # 部门数据准备
        depts = self.app.get_departments()
        self.dept_map = {d["dept_name"]: d["dept_id"] for d in depts}
        self.dept_list = list(self.dept_map.keys())

        # 部门单选
        self.dept_var = tk.StringVar()
        self.dept_combo = ttk.Combobox(self.main_canvas, textvariable=self.dept_var, values=self.dept_list,
                                       state="readonly", font=self.fonts["normal"], style="Premium.TCombobox")
        if self.user_data and self.user_data.get("dept_name"):
            self.dept_var.set(self.user_data["dept_name"])
        elif self.dept_list:
            self.dept_var.set(self.dept_list[0])

        # 部门多选
        self.dept_listbox = tk.Listbox(self.main_canvas, selectmode=tk.MULTIPLE, font=self.fonts["small"],
                                       bg="white", relief=tk.FLAT, highlightthickness=0, activestyle="none")
        for dept_name in self.dept_list:
            self.dept_listbox.insert(tk.END, dept_name)

        if self.user_data and self.user_data.get("allowed_depts"):
            for i, dept_name in enumerate(self.dept_list):
                if self.dept_map[dept_name] in self.user_data["allowed_depts"]:
                    self.dept_listbox.selection_set(i)

        # 状态
        self.status_var = tk.BooleanVar(value=self.user_data["is_active"] if self.user_data else True)
        self.status_check = tk.Checkbutton(self.main_canvas, text="启用该账号", variable=self.status_var,
                                          bg="white", activebackground="white", font=self.fonts["small"])

        # 确认按钮 (Canvas)
        self.confirm_btn_canvas = tk.Canvas(self.main_canvas, bg="white", highlightthickness=0, cursor="hand2")
        self.confirm_btn_canvas.bind("<Enter>", lambda e: self._draw_btn(self.colors["primary_hover"]))
        self.confirm_btn_canvas.bind("<Leave>", lambda e: self._draw_btn(self.colors["primary"]))
        self.confirm_btn_canvas.bind("<Button-1>", lambda e: self.on_confirm())

        # 返回按钮
        self.back_btn = tk.Button(self.main_canvas, text="返 回", command=self.dialog.destroy, bg="white", fg="#70757a",
                                font=("Microsoft YaHei", 9), relief="flat", bd=0)

        # 初始布局计算
        self.after_id = None

    def _on_resize(self, event):
        if self.after_id:
            self.dialog.after_cancel(self.after_id)
        self.after_id = self.dialog.after(50, self._layout_ui)

    def _on_role_changed_event(self, event):
        """角色变更，触发重绘"""
        self._layout_ui()

    def _draw_btn(self, color, w=None, h=None):
        self.confirm_btn_canvas.delete("all")
        if w is None:
            w = self.confirm_btn_canvas.winfo_width()
        if h is None:
            h = self.confirm_btn_canvas.winfo_height()

        # 避免无效绘图
        if w <= 1 or h <= 1:
            return

        # 按钮也是圆角
        self._draw_rounded_rect(self.confirm_btn_canvas, 0, 0, w, h, 10, fill=color, outline="")
        self.confirm_btn_canvas.create_text(w//2, h//2, text="提 交 保 存" if self.user_data else "确 定 创 建",
                                          font=self.fonts["button"], fill="white")

    def _layout_ui(self):
        """响应式布局核心逻辑"""
        w = self.main_canvas.winfo_width()
        h = self.main_canvas.winfo_height()
        if w < 100 or h < 100: return

        self.main_canvas.delete("all")

        # 1. 背景卡片 (居中，宽度占比 90%，高度占比 95%)
        card_w = w * 0.94
        card_h = h * 0.96
        card_x1 = (w - card_w) / 2
        card_y1 = (h - card_h) / 2
        self._draw_rounded_rect(self.main_canvas, card_x1, card_y1, card_x1+card_w, card_y1+card_h, 20, fill="white", outline="#f1f3f4")

        # 2. 标题区域 (顶部 10%)
        cx = w / 2
        title_y = card_y1 + 45
        title_text = "✨ 编辑账号信息" if self.user_data else "✨ 创建系统账号"
        self.main_canvas.create_text(cx, title_y, text=title_text, font=("Microsoft YaHei", 16, "bold"), fill="#333")
        self.main_canvas.create_text(cx, title_y + 30, text="设置登录凭据、所属部门及权限范围", font=("Microsoft YaHei", 9), fill="#70757a")

        # 3. 表单区域
        # 计算动态间距
        start_y = title_y + 80
        # 剩余高度分配给控件
        # 我们有: 用户名, 密码, 名称, 角色, 部门, 状态, 按钮
        # 设每个控件高度为 item_h (包含标签), 间距 spacing

        bg_width = card_w * 0.85 # 输入框宽度
        input_x = (w - bg_width) / 2

        # 动态计算垂直间距
        # 总可用高度大概是 card_h - 150 (头) - 100 (底)
        # 需要放置 items: 6 个 (含状态) + 1 个按钮
        # 部门选择如果是 Listbox 会比较高

        role_cn = self.role_var.get()
        is_multi_dept = (role_cn != "普通用户")

        dept_height = 120 if is_multi_dept else 55

        # 定义每个块的高度
        item_h_std = 75 # 标准高度
        total_items_h = item_h_std * 4 + (dept_height + 25) + 60 # user, pwd, name, role, dept, status

        # 如果空间不够，压缩间距
        # current_y = start_y

        def place_input_group(y, label, widget, height=55):
            self.main_canvas.create_text(input_x, y-10, text=label, font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
            self._draw_rounded_rect(self.main_canvas, input_x, y, input_x + bg_width, y + height, 12, fill="white", outline="#e0e0e0", width=1)
            # 放置控件
            wid_h = min(height - 10, 30) # 控件本身高度
            if isinstance(widget, tk.Listbox):
                 wid_h = height - 10

            self.main_canvas.create_window(cx, y + height/2, window=widget, width=bg_width - 20, height=wid_h)
            return y + height + 20 # 返回下一个 y，间距 20

        # 布局流动
        cur_y = start_y

        cur_y = place_input_group(cur_y, "用户名 (登录账号)", self.user_entry)
        cur_y = place_input_group(cur_y, "登录密码" if not self.user_data else "登录密码 (留空不改)", self.pwd_entry)
        cur_y = place_input_group(cur_y, "显示名称", self.display_entry)
        cur_y = place_input_group(cur_y, "账号权限/角色", self.role_combo)

        # 部门
        if is_multi_dept:
            cur_y = place_input_group(cur_y, "可查看部门 (可多选)", self.dept_listbox, height=120)
            # 隐藏单选
            self.main_canvas.create_window(-100, -100, window=self.dept_combo)
        else:
            cur_y = place_input_group(cur_y, "所属部门 (必选)", self.dept_combo)
            # 隐藏多选
            self.main_canvas.create_window(-100, -100, window=self.dept_listbox)

        # 状态 (单独处理背景?)
        status_h = 55
        self.main_canvas.create_text(input_x, cur_y-10, text="账号状态", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.main_canvas, input_x, cur_y, input_x + bg_width, cur_y + status_h, 12, fill="white", outline="#e0e0e0")
        self.main_canvas.create_window(w/2 + 40, cur_y + status_h/2, window=self.status_check) # checkbox 居中略偏右? 不，居中即可
        cur_y += status_h + 30

        # 按钮区域 (底部)
        btn_y = cur_y + 10
        btn_w = 280
        btn_h = 42

        # 确保按钮不超出边界
        if btn_y + btn_h > h - 20:
             btn_y = h - 60

        # 重新配置 canvas 按钮大小?
        # Canvas item 不能直接 resize，需要 destroy recreate 或者 itemconfigure width/height
        # 这里 confirm_btn_canvas 是个 widget，可以用 place 或 create_window 调整
        self.main_canvas.create_window(cx, btn_y, window=self.confirm_btn_canvas, width=btn_w, height=btn_h)
        self._draw_btn(self.colors["primary"], w=btn_w, h=btn_h) # 重绘按钮内部，传入显式宽高

        self.main_canvas.create_window(cx, btn_y + 45, window=self.back_btn)

    def on_confirm(self):
        username = self.user_entry.get().strip()
        password = self.pwd_entry.get().strip()
        display_name = self.display_entry.get().strip() or None
        role_cn = self.role_var.get()
        role_map = {"普通用户": "user", "管理员": "dept_admin", "超级管理员": "admin"}
        role = role_map.get(role_cn, "user")
        is_active = self.status_var.get()

        # 基本验证
        if not username:
            messagebox.showwarning("警告", "请输入用户名", parent=self.dialog)
            return
        if not self.user_data and not password:
            messagebox.showwarning("警告", "新增账号必须设置密码", parent=self.dialog)
            return

        # 根据角色收集部门信息
        dept_id = None
        allowed_depts = None

        if role == "user":
            # 普通用户：必须选择一个部门
            dept_name = self.dept_var.get()
            if not dept_name:
                messagebox.showwarning("警告", "普通用户必须选择所属部门", parent=self.dialog)
                return
            dept_id = self.dept_map.get(dept_name)
        else:
            # 管理员：必须选择至少一个可查看部门（超级管理员除外）
            if role == "dept_admin":
                selected_indices = self.dept_listbox.curselection()
                if not selected_indices:
                    messagebox.showwarning("警告", "部门管理员必须选择至少一个可查看部门", parent=self.dialog)
                    return
                selected_dept_names = [self.dept_listbox.get(i) for i in selected_indices]
                allowed_depts = [self.dept_map[name] for name in selected_dept_names]
                # 部门管理员也需要设置一个所属部门（使用第一个可查看部门）
                dept_id = allowed_depts[0] if allowed_depts else None
            elif role == "admin":
                # 超级管理员可以不设置 allowed_depts（默认所有部门）
                # 但如果选择了，也要保存
                selected_indices = self.dept_listbox.curselection()
                if selected_indices:
                    selected_dept_names = [self.dept_listbox.get(i) for i in selected_indices]
                    allowed_depts = [self.dept_map[name] for name in selected_dept_names]
                # 超级管理员可以不设置所属部门
                if self.dept_list:
                    dept_id = self.dept_map[self.dept_list[0]]

        if self.user_data:
            # 编辑模式
            update_data = {
                "display_name": display_name,
                "role": role,
                "dept_id": dept_id,
                "is_active": is_active
            }
            if allowed_depts is not None:
                update_data["allowed_depts"] = allowed_depts
            if password:
                update_data["password"] = password

            # 获取当前管理员信息
            current_admin = getattr(self.gui, "current_admin", {})
            current_admin_role = current_admin.get("role", "admin")
            allowed_depts_admin = current_admin.get("allowed_depts", []) # 改名避免冲突

            if self.app.update_user(self.user_data["user_id"], current_admin_role=current_admin_role, allowed_depts=allowed_depts_admin, **update_data):
                messagebox.showinfo("成功", "用户信息已更新", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "更新失败", parent=self.dialog)
        else:
            # 新增模式
            if self.app.add_user(username, password, role=role, display_name=display_name,
                               dept_id=dept_id, allowed_depts=allowed_depts):
                messagebox.showinfo("成功", "账号创建成功", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "创建失败，可能是账号已存在或权限不足", parent=self.dialog)

class DeptAddEditDialog:
    """部门新增/编辑对话框 - 旗舰圆角版"""
    def __init__(self, parent, app, gui, dept_data=None):
        self.parent = parent
        self.app = app
        self.gui = gui
        self.dept_data = dept_data # 如果有数据则是编辑模式
        self.success = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("编辑部门资料" if dept_data else "新增业务部门")

        width, height = 460, 520
        self.dialog.geometry(f"{width}x{height}")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)

        # 核心居中逻辑修复
        self.dialog.withdraw()
        self.dialog.update_idletasks()
        if parent and parent.winfo_viewable():
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
            x = px + (pw - width) // 2
            y = py + (ph - height) // 2
        else:
            sw = self.dialog.winfo_screenwidth()
            sh = self.dialog.winfo_screenheight()
            x = (sw - width) // 2
            y = (sh - height) // 2

        self.dialog.geometry(f"+{max(0, int(x))}+{max(0, int(y))}")
        self.dialog.deiconify()

        self.dialog.configure(bg="#f8f9fa")
        self.dialog.focus_force()
        self.dialog.grab_set()

        self.create_widgets()

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        points = [x1+radius, y1, x1+radius, y1, x2-radius, y1, x2-radius, y1, x2, y1, x2, y1+radius, x2, y1+radius,
                  x2, y2-radius, x2, y2-radius, x2, y2, x2-radius, y2, x2-radius, y2, x1+radius, y2, x1+radius, y2,
                  x1, y2, x1, y2-radius, x1, y2-radius, x1, y1+radius, x1, y1+radius, x1, y1]
        return canvas.create_polygon(points, **kwargs, smooth=True)

    def _create_rounded_entry_group(self, canvas, x, y, width, height, label, font, colors, initial_text=""):
        # 确保标签没有背景 (Canvas 上的 text 默认就是透明背景)
        canvas.create_text(x, y-15, text=label, font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        bg_tag = f"entry_bg_{label}"
        self._draw_rounded_rect(canvas, x, y, x+width, y+height, 12, fill="white", outline="#e0e0e0", width=1, tags=bg_tag)
        entry = tk.Entry(canvas, font=font, bd=0, bg="white", highlightthickness=0, insertbackground=colors["primary"])
        canvas.create_window(x + width//2, y + height//2, window=entry, width=width-24)
        def on_focus_in(e): canvas.itemconfig(bg_tag, outline=colors["primary"])
        def on_focus_out(e): canvas.itemconfig(bg_tag, outline="#e0e0e0")
        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)
        if initial_text: entry.insert(0, initial_text)
        return entry

    def create_widgets(self):
        colors = self.gui.colors
        fonts = self.gui.fonts

        self.main_canvas = tk.Canvas(self.dialog, bg="#f8f9fa", highlightthickness=0)
        self.main_canvas.pack(fill=tk.BOTH, expand=True)

        self._draw_rounded_rect(self.main_canvas, 15, 15, 445, 505, 20, fill="white", outline="#f1f3f4")

        header_title = "🏢 编辑部门信息" if self.dept_data else "🏢 创建业务部门"
        self.main_canvas.create_text(230, 60, text=header_title, font=("Microsoft YaHei", 15, "bold"), fill="#333")
        self.main_canvas.create_text(230, 90, text="设置部门层级、职责描述及名称", font=("Microsoft YaHei", 9), fill="#70757a")

        start_y = 150
        spacing = 85

        # 部门名称 (输入框变大 height=55)
        self.name_entry = self._create_rounded_entry_group(self.main_canvas, 55, start_y, 350, 55, "部门名称", fonts["normal"], colors,
                                                         initial_text=self.dept_data["dept_name"] if self.dept_data else "")

        # 上级部门
        parent_y = start_y + spacing + 10
        self.main_canvas.create_text(55, parent_y-15, text="上级部门 (可选)", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.main_canvas, 55, parent_y, 405, parent_y+55, 12, fill="white", outline="#e0e0e0")

        all_depts = self.app.get_departments()
        self.dept_map = {d["dept_name"]: d["dept_id"] for d in all_depts if not self.dept_data or d["dept_id"] != self.dept_data["dept_id"]}
        self.dept_list = ["无"] + list(self.dept_map.keys())

        self.parent_var = tk.StringVar(value="无")
        self.parent_combo = ttk.Combobox(self.main_canvas, textvariable=self.parent_var, values=self.dept_list,
                                       state="readonly", font=fonts["normal"], style="Premium.TCombobox")
        self.main_canvas.create_window(230, parent_y + 27, window=self.parent_combo, width=326)

        if self.dept_data and self.dept_data.get("parent_id"):
            # 找到父部门名称
            parent_name = next((d["dept_name"] for d in all_depts if d["dept_id"] == self.dept_data["parent_id"]), "无")
            self.parent_var.set(parent_name)

        # 描述
        self.desc_entry = self._create_rounded_entry_group(self.main_canvas, 55, parent_y + spacing + 10, 350, 55, "部门描述", fonts["normal"], colors,
                                                         initial_text=self.dept_data["description"] if self.dept_data else "")

        # 确定按钮 (按钮变小 width=260, height=40)
        btn_y = 440
        confirm_btn_canvas = tk.Canvas(self.main_canvas, width=260, height=40, bg="white", highlightthickness=0, cursor="hand2")
        self.main_canvas.create_window(230, btn_y + 20, window=confirm_btn_canvas)

        def draw_confirm(color):
            confirm_btn_canvas.delete("all")
            self._draw_rounded_rect(confirm_btn_canvas, 0, 0, 260, 40, 10, fill=color, outline="")
            confirm_btn_canvas.create_text(130, 20, text="确 定 保 存" if self.dept_data else "确 定 创 建", font=fonts["button"], fill="white")

        draw_confirm(colors["primary"])
        confirm_btn_canvas.bind("<Enter>", lambda e: draw_confirm(colors["primary_hover"]))
        confirm_btn_canvas.bind("<Leave>", lambda e: draw_confirm(colors["primary"]))
        confirm_btn_canvas.bind("<Button-1>", lambda e: self.on_confirm())

        tk.Button(self.main_canvas, text="返 回", command=self.dialog.destroy, bg="white", fg="#70757a",
                  font=("Microsoft YaHei", 9), relief="flat", bd=0).place(x=230, y=btn_y + 65, anchor=tk.CENTER)

    def on_confirm(self):
        name = self.name_entry.get().strip()
        p_name = self.parent_var.get()
        p_id = self.dept_map.get(p_name) if p_name != "无" else None
        desc = self.desc_entry.get().strip()

        if not name:
            messagebox.showwarning("警告", "请输入部门名称", parent=self.dialog)
            return

        if self.dept_data:
            # 编辑模式
            if self.app.update_department(self.dept_data["dept_id"], dept_name=name, parent_id=p_id, description=desc):
                messagebox.showinfo("成功", "部门资料已更新", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "更新失败", parent=self.dialog)
        else:
            # 新增模式
            if self.app.add_department(name, parent_id=p_id, description=desc):
                messagebox.showinfo("成功", "部门创建成功", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "创建失败，可能存在同名部门", parent=self.dialog)


class RuleAddEditDialog:
    """监控规则新增/编辑对话框 - 旗舰圆角版"""
    def __init__(self, parent, app, gui, rule_data=None):
        self.parent = parent
        self.app = app
        self.gui = gui
        self.rule_data = rule_data  # 如果有数据则是编辑模式
        self.success = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("编辑监控规则" if rule_data else "新增监控规则")

        width, height = 480, 500
        self.dialog.geometry(f"{width}x{height}")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)

        if parent and parent.winfo_viewable():
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
            self.dialog.geometry(f"+{px+(pw-width)//2}+{py+(ph-height)//2}")

        self.dialog.configure(bg="#f8f9fa")
        self.dialog.focus_force()
        self.dialog.grab_set()

        self.create_widgets()

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        points = [x1+radius, y1, x1+radius, y1, x2-radius, y1, x2-radius, y1, x2, y1, x2, y1+radius, x2, y1+radius,
                  x2, y2-radius, x2, y2-radius, x2, y2, x2-radius, y2, x2-radius, y2, x1+radius, y2, x1+radius, y2,
                  x1, y2, x1, y2-radius, x1, y2-radius, x1, y1+radius, x1, y1+radius, x1, y1]
        return canvas.create_polygon(points, **kwargs, smooth=True)

    def _create_rounded_entry_group(self, canvas, x, y, width, height, label, font, colors, initial_text="", show=None):
        canvas.create_text(x, y-15, text=label, font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        bg_tag = f"entry_bg_{label}"
        self._draw_rounded_rect(canvas, x, y, x+width, y+height, 12, fill="white", outline="#e0e0e0", width=1, tags=bg_tag)
        entry = tk.Entry(canvas, font=font, bd=0, bg="white", show=show,
                        highlightthickness=0, insertbackground=colors["primary"])
        canvas.create_window(x + width//2, y + height//2, window=entry, width=width-24)
        def on_focus_in(e): canvas.itemconfig(bg_tag, outline=colors["primary"])
        def on_focus_out(e): canvas.itemconfig(bg_tag, outline="#e0e0e0")
        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)
        if initial_text: entry.insert(0, initial_text)
        return entry

    def create_widgets(self):
        colors = self.gui.colors
        fonts = self.gui.fonts

        self.main_canvas = tk.Canvas(self.dialog, bg="#f8f9fa", highlightthickness=0)
        self.main_canvas.pack(fill=tk.BOTH, expand=True)

        self._draw_rounded_rect(self.main_canvas, 15, 15, 465, 405, 20, fill="white", outline="#f1f3f4")

        title_text = "✨ 编辑监控规则" if self.rule_data else "✨ 创建监控规则"
        self.main_canvas.create_text(240, 60, text=title_text, font=("Microsoft YaHei", 16, "bold"), fill="#333")
        self.main_canvas.create_text(240, 90, text="定义需要监控的关键词及触发时的匹配逻辑", font=("Microsoft YaHei", 9), fill="#70757a")

        start_y = 140
        spacing = 75

        # 监控文字
        self.text_entry = self._create_rounded_entry_group(self.main_canvas, 65, start_y, 350, 55, "监控文字 (关键词)", fonts["normal"], colors,
                                                          initial_text=self.rule_data["text"] if self.rule_data else "")

        # 匹配类型
        match_y = start_y + spacing + 10
        self.main_canvas.create_text(65, match_y-15, text="匹配方式", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.main_canvas, 65, match_y, 220, match_y+55, 12, fill="white", outline="#e0e0e0")

        match_list = list(self.gui.match_types.keys())
        self.match_var = tk.StringVar()
        self.match_combo = ttk.Combobox(self.main_canvas, textvariable=self.match_var, values=match_list,
                                        state="readonly", font=fonts["normal"], style="Premium.TCombobox")
        self.main_canvas.create_window(142, match_y + 27, window=self.match_combo, width=130)

        if self.rule_data:
            self.match_var.set(self.rule_data["match_type"])
        else:
            self.match_var.set(match_list[0])

        # 提示音
        self.main_canvas.create_text(235, match_y-15, text="触发提示音", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.main_canvas, 235, match_y, 415, match_y+55, 12, fill="white", outline="#e0e0e0")

        sounds = self.app.get_sound_library()
        sound_names = ["默认"] + [s["sound_name"] for s in sounds]
        self.sound_var = tk.StringVar()
        self.sound_combo = ttk.Combobox(self.main_canvas, textvariable=self.sound_var, values=sound_names,
                                        state="readonly", font=fonts["normal"], style="Premium.TCombobox")
        self.main_canvas.create_window(325, match_y + 27, window=self.sound_combo, width=155)

        if self.rule_data:
            self.sound_var.set(self.rule_data["alert_sound"])
        else:
            self.sound_var.set("默认")

        # 启用状态
        enable_y = match_y + spacing + 10
        self.enabled_var = tk.BooleanVar(value=self.rule_data.get("enabled", True) if self.rule_data else True)
        self.enabled_check = tk.Checkbutton(
            self.main_canvas,
            text="启用此规则",
            variable=self.enabled_var,
            bg="#f8f9fa",
            font=("Microsoft YaHei", 9),
            fg="#333",
            selectcolor="#f8f9fa",
            activebackground="#f8f9fa",
            activeforeground="#333",
            highlightthickness=0
        )
        self.main_canvas.create_window(65, enable_y + 15, window=self.enabled_check, anchor=tk.W)

        # 确定按钮
        btn_y = enable_y + spacing + 10
        confirm_btn_canvas = tk.Canvas(self.main_canvas, width=260, height=40, bg="white", highlightthickness=0, cursor="hand2")
        self.main_canvas.create_window(240, btn_y + 20, window=confirm_btn_canvas)

        def draw_confirm(color):
            confirm_btn_canvas.delete("all")
            self._draw_rounded_rect(confirm_btn_canvas, 0, 0, 260, 40, 10, fill=color, outline="")
            confirm_btn_canvas.create_text(130, 20, text="保 存 修改" if self.rule_data else "确 定 创 建", font=fonts["button"], fill="white")

        draw_confirm(colors["primary"])
        confirm_btn_canvas.bind("<Enter>", lambda e: draw_confirm(colors["primary_hover"]))
        confirm_btn_canvas.bind("<Leave>", lambda e: draw_confirm(colors["primary"]))
        confirm_btn_canvas.bind("<Button-1>", lambda e: self.on_confirm())

        tk.Button(self.main_canvas, text="返 回", command=self.dialog.destroy, bg="white", fg="#70757a",
                  font=("Microsoft YaHei", 9), relief="flat", bd=0).place(x=240, y=btn_y + 65, anchor=tk.CENTER)

    def on_confirm(self):
        text = self.text_entry.get().strip()
        match_type_cn = self.match_var.get()
        match_type = self.gui.match_types.get(match_type_cn, "contains")
        sound_name = self.sound_var.get()
        is_enabled = self.enabled_var.get()

        alert_sound = None
        if sound_name != "默认":
            alert_sound = self.gui.sound_name_to_path.get(sound_name)

        if not text:
            messagebox.showwarning("警告", "请输入监控文字", parent=self.dialog)
            return

        if self.rule_data:
            # 编辑模式
            if self.app.update_monitor_text(self.rule_data["id"], text_content=text, match_type=match_type, alert_sound=alert_sound, is_enabled=is_enabled):
                messagebox.showinfo("成功", "监控规则已更新", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "更新失败", parent=self.dialog)
        else:
            # 新增模式
            if self.app.add_monitor_text(text, match_type, alert_sound=alert_sound):
                messagebox.showinfo("成功", "监控规则创建成功", parent=self.dialog)
                self.success = True
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "创建失败", parent=self.dialog)



class LoginDialog:
    """管理员登录对话框"""

    """管理员登录对话框"""

    def __init__(self, parent, app, saved_prefs=None):
        self.parent = parent
        self.app = app
        self.saved_prefs = saved_prefs or {}
        self.success = False
        self.user_info = None
        self.username = ""
        self.password = ""

        # 创建弹窗
        self.dialog = tk.Toplevel(parent)
        self.dialog.attributes("-topmost", True) # 确保登录框在最上层
        self.dialog.title("系统管理员登录")

        # 居中显示
        width, height = 400, 500
        self.dialog.geometry(f"{width}x{height}")
        self.dialog.resizable(False, False)

        # 如果父窗口不可见（启动时），居中到屏幕
        screen_width = self.dialog.winfo_screenwidth()
        screen_height = self.dialog.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.dialog.geometry(f"+{x}+{y}")

        self.dialog.configure(bg="#f8f9fa")
        self.dialog.focus_force()
        # self.dialog.grab_set() # 启动时不强制抓取，以免卡死

        self.create_widgets(width, height)

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        points = [x1+radius, y1, x1+radius, y1, x2-radius, y1, x2-radius, y1, x2, y1, x2, y1+radius, x2, y1+radius,
                  x2, y2-radius, x2, y2-radius, x2, y2, x2-radius, y2, x2-radius, y2, x1+radius, y2, x1+radius, y2,
                  x1, y2, x1, y2-radius, x1, y2-radius, x1, y1+radius, x1, y1+radius, x1, y1]
        return canvas.create_polygon(points, **kwargs, smooth=True)

    def create_widgets(self, w, h):
        self.canvas = tk.Canvas(self.dialog, bg="#f8f9fa", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 背景卡片
        card_w = w * 0.9
        card_h = h * 0.9
        cx = (w - card_w) / 2
        cy = (h - card_h) / 2
        self._draw_rounded_rect(self.canvas, cx, cy, cx+card_w, cy+card_h, 20, fill="white", outline="#f1f3f4")

        # 标题
        self.canvas.create_text(w/2, 80, text="管理员登录", font=("Microsoft YaHei", 18, "bold"), fill="#333")
        self.canvas.create_text(w/2, 110, text="Screen Monitor System", font=("Microsoft YaHei", 9), fill="#70757a")

        # 输入框
        start_y = 160
        entry_w = 280
        entry_h = 50
        spacing = 20
        ex = (w - entry_w) / 2

        # 用户名
        self.canvas.create_text(ex, start_y-10, text="账号", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.canvas, ex, start_y, ex+entry_w, start_y+entry_h, 12, fill="white", outline="#e0e0e0")
        self.user_entry = tk.Entry(self.canvas, font=("Microsoft YaHei", 10), bd=0, bg="white", fg="black", highlightthickness=0)
        self.canvas.create_window(w/2, start_y+entry_h/2, window=self.user_entry, width=entry_w-20)
        self.user_entry.bind("<Return>", lambda e: self.pwd_entry.focus())

        # 密码
        start_y += entry_h + spacing + 20
        self.canvas.create_text(ex, start_y-10, text="密码", font=("Microsoft YaHei", 9), fill="#70757a", anchor=tk.W)
        self._draw_rounded_rect(self.canvas, ex, start_y, ex+entry_w, start_y+entry_h, 12, fill="white", outline="#e0e0e0")
        self.pwd_entry = tk.Entry(self.canvas, font=("Microsoft YaHei", 10), bd=0, bg="white", fg="black", show="*", highlightthickness=0)
        self.canvas.create_window(w/2, start_y+entry_h/2, window=self.pwd_entry, width=entry_w-20)
        self.pwd_entry.bind("<Return>", lambda e: self.on_login())

        # ------------------- 新增：记住密码功能 -------------------
        remember_y = start_y + entry_h + 15
        self.remember_var = tk.BooleanVar(value=self.saved_prefs.get("remember_me", False))

        # 使用 Checkbutton (需要放置在 Canvas 上)
        remember_cb = tk.Checkbutton(self.canvas, text="记住密码", variable=self.remember_var,
                                   bg="white", activebackground="white", font=("Microsoft YaHei", 9),
                                   fg="#70757a", activeforeground="#333", selectcolor="white", bd=0)
        self.canvas.create_window(ex + 10, remember_y, window=remember_cb, anchor=tk.W)

        # 尝试自动填充
        if self.saved_prefs.get("saved_username"):
            self.user_entry.insert(0, self.saved_prefs["saved_username"])
        if self.saved_prefs.get("saved_password"):
            try:
                dec_pwd = base64.b64decode(self.saved_prefs["saved_password"]).decode()
                self.pwd_entry.insert(0, dec_pwd)
            except:
                pass
        # --------------------------------------------------------

        # 登录按钮
        btn_y = start_y + entry_h + 60
        self.btn_canvas = tk.Canvas(self.canvas, width=entry_w, height=45, bg="white", highlightthickness=0, cursor="hand2")
        self.canvas.create_window(w/2, btn_y + 22.5, window=self.btn_canvas)

        def draw_btn(color):
            self.btn_canvas.delete("all")
            self._draw_rounded_rect(self.btn_canvas, 0, 0, entry_w, 45, 10, fill=color, outline="")
            self.btn_canvas.create_text(entry_w/2, 22.5, text="登  录", font=("Microsoft YaHei", 11, "bold"), fill="white")

        draw_btn("#3D5AFE")
        self.btn_canvas.bind("<Enter>", lambda e: draw_btn("#2979FF"))
        self.btn_canvas.bind("<Leave>", lambda e: draw_btn("#3D5AFE"))
        self.btn_canvas.bind("<Button-1>", lambda e: self.on_login())

    def on_login(self):
        username = self.user_entry.get().strip()
        password = self.pwd_entry.get().strip()

        if not username or not password:
            messagebox.showwarning("提示", "请输入账号和密码", parent=self.dialog)
            return

        try:
            user_info = self.app.db_manager.verify_user(username, password)
            if user_info:
                # 验证角色和登录类型
                role = user_info.get("role", "user")

                # 检查是否为管理员
                if role not in ["admin", "dept_admin"]:
                    messagebox.showerror("权限拒绝", "该账号无权登录服务端管理后台\n普通用户请使用客户端登录", parent=self.dialog)
                    return

                # 双重验证 (调用 auth_utils)
                is_valid, err = validate_login_type(role, "server")
                if not is_valid:
                    messagebox.showerror("登录失败", err, parent=self.dialog)
                    return

                self.success = True
                self.user_info = user_info
                # 保存凭据供外部使用 (因为 destroy 后无法获取 Entry 内容)
                self.username = username
                self.password = password
                self.dialog.destroy()
            else:
                messagebox.showerror("登录失败", "账号或密码错误", parent=self.dialog)
        except Exception as e:
            messagebox.showerror("错误", f"登录过程发生错误: {e}", parent=self.dialog)


def main():
    """主函数"""
    try:
        gui = ServerGUI()
        gui.run()
    except Exception as e:
        import traceback
        error_msg = f"程序启动失败: {e}"
        # 如果是开发环境打印详情，打包环境弹窗
        print(traceback.format_exc())
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("启动失败", error_msg)
            root.destroy()
        except:
            pass


if __name__ == "__main__":
    main()
