"""
客户端图形用户界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext
import threading
import time
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from PIL import Image, ImageTk

import sys
import os

# 将项目根目录添加到 sys.path
root_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_path not in sys.path:
    sys.path.insert(0, root_path)

from shared.models import MonitorConfig, MatchEvent, Region, MonitorText
from shared.config import ConfigManager
from client.monitoring_client import MonitoringClient
from client.user_identity_manager import UserIdentityManager


class ClientGUI:
    """客户端图形用户界面"""

    def __init__(self):
        """初始化客户端GUI"""
        self.logger = logging.getLogger(__name__)

        # 配置管理器
        self.config_manager = ConfigManager()

        # 用户身份管理器
        self.identity_manager = UserIdentityManager(self.config_manager)

        # 监控客户端
        self.client: Optional[MonitoringClient] = None

        # GUI组件
        self.root: Optional[tk.Tk] = None

        # 状态标签
        self.connection_status_label: Optional[tk.Label] = None
        self.monitoring_status_label: Optional[tk.Label] = None
        self.match_count_label: Optional[tk.Label] = None
        self.user_name_label: Optional[tk.Label] = None

        # 控制按钮
        self.connect_button: Optional[tk.Button] = None
        self.monitoring_button: Optional[tk.Button] = None
        self.config_button: Optional[tk.Button] = None

        # 日志显示
        self.log_text: Optional[scrolledtext.ScrolledText] = None

        # 配置界面组件
        self.server_url_entry: Optional[tk.Entry] = None
        self.scan_interval_var: Optional[tk.IntVar] = None
        self.auto_discover_var: Optional[tk.BooleanVar] = None

        # 状态变量
        self.match_count = 0
        self.last_match_time: Optional[datetime] = None

        # 更新定时器
        self.update_timer: Optional[str] = None
        self.discovered_servers = {}
        self.after_id = None

        # UI组件
        self.sidebar_buttons = {}
        self.current_view = None
        self.colors = {
            "sidebar_bg": "#0f172a",    # Slate 900
            "sidebar_fg": "#f1f5f9",    # Slate 100
            "sidebar_active": "#3b82f6", # Blue 500
            "sidebar_hover": "#1e293b",  # Slate 800
            "content_bg": "#f8fafc",    # Slate 50
            "white": "#ffffff",
            "primary": "#2563eb",       # Blue 600
            "danger": "#dc2626",        # Red 600
            "success": "#059669",       # Emerald 600
            "text_main": "#1e293b",     # Slate 800
            "text_muted": "#64748b",    # Slate 500
            "border": "#e2e8f0"         # Slate 200
        }

    def create_gui(self):
        """创建GUI界面"""
        self.root = tk.Tk()
        self.root.title("屏幕监控客户端")
        self.root.geometry("1000x700")
        self.root.configure(bg=self.colors["content_bg"])
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # 设置全局样式
        self._setup_styles()

        # --- 顶部工具栏 ---
        self.create_top_toolbar()

        # --- 主容器 ---
        main_container = tk.Frame(self.root, bg=self.colors["content_bg"])
        main_container.pack(fill=tk.BOTH, expand=True)

        # --- 左侧侧边栏 ---
        self.sidebar = tk.Frame(main_container, bg=self.colors["sidebar_bg"], width=200)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        # 侧边栏标题
        tk.Label(
            self.sidebar, text="监控客户端", font=("Microsoft YaHei", 14, "bold"),
            bg=self.colors["sidebar_bg"], fg="white", pady=20
        ).pack()

        # 导航按钮
        self.create_nav_buttons()

        # --- 右侧内容区域 ---
        self.content_container = tk.Frame(main_container, bg=self.colors["content_bg"])
        self.content_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 视图标题
        self.view_title_frame = tk.Frame(self.content_container, bg="white", height=50)
        self.view_title_frame.pack(fill=tk.X)
        self.view_title_frame.pack_propagate(False)

        self.view_title_label = tk.Label(
            self.view_title_frame, text="状态监控", font=("Microsoft YaHei", 13, "bold"),
            bg="white", fg=self.colors["primary"], padx=20
        )
        self.view_title_label.pack(side=tk.LEFT, fill=tk.Y)

        # 视图内容
        self.content_frame = tk.Frame(self.content_container, bg=self.colors["content_bg"])
        self.content_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        # 默认显示状态视图
        self.switch_view("status")

        # 启动更新定时器
        self.start_update_timer()

    def _setup_styles(self):
        """设置统一的GUI样式"""
        style = ttk.Style()
        style.theme_use("clam")

        # 通用框架样式
        style.configure("TFrame", background=self.colors["content_bg"])
        style.configure("Card.TFrame", background="white", relief="flat", borderwidth=1)

        # 标签样式
        style.configure("TLabel",
                        background=self.colors["content_bg"],
                        foreground=self.colors["text_main"],
                        font=("Microsoft YaHei", 10))

        style.configure("Header.TLabel",
                        font=("Microsoft YaHei", 11, "bold"),
                        foreground=self.colors["text_main"])

        style.configure("Muted.TLabel",
                        font=("Microsoft YaHei", 9),
                        foreground=self.colors["text_muted"])

        # 输入框样式
        style.configure("TEntry",
                        fieldbackground="white",
                        bordercolor=self.colors["border"],
                        lightcolor=self.colors["border"],
                        darkcolor=self.colors["border"],
                        font=("Microsoft YaHei", 10))

        style.configure("TCombobox",
                        fieldbackground="white",
                        bordercolor=self.colors["border"],
                        font=("Microsoft YaHei", 10))

        style.configure("TSpinbox",
                        fieldbackground="white",
                        bordercolor=self.colors["border"],
                        font=("Microsoft YaHei", 10))

        style.configure("TCheckbutton",
                        background=self.colors["content_bg"],
                        font=("Microsoft YaHei", 10))

        style.configure("TCombobox",
                        fieldbackground="white",
                        bordercolor=self.colors["border"],
                        font=("Microsoft YaHei", 10))

        # 按钮样式
        style.configure("Action.TButton",
                        font=("Microsoft YaHei", 9),
                        padding=(10, 5))

        style.configure("Primary.TButton",
                        font=("Microsoft YaHei", 9, "bold"),
                        background=self.colors["primary"],
                        foreground="white")
        style.map("Primary.TButton",
                  background=[("active", "#1d4ed8")])

        # LabelFrame 样式
        style.configure("TLabelframe",
                        background=self.colors["content_bg"],
                        bordercolor=self.colors["border"],
                        relief="flat",
                        borderwidth=1)
        style.configure("TLabelframe.Label",
                        background=self.colors["content_bg"],
                        foreground=self.colors["primary"],
                        font=("Microsoft YaHei", 10, "bold"))

    def create_top_toolbar(self):
        """创建顶部工具栏"""
        toolbar = tk.Frame(self.root, bg="white", height=60, bd=1, relief="flat")
        toolbar.pack(side=tk.TOP, fill=tk.X)
        toolbar.pack_propagate(False)

        # 用户信息
        user_frame = tk.Frame(toolbar, bg="white")
        user_frame.pack(side=tk.LEFT, padx=20)

        tk.Label(user_frame, text="当前用户:", bg="white", font=("Microsoft YaHei", 9)).pack(side=tk.LEFT)
        self.user_name_label = tk.Label(user_frame, text="加载中...", bg="white", font=("Microsoft YaHei", 9, "bold"), fg=self.colors["primary"])
        self.user_name_label.pack(side=tk.LEFT, padx=5)

        # 连接状态
        self.connection_status_label = tk.Label(toolbar, text="● 未连接", bg="white", font=("Microsoft YaHei", 9), fg="#9ca3af")
        self.connection_status_label.pack(side=tk.LEFT, padx=10)

        # 退出登录按钮
        tk.Button(
            toolbar, text="退出登录", command=self.logout,
            font=("Microsoft YaHei", 9, "bold"), bg=self.colors["danger"], fg="white",
            activebackground="#b91c1c", activeforeground="white",
            relief="flat", padx=15, pady=5, cursor="hand2", bd=0
        ).pack(side=tk.RIGHT, padx=20)

        # 切换用户按钮
        tk.Button(
            toolbar, text="切换用户", command=self.change_user,
            font=("Microsoft YaHei", 9), bg="#475569", fg="white",
            activebackground="#334155", activeforeground="white",
            relief="flat", padx=15, pady=5, cursor="hand2", bd=0
        ).pack(side=tk.RIGHT)

    def create_nav_buttons(self):
        """创建导航按钮"""
        nav_items = [
            ("📊 状态监控", "status"),
            ("⚙️ 参数配置", "config"),
            ("📝 系统日志", "logs")
        ]

        for text, view_id in nav_items:
            btn = tk.Button(
                self.sidebar, text=text, font=("Microsoft YaHei", 11),
                bg=self.colors["sidebar_bg"], fg=self.colors["sidebar_fg"],
                relief="flat", anchor="w", padx=30, pady=15,
                cursor="hand2", bd=0, command=lambda v=view_id: self.switch_view(v)
            )
            btn.pack(fill=tk.X)
            btn.bind("<Enter>", lambda e, b=btn: self._on_sidebar_hover(b, True))
            btn.bind("<Leave>", lambda e, b=btn: self._on_sidebar_hover(b, False))
            self.sidebar_buttons[view_id] = btn

    def _on_sidebar_hover(self, btn, is_enter):
        """侧边栏按钮悬停效果"""
        view_id = next((k for k, v in self.sidebar_buttons.items() if v == btn), None)
        if view_id == self.current_view:
            return  # 选中的按钮不处理悬停颜色

        if is_enter:
            btn.configure(bg=self.colors["sidebar_hover"])
        else:
            btn.configure(bg=self.colors["sidebar_bg"])

    def switch_view(self, view_id):
        """切换视图"""
        if self.current_view == view_id:
            return

        # 更新侧边栏样式
        for vid, btn in self.sidebar_buttons.items():
            if vid == view_id:
                btn.configure(bg=self.colors["sidebar_active"], fg="white")
            else:
                btn.configure(bg=self.colors["sidebar_bg"], fg=self.colors["sidebar_fg"])

        # 清理旧内容
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        # 创建新内容
        if view_id == "status":
            self.view_title_label.config(text="📊 状态监控")
            self.create_status_view()
        elif view_id == "config":
            self.view_title_label.config(text="⚙️ 参数配置")
            self.create_config_view()
        elif view_id == "logs":
            self.view_title_label.config(text="📝 系统日志")
            self.create_log_view()

        self.current_view = view_id

    def create_status_view(self):
        """创建状态视图内容 (原 create_status_tab)"""
        status_frame = ttk.Frame(self.content_frame)
        status_frame.pack(fill=tk.BOTH, expand=True)
        # 这里放置原来 create_status_tab 中的组件，但需要去掉 notebook 相关的逻辑
        self._build_status_content(status_frame)

    def create_config_view(self):
        """创建配置视图内容 (原 create_config_tab)"""
        config_frame = ttk.Frame(self.content_frame)
        config_frame.pack(fill=tk.BOTH, expand=True)
        self._build_config_content(config_frame)

    def create_log_view(self):
        """创建日志视图内容 (原 create_log_tab)"""
        log_frame = ttk.Frame(self.content_frame)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self._build_log_content(log_frame)

    def _build_status_content(self, parent):
        """构建状态视图的具体组件 - 卡片风格"""

        # --- 1. 用户信息卡片 ---
        user_body = self._create_card(parent, "用户信息")

        info_row = tk.Frame(user_body, bg="white")
        info_row.pack(fill=tk.X)

        tk.Label(info_row, text="管理员名称:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b").pack(side=tk.LEFT)
        self.user_name_label_card = tk.Label(info_row, text="加载中...", font=("Microsoft YaHei", 10, "bold"), bg="white", fg="#1e293b")
        self.user_name_label_card.pack(side=tk.LEFT, padx=10)

        self.change_user_button = tk.Button(
            info_row, text="更改用户", command=self.change_user,
            bg=self.colors["primary"], fg="white", font=("Microsoft YaHei", 9),
            relief="flat", padx=15, pady=3, cursor="hand2", activebackground="#1d4ed8", activeforeground="white"
        )
        self.change_user_button.pack(side=tk.RIGHT)

        # --- 2. 连接状态卡片 ---
        conn_body = self._create_card(parent, "连接状态")

        conn_row = tk.Frame(conn_body, bg="white")
        conn_row.pack(fill=tk.X)

        tk.Label(conn_row, text="通信服务器:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b").pack(side=tk.LEFT)
        self.connection_status_label_sub = tk.Label(conn_row, text="未连接", font=("Microsoft YaHei", 10, "bold"), bg="white", fg="#ef4444")
        self.connection_status_label_sub.pack(side=tk.LEFT, padx=10)

        self.connect_button = tk.Button(
            conn_row, text="连接服务器", command=self.toggle_connection,
            bg=self.colors["primary"], fg="white", font=("Microsoft YaHei", 9, "bold"),
            relief="flat", padx=20, pady=5, cursor="hand2", activebackground="#1d4ed8", activeforeground="white"
        )
        self.connect_button.pack(side=tk.RIGHT)

        # --- 3. 监控概览卡片 ---
        mon_body = self._create_card(parent, "监控概览")

        mon_row = tk.Frame(mon_body, bg="white")
        mon_row.pack(fill=tk.X, pady=5)

        tk.Label(mon_row, text="监控引擎状态:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b").pack(side=tk.LEFT)
        self.monitoring_status_label = tk.Label(mon_row, text="未启动", font=("Microsoft YaHei", 10, "bold"), bg="white", fg="#ef4444")
        self.monitoring_status_label.pack(side=tk.LEFT, padx=10)

        self.monitoring_button = tk.Button(
            mon_row, text="开始监控", command=self.toggle_monitoring,
            bg=self.colors["success"], fg="white", font=("Microsoft YaHei", 10, "bold"),
            relief="flat", padx=25, pady=8, cursor="hand2", activebackground="#047857", activeforeground="white"
        )
        self.monitoring_button.pack(side=tk.RIGHT)

        # --- 4. 实时统计卡片 ---
        stats_body = self._create_card(parent, "实时统计数据")

        stats_row = tk.Frame(stats_body, bg="white")
        stats_row.pack(fill=tk.X)

        tk.Label(stats_row, text="当前匹配总数:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b").pack(side=tk.LEFT)
        self.match_count_label = tk.Label(stats_row, text="0", font=("Microsoft YaHei", 14, "bold"), bg="white", fg=self.colors["primary"])
        self.match_count_label.pack(side=tk.LEFT, padx=15)

        reset_button = tk.Button(
            stats_row, text="重置计数", command=self.reset_match_count,
            bg="#64748b", fg="white", font=("Microsoft YaHei", 9),
            relief="flat", padx=15, pady=3, cursor="hand2", activebackground="#475569", activeforeground="white"
        )
        reset_button.pack(side=tk.RIGHT)

        # --- 5. 调试测试卡片 (底色不同以示区别) ---
        test_body = self._create_card(parent, "调试与疑难解答")

        test_row = tk.Frame(test_body, bg="white")
        test_row.pack(fill=tk.X)

        tk.Button(test_row, text="🔍 测试OCR", command=self.test_ocr,
                  bg="#f1f5f9", fg="#475569", font=("Microsoft YaHei", 9),
                  relief="flat", padx=12, pady=5, cursor="hand2", activebackground="#e2e8f0").pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(test_row, text="📸 测试截图", command=self.test_screenshot,
                  bg="#f1f5f9", fg="#475569", font=("Microsoft YaHei", 9),
                  relief="flat", padx=12, pady=5, cursor="hand2", activebackground="#e2e8f0").pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(test_row, text="🌐 扫描服务器", command=self.scan_servers,
                  bg="#f1f5f9", fg="#475569", font=("Microsoft YaHei", 9),
                  relief="flat", padx=12, pady=5, cursor="hand2", activebackground="#e2e8f0").pack(side=tk.LEFT)

        # 退出程序 (放在所有卡片最下方，作为次要操作)
        tk.Button(
            parent, text="退出程序", command=self.on_closing,
            bg="white", fg="#94a3b8", font=("Microsoft YaHei", 9),
            relief="flat", pady=10, cursor="hand2", activebackground="#f1f5f9"
        ).pack(fill=tk.X, pady=(10, 0))

    def _build_config_content(self, parent):
        """构建配置视图的具体组件 - 卡片风格"""

        # --- 1. 服务器连接配置卡片 ---
        server_body = self._create_card(parent, "服务器连接设置")

        # 应用圆角和放大的输入框风格
        def create_styled_entry(parent_frame, label_text, var=None, width=40):
            row = tk.Frame(parent_frame, bg="white")
            row.pack(fill=tk.X, pady=8)

            tk.Label(row, text=label_text, font=("Microsoft YaHei", 10), bg="white", fg="#64748b", width=12, anchor="w").pack(side=tk.LEFT)

            # 使用 Frame 模拟圆角和边框
            entry_border = tk.Frame(row, bg="white", highlightthickness=1, highlightbackground=self.colors["border"], padx=10, pady=5)
            entry_border.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

            entry = tk.Entry(entry_border, font=("Microsoft YaHei", 11), relief="flat", bg="white", fg="#1e293b", insertbackground=self.colors["primary"])
            entry.pack(fill=tk.X)
            if var:
                entry.configure(textvariable=var)
            return entry

        def create_styled_combo(parent_frame, label_text, var, width=37):
            row = tk.Frame(parent_frame, bg="white")
            row.pack(fill=tk.X, pady=8)

            tk.Label(row, text=label_text, font=("Microsoft YaHei", 10), bg="white", fg="#64748b", width=12, anchor="w").pack(side=tk.LEFT)

            combo_border = tk.Frame(row, bg="white", highlightthickness=1, highlightbackground=self.colors["border"], padx=5, pady=2)
            combo_border.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

            combo = ttk.Combobox(combo_border, textvariable=var, font=("Microsoft YaHei", 11), state="readonly")
            combo.pack(fill=tk.X)
            return combo

        # 手动输入地址
        self.server_url_entry = create_styled_entry(server_body, "手动服务器地址:")

        # 发现列表
        self.server_list_var = tk.StringVar()
        发现行 = tk.Frame(server_body, bg="white")
        发现行.pack(fill=tk.X, pady=8)
        tk.Label(发现行, text="自动发现列表:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b", width=12, anchor="w").pack(side=tk.LEFT)

        combo_border = tk.Frame(发现行, bg="white", highlightthickness=1, highlightbackground=self.colors["border"], padx=5, pady=2)
        combo_border.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        self.server_list_combo = ttk.Combobox(combo_border, textvariable=self.server_list_var, font=("Microsoft YaHei", 11), state="readonly")
        self.server_list_combo.pack(fill=tk.X)
        self.server_list_combo.bind("<<ComboboxSelected>>", self.on_server_selected)

        self.scan_btn = tk.Button(
            发现行, text="🚀 扫描网络", command=self.scan_servers,
            bg=self.colors["primary"], fg="white", font=("Microsoft YaHei", 9, "bold"),
            relief="flat", padx=15, pady=5, cursor="hand2", activebackground="#1d4ed8", activeforeground="white"
        )
        self.scan_btn.pack(side=tk.RIGHT)

        # 自动发现开关
        self.auto_discover_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            server_body, text="后台自动搜索服务器", variable=self.auto_discover_var,
            bg="white", font=("Microsoft YaHei", 9), fg="#64748b",
            activebackground="white", cursor="hand2", command=self.on_auto_discover_changed,
            selectcolor="white"
        ).pack(anchor="w", pady=(5, 0))

        # --- 2. 监控控制配置卡片 ---
        mon_body = self._create_card(parent, "规则与引擎参数")

        # 扫描间隔
        interval_row = tk.Frame(mon_body, bg="white")
        interval_row.pack(fill=tk.X, pady=8)

        tk.Label(interval_row, text="捕获刷新频率:", font=("Microsoft YaHei", 10), bg="white", fg="#64748b", width=12, anchor="w").pack(side=tk.LEFT)

        self.scan_interval_var = tk.IntVar(value=3)
        spin_border = tk.Frame(interval_row, bg="white", highlightthickness=1, highlightbackground=self.colors["border"], padx=5, pady=2)
        spin_border.pack(side=tk.LEFT)

        interval_spinbox = ttk.Spinbox(
            spin_border, from_=1, to=10, textvariable=self.scan_interval_var,
            width=8, font=("Microsoft YaHei", 11)
        )
        interval_spinbox.pack(side=tk.LEFT)
        tk.Label(interval_row, text="秒/次 (越小越灵敏)", font=("Microsoft YaHei", 9), bg="white", fg="#94a3b8").pack(side=tk.LEFT, padx=10)

        # --- 3. 配置管理操作 ---
        btn_frame = tk.Frame(parent, bg=self.colors["content_bg"])
        btn_frame.pack(fill=tk.X, pady=10)

        tk.Button(
            btn_frame, text="✅ 保存当前配置", command=self.save_config,
            bg=self.colors["success"], fg="white", font=("Microsoft YaHei", 10, "bold"),
            relief="flat", padx=30, pady=10, cursor="hand2", activebackground="#047857", activeforeground="white"
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            btn_frame, text="📂 重新加载", command=self.load_config,
            bg=self.colors["primary"], fg="white", font=("Microsoft YaHei", 10),
            relief="flat", padx=20, pady=10, cursor="hand2", activebackground="#1d4ed8", activeforeground="white"
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            btn_frame, text="🔄 恢复默认", command=self.reset_config,
            bg="#f1f5f9", fg="#64748b", font=("Microsoft YaHei", 10),
            relief="flat", padx=20, pady=10, cursor="hand2", activebackground="#e2e8f0"
        ).pack(side=tk.RIGHT)

    def _build_log_content(self, parent):
        """构建日志视图的具体组件"""

        # 日志显示区域
        self.log_text = scrolledtext.ScrolledText(
            parent, height=20, state=tk.DISABLED
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 日志控制按钮
        log_buttons_frame = ttk.Frame(parent)
        log_buttons_frame.pack(fill=tk.X, padx=5, pady=(0, 5))

        tk.Button(log_buttons_frame, text="清空日志", command=self.clear_log,
                  bg="#6b7280", fg="white", font=("Microsoft YaHei", 9),
                  relief="flat", padx=15, pady=5, cursor="hand2", activebackground="#4b5563", activeforeground="white").pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Button(log_buttons_frame, text="保存日志", command=self.save_log,
                  bg=self.colors["primary"], fg="white", font=("Microsoft YaHei", 9),
                  relief="flat", padx=15, pady=5, cursor="hand2", activebackground="#1d4ed8", activeforeground="white").pack(
            side=tk.LEFT
        )

    def initialize_client(self):
        """初始化监控客户端"""
        try:
            # 确保用户身份已设置 (已在 run 中统一处理，这里仅做二次确认)
            if not self.identity_manager.get_user_name():
                self.log_message("未获取到已登录的用户身份")
                return False

            # 获取用户姓名
            user_name = self.identity_manager.get_user_name()
            if not user_name:
                self.log_message("无法获取用户姓名")
                return False

            # 创建客户端实例
            import uuid

            client_id = str(uuid.uuid4())
            self.client = MonitoringClient(client_id, user_name)

            # 设置回调函数
            self.client.on_match_found = self.on_match_found
            self.client.on_connected = self.on_connected
            self.client.on_disconnected = self.on_disconnected
            self.client.on_config_updated = self.on_config_updated

            # 更新用户名显示
            self.update_user_name_display()

            # 加载配置
            self.load_config()

            # 显示窗口
            if self.root:
                self.root.deiconify()

            self.log_message(f"客户端初始化成功，用户: {user_name}")
            return True

        except Exception as e:
            self.log_message(f"客户端初始化失败: {e}")
            return False

    def update_user_name_display(self):
        """更新用户名显示"""
        user_name = self.client.user_name if self.client else "未登录"
        # 更新顶部工具栏
        if hasattr(self, "user_name_label") and self.user_name_label:
            self.user_name_label.config(text=user_name)
        # 更新卡片内部（子视图）
        if hasattr(self, "user_name_label_card") and self.user_name_label_card:
            self.user_name_label_card.config(text=user_name)

    def logout(self):
        """退出登录"""
        if messagebox.askyesno("确认", "确定要退出当前登录并清除身份信息吗？"):
            try:
                # 立即隐藏主窗口
                self.root.withdraw()

                # 停止监控
                if self.client:
                    self.log_message("正在关闭当前监控会话...")
                    # 启动一个线程来执行 shutdown，避免阻塞 GUI 线程
                    def shutdown_and_restart():
                        try:
                            self.client.shutdown()
                            self.client = None

                            # 在 GUI 线程中执行后续操作
                            self.root.after(0, self._finish_logout)
                        except Exception as e:
                            self.logger.error(f"异步关闭客户端失败: {e}")
                            self.root.after(0, self._finish_logout)

                    threading.Thread(target=shutdown_and_restart, daemon=True).start()
                else:
                    self._finish_logout()

            except Exception as e:
                self.log_message(f"准备退出登录失败: {e}")

    def _finish_logout(self):
        """完成退出登录的后续 GUI 操作"""
        try:
            # 窗口已经在 logout() 中被隐藏

            # 清除身份配置
            self.identity_manager.clear_user_config()
            self.log_message("账号信息已清除")

            # 显示登录对话框
            if self.identity_manager.ensure_user_identity(self.root):
                if self.initialize_client():
                    self.log_message("登录成功，客户端已重新初始化")
                else:
                    messagebox.showerror("错误", "重新初始化客户端失败")
                    self.root.destroy()
            else:
                self.log_message("取消登录，程序退出")
                self.root.destroy()
        except Exception as e:
            self.log_message(f"完成操作失败: {e}")
            self.root.deiconify() # 失败时尝试恢复

    def change_user(self):
        """更改用户"""
        try:
            # 隐藏主窗口
            self.root.withdraw()

            # 如果正在监控，先停止
            if self.client and self.client.is_monitoring:
                self.client.stop_monitoring()

            # 如果已连接，先断开
            if self.client and self.client.connected_to_server:
                self.client.disconnect_from_server()

            # 清除当前用户配置
            self.identity_manager.clear_user_config()

            # 提示输入新用户名
            if self.identity_manager.ensure_user_identity(self.root):
                # 更新客户端用户名
                if self.client:
                    new_user_name = self.identity_manager.get_user_name()
                    self.client.user_name = new_user_name
                    self.client.websocket_client.user_name = new_user_name

                # 更新显示
                self.update_user_name_display()
                self.root.deiconify() # 显示主窗口
                self.log_message(
                    f"用户已更改为: {self.identity_manager.get_user_name()}"
                )
            else:
                self.log_message("用户更改已取消")
                self.root.deiconify() # 取消也恢复显示

        except Exception as e:
            self.log_message(f"更改用户失败: {e}")
            self.root.deiconify()

    def toggle_connection(self):
        """切换连接状态"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            if self.client.connected_to_server:
                # 断开连接
                self.log_message("正在主动断开服务器连接...")
                self.client.disconnect_from_server()
            else:
                # 连接服务器
                url_entry = self.server_url_entry.get().strip() if hasattr(self, "server_url_entry") else ""
                server_url = url_entry

                if server_url:
                    # 手动连接到指定服务器
                    self.log_message(f"正在尝试物理连接: {server_url}")
                    # 按钮即时反馈
                    if hasattr(self, "connect_button") and self.connect_button:
                        self.connect_button.config(text="⌛ 连接中...", state=tk.DISABLED)

                    def connect_thread():
                        try:
                            success = self.client.connect_to_server(server_url)
                            if not success:
                                self.root.after(0, lambda: self.log_message("无法建立物理连接，请检查地址是否正确"))
                        finally:
                            # 即使失败也恢复按钮状态，让用户重试
                            self.root.after(0, lambda: self.connect_button.config(state=tk.NORMAL) if hasattr(self, "connect_button") and self.connect_button else None)

                        # 注意：真正的按钮文本更新会在 update_gui (1s一次) 中进行

                    threading.Thread(target=connect_thread, daemon=True).start()
                else:
                    # 启动自动发现
                    self.log_message("未设置地址，切换到自动搜索模式...")
                    if self.client.start_server_discovery():
                        self.log_message("正在发起后台自动搜索...")
                    else:
                        self.log_message("启动自动搜索失败")

        except Exception as e:
            self.log_message(f"连接操作逻辑异常: {e}")
            messagebox.showerror("连接错误", str(e))

    def toggle_monitoring(self):
        """切换监控状态"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            if self.client.is_monitoring:
                # 停止监控
                self.client.stop_monitoring()
                self.log_message("监控已停止")
            else:
                # 开始监控
                if not self.client.connected_to_server:
                    self.log_message("请先连接到服务器")
                    return

                if self.client.start_monitoring():
                    self.log_message("监控已启动")
                else:
                    self.log_message("启动监控失败")

        except Exception as e:
            self.log_message(f"监控操作失败: {e}")

    def reset_match_count(self):
        """重置匹配计数"""
        self.match_count = 0
        self.last_match_time = None
        self.update_match_count_display()
        self.log_message("匹配计数已重置")

    def test_ocr(self):
        """测试OCR功能"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            self.log_message("正在测试OCR功能...")
            texts = self.client.test_ocr()
            if texts:
                self.log_message(f"OCR测试完成，识别到 {len(texts)} 个文字片段:")
                for i, text in enumerate(texts[:5]):  # 只显示前5个
                    self.log_message(f"  {i+1}: {text}")
                if len(texts) > 5:
                    self.log_message(f"  ... 还有 {len(texts)-5} 个文字片段")
            else:
                self.log_message("OCR测试完成，未识别到文字")
        except Exception as e:
            self.log_message(f"OCR测试失败: {e}")

    def test_screenshot(self):
        """测试截图功能"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            self.log_message("正在测试截图功能...")
            screenshot_data = self.client.test_capture()
            if screenshot_data:
                self.log_message(f"截图测试完成，截图大小: {len(screenshot_data)} 字节")
            else:
                self.log_message("截图测试失败")
        except Exception as e:
            self.log_message(f"截图测试失败: {e}")

    def scan_servers(self):
        """扫描服务器"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            self.log_message("正在扫描网络中的服务器...")
            # 按钮反馈
            if hasattr(self, "scan_btn") and self.scan_btn:
                self.scan_btn.config(text="⌛ 扫描中...", state=tk.DISABLED)

            def scan_thread():
                try:
                    servers = self.client.manual_server_scan()
                    self.root.after(0, self.on_scan_complete, servers)
                finally:
                    # 恢复按钮
                    self.root.after(0, lambda: self.scan_btn.config(text="🚀 扫描网络", state=tk.NORMAL) if hasattr(self, "scan_btn") and self.scan_btn else None)

            threading.Thread(target=scan_thread, daemon=True).start()

        except Exception as e:
            self.log_message(f"扫描服务器失败: {e}")
            if hasattr(self, "scan_btn") and self.scan_btn:
                self.scan_btn.config(text="🚀 扫描网络", state=tk.NORMAL)

    def on_scan_complete(self, servers):
        """扫描完成回调"""
        if servers:
            self.log_message(f"发现 {len(servers)} 个服务器:")
            combo_values = []
            self.discovered_servers = {} # 保存 (host:port) -> URL 映射

            for host, port, admin in servers:
                display_name = f"{host}:{port} (管理员: {admin})"
                self.log_message(f"  {display_name}")
                combo_values.append(display_name)
                self.discovered_servers[display_name] = f"ws://{host}:{port}"

            self.server_list_combo["values"] = combo_values

            # 如果当前地址为空且有发现服务器，自动选择第一个
            if not self.server_url_entry.get().strip() and combo_values:
                self.server_list_combo.current(0)
                self.on_server_selected(None)
                self.log_message("已自动选择第一个发现的服务器")
        else:
            self.log_message("未发现可用的服务器")
            self.server_list_combo["values"] = []

    def on_server_selected(self, event):
        """当从下拉列表选择服务器时"""
        selected_text = self.server_list_var.get()
        if selected_text in getattr(self, "discovered_servers", {}):
            url = self.discovered_servers[selected_text]
            self.server_url_entry.delete(0, tk.END)
            self.server_url_entry.insert(0, url)
            self.log_message(f"已选择服务器: {selected_text}")

    def on_auto_discover_changed(self):
        """自动发现设置改变"""
        if self.client:
            enabled = self.auto_discover_var.get()
            self.client.set_auto_discover(enabled)
            self.log_message(f"自动服务器发现已{'启用' if enabled else '禁用'}")

    def save_config(self):
        """保存配置"""
        try:
            config = {
                "server_url": self.server_url_entry.get().strip(),
                "scan_interval": self.scan_interval_var.get(),
                "auto_discover": self.auto_discover_var.get(),
            }

            # 保存到配置文件
            user_config = self.config_manager.load_user_config()
            user_config.update(config)

            if self.config_manager.save_user_config(user_config):
                # 立即应用
                if self.client:
                    self.client.set_auto_discover(config["auto_discover"])
                    self.client.server_url = config["server_url"]

                self.log_message("配置已保存")
            else:
                self.log_message("保存配置失败")

        except Exception as e:
            self.log_message(f"保存配置失败: {e}")

    def load_config(self):
        """加载配置"""
        try:
            user_config = self.config_manager.load_user_config()

            # 更新界面
            server_url = user_config.get("server_url", "")
            if server_url and self.server_url_entry:
                self.server_url_entry.delete(0, tk.END)
                self.server_url_entry.insert(0, server_url)

            scan_interval = user_config.get("scan_interval", 3)
            if self.scan_interval_var:
                self.scan_interval_var.set(scan_interval)

            auto_discover = user_config.get("auto_discover", True)
            if self.auto_discover_var:
                self.auto_discover_var.set(auto_discover)

            # 应用到客户端
            if self.client:
                self.client.set_auto_discover(auto_discover)
                if server_url:
                    self.client.server_url = server_url

            self.log_message("配置已加载")

        except Exception as e:
            self.log_message(f"加载配置失败: {e}")

    def reset_config(self):
        """重置配置"""
        try:
            # 重置界面
            if self.server_url_entry:
                self.server_url_entry.delete(0, tk.END)

            if self.scan_interval_var:
                self.scan_interval_var.set(3)

            if self.auto_discover_var:
                self.auto_discover_var.set(True)

            # 应用到客户端
            if self.client:
                self.client.set_auto_discover(True)

            self.log_message("配置已重置")

        except Exception as e:
            self.log_message(f"重置配置失败: {e}")

    def clear_log(self):
        """清空日志"""
        if self.log_text:
            self.log_text.config(state=tk.NORMAL)
            self.log_text.delete(1.0, tk.END)
            self.log_text.config(state=tk.DISABLED)

    def save_log(self):
        """保存日志"""
        try:
            from tkinter import filedialog

            filename = filedialog.asksaveasfilename(
                title="保存日志",
                defaultextension=".txt",
                filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            )

            if filename and self.log_text:
                content = self.log_text.get(1.0, tk.END)
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(content)
                self.log_message(f"日志已保存到: {filename}")

        except Exception as e:
            self.log_message(f"保存日志失败: {e}")

    def log_message(self, message: str):
        """添加日志消息"""
        try:
            if hasattr(self, "log_text") and self.log_text and self.log_text.winfo_exists():
                timestamp = datetime.now().strftime("%H:%M:%S")
                log_entry = f"[{timestamp}] {message}\n"

                self.log_text.config(state=tk.NORMAL)
                self.log_text.insert(tk.END, log_entry)
                self.log_text.see(tk.END)
                self.log_text.config(state=tk.DISABLED)
        except (tk.TclError, Exception):
            # 这里的异常通常是因为组件已被销毁或窗口正在关闭
            pass

    def start_update_timer(self):
        """启动定时更新"""
        self.update_gui()
        self.update_timer = self.root.after(
            1000, self.start_update_timer
        )  # 每秒更新一次

    def update_gui(self):
        """更新GUI显示"""
        try:
            if not self.client:
                return

            # 更新连接状态
            if self.client.connected_to_server:
                status_text = "● 已连接"
                status_color = "#10b981"  # 绿色
                btn_text = "断开连接"
            else:
                status_text = "● 未连接"
                status_color = "#ef4444"  # 红色
                btn_text = "连接服务器"

            # 顶部状态
            if hasattr(self, "connection_status_label") and self.connection_status_label and self.connection_status_label.winfo_exists():
                self.connection_status_label.config(text=status_text, fg=status_color)

            # 子界面状态
            if hasattr(self, "connection_status_label_sub") and self.connection_status_label_sub and self.connection_status_label_sub.winfo_exists():
                self.connection_status_label_sub.config(text=status_text[2:], foreground=status_color)

            # 按钮文本
            if hasattr(self, "connect_button") and self.connect_button and self.connect_button.winfo_exists():
                self.connect_button.config(text=btn_text)

            # 更新监控状态
            if hasattr(self, "monitoring_status_label") and self.monitoring_status_label and self.monitoring_status_label.winfo_exists():
                if self.client.is_monitoring:
                    self.monitoring_status_label.config(
                        text="监控中", foreground="green"
                    )
                    if hasattr(self, "monitoring_button") and self.monitoring_button and self.monitoring_button.winfo_exists():
                        self.monitoring_button.config(text="停止监控")
                else:
                    self.monitoring_status_label.config(text="未启动", foreground="red")
                    if hasattr(self, "monitoring_button") and self.monitoring_button and self.monitoring_button.winfo_exists():
                        self.monitoring_button.config(text="开始监控")

            # 更新匹配计数
            self.update_match_count_display()

        except Exception as e:
            self.logger.error(f"更新GUI失败: {e}")

    def update_match_count_display(self):
        """更新匹配计数显示"""
        if hasattr(self, "match_count_label") and self.match_count_label and self.match_count_label.winfo_exists():
            self.match_count_label.config(text=str(self.match_count))

    def on_match_found(self, match_event: MatchEvent):
        """匹配事件回调"""
        self.match_count += 1
        self.last_match_time = match_event.timestamp

        # 在主线程中更新GUI
        self.root.after(0, self._update_match_display, match_event)

    def _update_match_display(self, match_event: MatchEvent):
        """更新匹配显示（主线程）"""
        self.log_message(
            f"发现匹配: '{match_event.matched_text}' (类型: {match_event.match_type})"
        )
        self.update_match_count_display()

    def on_connected(self):
        """连接成功回调"""
        self.root.after(0, lambda: self.log_message("已连接到服务器"))

    def on_disconnected(self):
        """断开连接回调"""
        self.root.after(0, lambda: self.log_message("与服务器断开连接"))

    def on_config_updated(self, config: MonitorConfig):
        """配置更新回调"""
        self.root.after(
            0,
            lambda: self.log_message(
                f"收到配置更新，监控模式数: {len(config.monitor_texts)}"
            ),
        )

    def on_closing(self):
        """窗口关闭事件"""
        try:
            # 停止客户端
            if self.client:
                self.client.shutdown()

            # 取消定时器
            if self.update_timer:
                self.root.after_cancel(self.update_timer)

            # 关闭窗口
            self.root.quit()

        except Exception as e:
            self.logger.error(f"关闭程序失败: {e}")
            self.root.quit()

    def run(self):
        """运行GUI"""
        try:
            # 先进行登录验证
            # 创建一个临时的隐藏 root 窗口用于对话框
            temp_root = tk.Tk()
            temp_root.withdraw()

            if not self.identity_manager.ensure_user_identity(temp_root):
                temp_root.destroy()
                return

            # 登录成功，销毁临时窗口
            temp_root.destroy()

            # 创建主GUI
            self.create_gui()

            # 初始化客户端 (这时已有用户信息)
            if not self.initialize_client():
                messagebox.showerror("错误", "客户端初始化失败")
                return

            # 启动GUI主循环
            self.root.mainloop()

        except Exception as e:
            self.logger.error(f"运行GUI失败: {e}")
            # 如果 root 已创建，用它弹窗；否则创建临时的
            try:
                if self.root:
                    messagebox.showerror("错误", f"程序运行失败: {e}")
                else:
                    tr = tk.Tk()
                    tr.withdraw()
                    messagebox.showerror("错误", f"程序运行失败: {e}")
                    tr.destroy()
            except:
                pass


def main():
    """主函数"""
    try:
        # 设置日志
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )

        # 启动GUI
        gui = ClientGUI()
        gui.run()

    except Exception as e:
        print(f"启动GUI失败: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
