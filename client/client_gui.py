"""
客户端图形用户界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext
import threading
import time
import logging
import uuid
import sys
import os
from datetime import datetime
from typing import Optional, Dict, Any
from PIL import Image, ImageTk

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
        self.view_frames = {}
        self.current_view = None
        self.colors = {
            "sidebar_bg": "#0f172a",  # Slate 900
            "sidebar_fg": "#f1f5f9",  # Slate 100
            "sidebar_active": "#3b82f6",  # Blue 500
            "sidebar_hover": "#1e293b",  # Slate 800
            "content_bg": "#f8fafc",  # Slate 50
            "white": "#ffffff",
            "primary": "#2563eb",  # Blue 600
            "danger": "#dc2626",  # Red 600
            "success": "#059669",  # Emerald 600
            "text_main": "#1e293b",  # Slate 800
            "text_muted": "#64748b",  # Slate 500
            "border": "#e2e8f0",  # Slate 200
        }

    def create_gui(self, root=None):
        """创建GUI界面"""
        if root:
            self.root = root
        elif not self.root:
            self.root = tk.Tk()

        self.root.title("屏幕监控客户端")
        self.root.geometry("1000x820")
        self.root.configure(bg=self.colors["content_bg"])
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # 初始隐藏，直到初始化完成
        # self.root.withdraw() # This line is moved to run() method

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
            self.sidebar,
            text="监控客户端",
            font=("Microsoft YaHei", 14, "bold"),
            bg=self.colors["sidebar_bg"],
            fg="white",
            pady=20,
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
            self.view_title_frame,
            text="状态监控",
            font=("Microsoft YaHei", 13, "bold"),
            bg="white",
            fg=self.colors["primary"],
            padx=20,
        )
        self.view_title_label.pack(side=tk.LEFT, fill=tk.Y)

        # --- 视图内容 (增加滚动支持) ---
        self.content_canvas = tk.Canvas(
            self.content_container, bg=self.colors["content_bg"], highlightthickness=0
        )
        self.content_scrollbar = ttk.Scrollbar(
            self.content_container, orient="vertical", command=self.content_canvas.yview
        )

        # 内层容器
        self.content_frame = tk.Frame(self.content_canvas, bg=self.colors["content_bg"])

        # 将内层容器放到画布上
        self.canvas_window = self.content_canvas.create_window(
            (0, 0), window=self.content_frame, anchor="nw"
        )

        # 滚动区域更新 (使用 after_idle 延迟，避免频繁触发)
        self._scroll_update_pending = False

        def _update_scroll_region():
            self._scroll_update_pending = False
            if self.content_canvas.winfo_exists():
                self.content_canvas.configure(
                    scrollregion=self.content_canvas.bbox("all")
                )

        def _configure_frame(event):
            if not self._scroll_update_pending:
                self._scroll_update_pending = True
                self.root.after_idle(_update_scroll_region)

        self.content_frame.bind("<Configure>", _configure_frame)

        # 使画布宽度自适应
        def _configure_canvas(event):
            self.content_canvas.itemconfig(self.canvas_window, width=event.width)

        self.content_canvas.bind("<Configure>", _configure_canvas)
        self.content_canvas.configure(yscrollcommand=self.content_scrollbar.set)

        # 布局画布和滚动条
        self.content_canvas.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(20, 0), pady=10
        )
        self.content_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 鼠标滚轮支持 (仅当鼠标在主内容区时生效)
        def _on_mousewheel(event):
            self.content_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_to_mousewheel(event):
            self.content_canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_from_mousewheel(event):
            self.content_canvas.unbind_all("<MouseWheel>")

        self.content_canvas.bind("<Enter>", _bind_to_mousewheel)
        self.content_canvas.bind("<Leave>", _unbind_from_mousewheel)

        # 默认显示状态视图
        self.switch_view("status")

        # 启动更新定时器
        self.start_update_timer()

    def _setup_styles(self):
        """设置统一的GUI样式"""
        style = ttk.Style()
        style.theme_use("clam")

        # 设置下拉框列表的配色
        self.root.option_add("*TCombobox*Listbox.background", "white")
        self.root.option_add("*TCombobox*Listbox.foreground", "black")
        self.root.option_add("*TCombobox*Listbox.font", ("Microsoft YaHei", 10))

        # 通用框架样式
        style.configure("TFrame", background=self.colors["content_bg"])
        style.configure("Card.TFrame", background="white", relief="flat", borderwidth=1)

        # 标签样式
        style.configure(
            "TLabel",
            background=self.colors["content_bg"],
            foreground=self.colors["text_main"],
            font=("Microsoft YaHei", 10),
        )

        style.configure(
            "Header.TLabel",
            font=("Microsoft YaHei", 11, "bold"),
            foreground=self.colors["text_main"],
        )

        style.configure(
            "Muted.TLabel",
            font=("Microsoft YaHei", 9),
            foreground=self.colors["text_muted"],
        )

        # 输入框样式
        style.configure(
            "TEntry",
            fieldbackground="white",
            bordercolor=self.colors["border"],
            lightcolor=self.colors["border"],
            darkcolor=self.colors["border"],
            font=("Microsoft YaHei", 10),
        )

        style.configure(
            "TCombobox",
            fieldbackground="white",
            bordercolor=self.colors["border"],
            font=("Microsoft YaHei", 10),
        )

        style.configure(
            "TSpinbox",
            fieldbackground="white",
            bordercolor=self.colors["border"],
            font=("Microsoft YaHei", 10),
        )

        style.configure(
            "TCheckbutton",
            background=self.colors["content_bg"],
            font=("Microsoft YaHei", 10),
        )

        # 按钮样式
        style.configure("Action.TButton", font=("Microsoft YaHei", 9), padding=(10, 5))

        style.configure(
            "Primary.TButton",
            font=("Microsoft YaHei", 9, "bold"),
            background=self.colors["primary"],
            foreground="white",
        )
        style.map("Primary.TButton", background=[("active", "#1d4ed8")])

        # LabelFrame 样式
        style.configure(
            "TLabelframe",
            background=self.colors["content_bg"],
            bordercolor=self.colors["border"],
            relief="flat",
            borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label",
            background=self.colors["content_bg"],
            foreground=self.colors["primary"],
            font=("Microsoft YaHei", 10, "bold"),
        )

    def _draw_rounded_rect(self, canvas, x1, y1, x2, y2, radius, **kwargs):
        """在画布上绘制圆角矩形"""
        points = [
            x1 + radius,
            y1,
            x1 + radius,
            y1,
            x2 - radius,
            y1,
            x2 - radius,
            y1,
            x2,
            y1,
            x2,
            y1 + radius,
            x2,
            y1 + radius,
            x2,
            y2 - radius,
            x2,
            y2 - radius,
            x2,
            y2,
            x2 - radius,
            y2,
            x2 - radius,
            y2,
            x1 + radius,
            y2,
            x1 + radius,
            y2,
            x1,
            y2,
            x1,
            y2 - radius,
            x1,
            y2 - radius,
            x1,
            y1 + radius,
            x1,
            y1 + radius,
            x1,
            y1,
        ]
        return canvas.create_polygon(points, **kwargs, smooth=True)

    def create_rounded_button(
        self,
        parent,
        text,
        command,
        bg="#2563eb",
        fg="white",
        width=120,
        height=40,
        font=("Microsoft YaHei", 10, "bold"),
        radius=10,
    ):
        """创建一个圆角按钮"""
        canvas = tk.Canvas(
            parent,
            width=width,
            height=height,
            bg=parent["bg"],
            highlightthickness=0,
            cursor="hand2",
        )

        # 绘制背景
        rect_id = self._draw_rounded_rect(
            canvas, 2, 2, width - 2, height - 2, radius, fill=bg
        )

        # 添加文本
        text_id = canvas.create_text(
            width // 2, height // 2, text=text, fill=fg, font=font
        )

        # 记录 ID 和当前状态以便后续更新
        canvas.rect_id = rect_id
        canvas.text_id = text_id
        canvas.current_bg = bg
        canvas.button_state = tk.NORMAL

        # 绑定事件（只绑定到 Canvas 本身，避免重复触发）
        def on_enter(e):
            if canvas.button_state == tk.NORMAL:
                canvas.itemconfig(
                    rect_id, fill=self._adjust_color(canvas.current_bg, -20)
                )  # 稍微加深

        def on_leave(e):
            if canvas.button_state == tk.NORMAL:
                canvas.itemconfig(rect_id, fill=canvas.current_bg)

        def on_click(e):
            if command and canvas.button_state == tk.NORMAL:
                # 点击反馈：瞬时变色
                canvas.itemconfig(
                    rect_id, fill=self._adjust_color(canvas.current_bg, -40)
                )
                canvas.after(
                    100,
                    lambda: (
                        canvas.itemconfig(rect_id, fill=canvas.current_bg)
                        if canvas.winfo_exists()
                        else None
                    ),
                )
                command()

        # 只绑定到 Canvas 本身，避免重复触发
        canvas.bind("<Enter>", on_enter)
        canvas.bind("<Leave>", on_leave)
        canvas.bind("<Button-1>", on_click)

        return canvas

    def _update_button_text(self, button, text):
        """统一更新普通按钮和圆角按钮的文本"""
        if not button or (
            hasattr(button, "winfo_exists") and not button.winfo_exists()
        ):
            return
        if hasattr(button, "text_id"):  # 圆角按钮 (Canvas)
            button.itemconfig(button.text_id, text=text)
        elif hasattr(button, "config"):  # 普通按钮
            try:
                button.config(text=text)
            except:
                pass

    def _update_status_label(self, label, text, color):
        """更新状态标签文本和颜色"""
        if not label or (hasattr(label, "winfo_exists") and not label.winfo_exists()):
            return
        try:
            label.config(text=text, fg=color)
        except:
            pass

    def _update_button_bg(self, button, color):
        """统一更新普通按钮和圆角按钮的背景色"""
        if not button or (
            hasattr(button, "winfo_exists") and not button.winfo_exists()
        ):
            return
        if hasattr(button, "rect_id"):  # 圆角按钮 (Canvas)
            button.current_bg = color
            button.itemconfig(button.rect_id, fill=color)
        elif hasattr(button, "config"):  # 普通按钮
            try:
                button.config(bg=color)
                if hasattr(button, "configure"):
                    button.configure(activebackground=self._adjust_color(color, -20))
            except:
                pass

    def _update_button_state(self, button, state):
        """统一更新普通按钮和圆角按钮的状态"""
        if not button or (
            hasattr(button, "winfo_exists") and not button.winfo_exists()
        ):
            return
        if hasattr(button, "button_state"):  # 圆角按钮 (Canvas)
            button.button_state = state
            if state == tk.DISABLED:
                button.itemconfig(button.rect_id, fill="#e2e8f0")  # 灰色
                button.configure(cursor="")
            else:
                button.itemconfig(button.rect_id, fill=button.current_bg)
                button.configure(cursor="hand2")
        elif hasattr(button, "config"):  # 普通按钮
            try:
                button.config(state=state)
            except:
                pass

    def _adjust_color(self, hex_color, factor):
        """调整颜色的深浅 (factor 为负加深，正变浅)"""
        hex_color = hex_color.lstrip("#")
        rgb = tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
        new_rgb = tuple(max(0, min(255, c + factor)) for c in rgb)
        return "#%02x%02x%02x" % new_rgb

    def create_rounded_input_container(self, parent, width=300, height=40, radius=10):
        """创建一个圆角输入框容器"""
        canvas = tk.Canvas(
            parent, width=width, height=height, bg=parent["bg"], highlightthickness=0
        )
        self._draw_rounded_rect(
            canvas,
            1,
            1,
            width - 1,
            height - 1,
            radius,
            fill="white",
            outline=self.colors["border"],
        )
        return canvas

    def create_top_toolbar(self):
        """创建顶部工具栏"""
        toolbar = tk.Frame(self.root, bg="white", height=60, bd=1, relief="flat")
        toolbar.pack(side=tk.TOP, fill=tk.X)
        toolbar.pack_propagate(False)

        # 用户信息
        user_frame = tk.Frame(toolbar, bg="white")
        user_frame.pack(side=tk.LEFT, padx=20)

        tk.Label(
            user_frame, text="当前用户:", bg="white", font=("Microsoft YaHei", 9)
        ).pack(side=tk.LEFT)
        self.user_name_label = tk.Label(
            user_frame,
            text="加载中...",
            bg="white",
            font=("Microsoft YaHei", 9, "bold"),
            fg=self.colors["primary"],
        )
        self.user_name_label.pack(side=tk.LEFT, padx=5)

        # 连接状态
        self.connection_status_label = tk.Label(
            toolbar,
            text="● 未连接",
            bg="white",
            font=("Microsoft YaHei", 9),
            fg="#9ca3af",
        )
        self.connection_status_label.pack(side=tk.LEFT, padx=10)

        # 退出登录按钮
        logout_btn = self.create_rounded_button(
            toolbar,
            text="退出登录",
            command=self.logout,
            bg=self.colors["danger"],
            width=100,
            height=35,
            radius=10,
            font=("Microsoft YaHei", 9, "bold"),
        )
        logout_btn.pack(side=tk.RIGHT, padx=20)

        # 切换用户按钮
        change_user_btn = self.create_rounded_button(
            toolbar,
            text="切换用户",
            command=self.change_user,
            bg="#475569",
            width=100,
            height=35,
            radius=10,
            font=("Microsoft YaHei", 9),
        )
        change_user_btn.pack(side=tk.RIGHT)

    def create_nav_buttons(self):
        """创建导航按钮"""
        nav_items = [
            ("📊 状态监控", "status"),
            ("⚙️ 参数配置", "config"),
            ("📝 系统日志", "logs"),
        ]

        for text, view_id in nav_items:
            btn = tk.Button(
                self.sidebar,
                text=text,
                font=("Microsoft YaHei", 11),
                bg=self.colors["sidebar_bg"],
                fg=self.colors["sidebar_fg"],
                relief="flat",
                anchor="w",
                padx=30,
                pady=15,
                cursor="hand2",
                bd=0,
                command=lambda v=view_id: self.switch_view(v),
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
                btn.configure(
                    bg=self.colors["sidebar_bg"], fg=self.colors["sidebar_fg"]
                )

        # 隐藏当前视图 Frame (而不是销毁)
        for frame in self.view_frames.values():
            frame.pack_forget()

        # 如果视图已创建，则直接显示
        if view_id in self.view_frames:
            self.view_frames[view_id].pack(fill=tk.BOTH, expand=True)

            # 特殊处理：有些视图可能即使缓存了也需要刷新数据
            if view_id == "config":
                self.view_title_label.config(text="⚙️ 参数配置")
                # self.load_config() # 缓存后是否需要自动刷新配置？视需求而定，暂时不刷
            elif view_id == "status":
                self.view_title_label.config(text="📊 状态监控")
                # 状态页不需要刷新，它是实时更新的
            elif view_id == "logs":
                self.view_title_label.config(text="📝 系统日志")

            self.current_view = view_id
            return

        # 创建新内容并缓存
        new_frame = ttk.Frame(self.content_frame)
        new_frame.pack(fill=tk.BOTH, expand=True)
        self.view_frames[view_id] = new_frame

        if view_id == "status":
            self.view_title_label.config(text="📊 状态监控")
            self._build_status_content(new_frame)
        elif view_id == "config":
            self.view_title_label.config(text="⚙️ 参数配置")
            self._build_config_content(new_frame)
            self.load_config()
        elif view_id == "logs":
            self.view_title_label.config(text="📝 系统日志")
            self._build_log_content(new_frame)

        self.current_view = view_id

    def _create_card(self, parent, title):
        """创建一个带标题的卡片容器"""
        card = tk.Frame(
            parent,
            bg="white",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
        )
        card.pack(fill=tk.X, pady=(0, 20), ipady=5)

        title_frame = tk.Frame(card, bg="white")
        title_frame.pack(fill=tk.X, padx=15, pady=(12, 10))

        tk.Label(
            title_frame,
            text=title,
            font=("Microsoft YaHei", 10, "bold"),
            bg="white",
            fg=self.colors["primary"],
        ).pack(side=tk.LEFT)

        separator = tk.Frame(card, bg=self.colors["border"], height=1)
        separator.pack(fill=tk.X, padx=15, pady=(0, 15))

        content_body = tk.Frame(card, bg="white")
        content_body.pack(fill=tk.X, padx=20, pady=(0, 15))

        return content_body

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

        tk.Label(
            info_row,
            text="管理员名称:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
        ).pack(side=tk.LEFT)
        self.user_name_label_card = tk.Label(
            info_row,
            text="加载中...",
            font=("Microsoft YaHei", 10, "bold"),
            bg="white",
            fg="#1e293b",
        )
        self.user_name_label_card.pack(side=tk.LEFT, padx=10)

        self.change_user_button = self.create_rounded_button(
            info_row,
            text="更改用户",
            command=self.change_user,
            bg=self.colors["primary"],
            width=100,
            height=32,
            radius=10,
            font=("Microsoft YaHei", 9, "bold"),
        )
        self.change_user_button.pack(side=tk.RIGHT)

        # 客户端ID行
        id_row = tk.Frame(user_body, bg="white")
        id_row.pack(fill=tk.X, pady=(5, 0))
        tk.Label(
            id_row,
            text="客户端ID:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
        ).pack(side=tk.LEFT)
        self.client_id_label = tk.Label(
            id_row,
            text="等待初始化...",
            font=("Microsoft YaHei", 9),
            bg="white",
            fg="#94a3b8",
        )
        self.client_id_label.pack(side=tk.LEFT, padx=10)

        # --- 2. 连接状态卡片 ---
        conn_body = self._create_card(parent, "连接状态")

        conn_row = tk.Frame(conn_body, bg="white")
        conn_row.pack(fill=tk.X)

        tk.Label(
            conn_row,
            text="通信服务器:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
        ).pack(side=tk.LEFT)
        self.connection_status_label_sub = tk.Label(
            conn_row,
            text="未连接",
            font=("Microsoft YaHei", 10, "bold"),
            bg="white",
            fg="#ef4444",
        )
        self.connection_status_label_sub.pack(side=tk.LEFT, padx=10)

        self.connect_button = self.create_rounded_button(
            conn_row,
            text="连接服务器",
            command=self.toggle_connection,
            bg=self.colors["primary"],
            width=130,
            height=38,
            radius=12,
            font=("Microsoft YaHei", 10, "bold"),
        )
        self.connect_button.pack(side=tk.RIGHT)

        # --- 3. 监控概览卡片 ---
        mon_body = self._create_card(parent, "监控概览")

        mon_row = tk.Frame(mon_body, bg="white")
        mon_row.pack(fill=tk.X, pady=5)

        tk.Label(
            mon_row,
            text="监控引擎状态:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
        ).pack(side=tk.LEFT)
        self.monitoring_status_label = tk.Label(
            mon_row,
            text="未启动",
            font=("Microsoft YaHei", 10, "bold"),
            bg="white",
            fg="#ef4444",
        )
        self.monitoring_status_label.pack(side=tk.LEFT, padx=10)

        self.monitoring_button = self.create_rounded_button(
            mon_row,
            text="开始监控",
            command=self.toggle_monitoring,
            bg=self.colors["success"],
            width=130,
            height=38,
            radius=12,
            font=("Microsoft YaHei", 10, "bold"),
        )
        self.monitoring_button.pack(side=tk.RIGHT)

        # --- 4. 实时统计卡片 ---
        stats_body = self._create_card(parent, "实时统计数据")

        stats_row = tk.Frame(stats_body, bg="white")
        stats_row.pack(fill=tk.X)

        tk.Label(
            stats_row,
            text="当前匹配总数:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
        ).pack(side=tk.LEFT)
        self.match_count_label = tk.Label(
            stats_row,
            text="0",
            font=("Microsoft YaHei", 18, "bold"),
            bg="white",
            fg=self.colors["primary"],
        )
        self.match_count_label.pack(side=tk.LEFT, padx=20)

        reset_button = self.create_rounded_button(
            stats_row,
            text="重置计数",
            command=self.reset_match_count,
            bg="#64748b",
            width=90,
            height=30,
            radius=8,
            font=("Microsoft YaHei", 9),
        )
        reset_button.pack(side=tk.RIGHT)

        # --- 5. 调试测试卡片 (底色不同以示区别) ---
        test_body = self._create_card(parent, "调试与疑难解答")

        test_row = tk.Frame(test_body, bg="white")
        test_row.pack(fill=tk.X)

        self.create_rounded_button(
            test_row,
            text="🔍 测试OCR",
            command=self.test_ocr,
            bg="#f1f5f9",
            fg="#475569",
            width=110,
            height=32,
            radius=8,
            font=("Microsoft YaHei", 9),
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.create_rounded_button(
            test_row,
            text="📸 测试截图",
            command=self.test_screenshot,
            bg="#f1f5f9",
            fg="#475569",
            width=110,
            height=32,
            radius=8,
            font=("Microsoft YaHei", 9),
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.create_rounded_button(
            test_row,
            text="🌐 扫描服务器",
            command=self.scan_servers,
            bg="#f1f5f9",
            fg="#475569",
            width=120,
            height=32,
            radius=8,
            font=("Microsoft YaHei", 9),
        ).pack(side=tk.LEFT)

        # 退出程序 (放在所有卡片最下方，作为次要操作)
        tk.Button(
            parent,
            text="退出程序",
            command=self.on_closing,
            bg="white",
            fg="#94a3b8",
            font=("Microsoft YaHei", 9),
            relief="flat",
            pady=10,
            cursor="hand2",
            activebackground="#f1f5f9",
        ).pack(fill=tk.X, pady=(10, 0))

    def _build_config_content(self, parent):
        """构建配置视图的具体组件 - 卡片风格"""

        # --- 1. 服务器连接配置卡片 ---
        server_body = self._create_card(parent, "服务器连接设置")

        # 应用圆角和放大的输入框风格
        def create_styled_entry(parent_frame, label_text, var=None, width=40):
            row = tk.Frame(parent_frame, bg="white")
            row.pack(fill=tk.X, pady=8)

            tk.Label(
                row,
                text=label_text,
                font=("Microsoft YaHei", 10),
                bg="white",
                fg="#64748b",
                width=12,
                anchor="w",
            ).pack(side=tk.LEFT)

            # 使用 Canvas 模拟圆角背景
            canvas_width = 380
            canvas_height = 36
            canvas = tk.Canvas(
                row,
                width=canvas_width,
                height=canvas_height,
                bg="white",
                highlightthickness=0,
            )
            canvas.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

            self._draw_rounded_rect(
                canvas,
                1,
                1,
                canvas_width - 1,
                canvas_height - 1,
                10,
                fill="white",
                outline=self.colors["border"],
            )

            entry = tk.Entry(
                canvas,
                font=("Microsoft YaHei", 10),
                relief="flat",
                bg="white",
                fg="#1e293b",
                insertbackground=self.colors["primary"],
            )
            canvas.create_window(
                canvas_width // 2,
                canvas_height // 2,
                window=entry,
                width=canvas_width - 20,
            )

            if var:
                entry.configure(textvariable=var)
            return entry

        def create_styled_combo(parent_frame, label_text, var, width=37):
            row = tk.Frame(parent_frame, bg="white")
            row.pack(fill=tk.X, pady=8)

            tk.Label(
                row,
                text=label_text,
                font=("Microsoft YaHei", 10),
                bg="white",
                fg="#64748b",
                width=12,
                anchor="w",
            ).pack(side=tk.LEFT)

            combo_border = tk.Frame(
                row,
                bg="white",
                highlightthickness=1,
                highlightbackground=self.colors["border"],
                padx=5,
                pady=2,
            )
            combo_border.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

            # 增加 height=10 使下拉列表更高
            combo = ttk.Combobox(
                combo_border,
                textvariable=var,
                font=("Microsoft YaHei", 11),
                state="readonly",
                height=10,
            )
            combo.pack(fill=tk.X)
            return combo

        # 手动输入地址
        self.server_url_entry = create_styled_entry(server_body, "手动服务器地址:")

        # 发现列表
        self.server_list_var = tk.StringVar()
        # 发现行背景改为淡蓝色，增加辨识度
        发现行 = tk.Frame(
            server_body,
            bg="#eff6ff",
            padx=10,
            pady=5,
            highlightthickness=1,
            highlightbackground="#dbeafe",
        )
        发现行.pack(fill=tk.X, pady=8)
        tk.Label(
            发现行,
            text="自动发现列表:",
            font=("Microsoft YaHei", 10),
            bg="#eff6ff",
            fg="#64748b",
            width=12,
            anchor="w",
        ).pack(side=tk.LEFT)

        combo_border = tk.Frame(
            发现行,
            bg="white",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
            padx=5,
            pady=2,
        )
        combo_border.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        # 增加 height=10
        self.server_list_combo = ttk.Combobox(
            combo_border,
            textvariable=self.server_list_var,
            font=("Microsoft YaHei", 11),
            state="readonly",
            height=10,
        )
        self.server_list_combo.pack(fill=tk.X)
        self.server_list_combo.bind("<<ComboboxSelected>>", self.on_server_selected)

        # 扫描按钮 - 增加圆角支持
        self.stop_scan_btn = self.create_rounded_button(
            发现行,
            text="🛑 停止扫描",
            command=self.stop_scan_gui,
            bg="#f43f5e",
            width=100,
            height=35,
            radius=10,
            font=("Microsoft YaHei", 9),
        )
        # 初始隐藏在交互逻辑中处理

        self.scan_btn = self.create_rounded_button(
            发现行,
            text="🚀 扫描网络",
            command=self.scan_servers,
            bg=self.colors["primary"],
            width=120,
            height=35,
            radius=10,
            font=("Microsoft YaHei", 9, "bold"),
        )
        self.scan_btn.pack(side=tk.RIGHT)

        # 自动发现开关
        self.auto_discover_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            server_body,
            text="后台自动搜索服务器",
            variable=self.auto_discover_var,
            bg="white",
            font=("Microsoft YaHei", 9),
            fg="#64748b",
            activebackground="white",
            cursor="hand2",
            command=self.on_auto_discover_changed,
            selectcolor="white",
        ).pack(anchor="w", pady=(5, 0))

        # --- 2. 监控控制配置卡片 ---
        mon_body = self._create_card(parent, "规则与引擎参数")

        # 扫描间隔
        interval_row = tk.Frame(mon_body, bg="white")
        interval_row.pack(fill=tk.X, pady=8)

        tk.Label(
            interval_row,
            text="捕获刷新频率:",
            font=("Microsoft YaHei", 10),
            bg="white",
            fg="#64748b",
            width=12,
            anchor="w",
        ).pack(side=tk.LEFT)

        self.scan_interval_var = tk.IntVar(value=3)
        spin_border = tk.Frame(
            interval_row,
            bg="white",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
            padx=5,
            pady=2,
        )
        spin_border.pack(side=tk.LEFT)

        interval_spinbox = ttk.Spinbox(
            spin_border,
            from_=1,
            to=10,
            textvariable=self.scan_interval_var,
            width=8,
            font=("Microsoft YaHei", 11),
        )
        interval_spinbox.pack(side=tk.LEFT)
        tk.Label(
            interval_row,
            text="秒/次 (越小越灵敏)",
            font=("Microsoft YaHei", 9),
            bg="white",
            fg="#94a3b8",
        ).pack(side=tk.LEFT, padx=10)

        # --- 3. 配置管理操作 ---
        btn_frame = tk.Frame(parent, bg=self.colors["content_bg"])
        btn_frame.pack(fill=tk.X, pady=10)

        self.save_config_btn = self.create_rounded_button(
            btn_frame,
            text="✅ 保存当前配置",
            command=self.save_config,
            bg=self.colors["success"],
            width=160,
            height=45,
            radius=12,
            font=("Microsoft YaHei", 10, "bold"),
        )
        self.save_config_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.load_config_btn = self.create_rounded_button(
            btn_frame,
            text="📂 重新加载",
            command=self.load_config,
            bg=self.colors["primary"],
            width=130,
            height=45,
            radius=12,
            font=("Microsoft YaHei", 10),
        )
        self.load_config_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.reset_config_btn = self.create_rounded_button(
            btn_frame,
            text="🔄 恢复默认",
            command=self.reset_config,
            bg="#f1f5f9",
            fg="#64748b",
            width=130,
            height=45,
            radius=12,
            font=("Microsoft YaHei", 10),
        )
        self.reset_config_btn.pack(side=tk.RIGHT)

    def _build_log_content(self, parent):
        """构建日志视图的具体组件"""

        # 日志显示区域
        self.log_text = scrolledtext.ScrolledText(parent, height=20, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 日志控制按钮
        log_buttons_frame = ttk.Frame(parent)
        log_buttons_frame.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.clear_log_btn = self.create_rounded_button(
            log_buttons_frame,
            text="清空日志",
            command=self.clear_log,
            bg="#6b7280",
            width=100,
            height=32,
            radius=10,
            font=("Microsoft YaHei", 9),
        )
        self.clear_log_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.save_log_btn = self.create_rounded_button(
            log_buttons_frame,
            text="保存日志",
            command=self.save_log,
            bg=self.colors["primary"],
            width=100,
            height=32,
            radius=10,
            font=("Microsoft YaHei", 9),
        )
        self.save_log_btn.pack(side=tk.LEFT)

    def initialize_client(self):
        """初始化监控客户端"""
        start_time = time.time()
        self.log_message(
            f"开始初始化客户端组件... ({datetime.now().strftime('%H:%M:%S')})"
        )

        try:
            # 确保用户身份已设置 (已在 run 中统一处理，这里仅做二次确认)
            if not self.identity_manager.get_user_name():
                self.log_message("未获取到已登录的用户身份")
                return False

            # 获取用户姓名和密码
            user_name = self.identity_manager.get_user_name()
            password = self.identity_manager.get_password()

            if not user_name:
                self.log_message("无法获取用户姓名")
                return False

            if not password:
                self.log_message("无法获取用户密码")
                return False

            # 创建客户端实例
            client_id = str(uuid.uuid4())
            self.client = MonitoringClient(client_id, user_name)

            # 设置密码（因为 MonitoringClient 会从 identity_manager 获取密码）
            self.client._password = password

            # 设置回调函数
            self.client.on_match_found = self.on_match_found
            self.client.on_connected = self.on_connected
            self.client.on_disconnected = self.on_disconnected
            self.client.on_config_updated = self.on_config_updated
            self.client.on_login_failed = self.on_login_failed

            # 设置外部发现回调
            self.client.on_server_found_ext = self._on_server_found_gui
            self.client.on_discovery_complete_ext = self._on_discovery_complete_gui

            # 更新用户名显示
            self.update_user_name_display()

            # 加载配置
            self.load_config()

            # 显示窗口
            if self.root:
                self.root.deiconify()

            self.log_message(f"客户端初始化成功，用户: {user_name}")
            self.log_message(f"初始化耗时: {time.time() - start_time:.2f}秒")

            # 自动尝试连接服务器
            self._auto_connect_to_server()

            return True

        except Exception as e:
            self.log_message(f"客户端初始化失败: {e}")
            return False

    def _auto_connect_to_server(self):
        """自动连接到服务器"""
        try:
            # 获取服务器地址
            server_url = ""

            # 1. 尝试从输入框获取
            if (
                hasattr(self, "server_url_entry")
                and self.server_url_entry
                and self.server_url_entry.winfo_exists()
            ):
                server_url = self.server_url_entry.get().strip()

            # 2. 如果输入框为空或不存在，从客户端已设置的URL获取
            if not server_url and self.client.server_url:
                server_url = self.client.server_url
                self.log_message(f"使用已保存的服务器地址: {server_url}")

            # 3. 如果还是空，尝试从配置文件加载
            if not server_url:
                user_config = self.config_manager.load_user_config()
                server_url = user_config.get("server_url", "")
                if server_url:
                    self.log_message(f"从配置文件加载服务器地址: {server_url}")

            if server_url:
                # 验证URL格式
                if not server_url.startswith("ws://") and not server_url.startswith(
                    "wss://"
                ):
                    self.log_message(f"地址格式错误，自动添加 ws:// 前缀")
                    server_url = f"ws://{server_url}"

                self.log_message(f"自动连接到服务器: {server_url}")

                # 在后台线程中连接
                def auto_connect_thread():
                    try:
                        success = self.client.connect_to_server(server_url)
                        if not success:
                            if self.root and self.root.winfo_exists():
                                self.root.after(
                                    0,
                                    lambda: self.log_message(
                                        "自动连接失败，请手动点击'连接服务器'按钮"
                                    ),
                                )
                    except Exception as e:
                        if self.root and self.root.winfo_exists():
                            self.root.after(
                                0, lambda: self.log_message(f"自动连接异常: {e}")
                            )

                threading.Thread(target=auto_connect_thread, daemon=True).start()
            else:
                self.log_message("未设置服务器地址，请在配置页面设置或扫描网络")

        except Exception as e:
            self.log_message(f"自动连接失败: {e}")

    def update_user_name_display(self):
        """更新用户名显示"""
        user_name = self.client.user_name if self.client else "未登录"
        # 更新顶部工具栏
        if hasattr(self, "user_name_label") and self.user_name_label:
            self.user_name_label.config(text=user_name)
        # 更新卡片内部（子视图）
        if hasattr(self, "user_name_label_card") and self.user_name_label_card:
            self.user_name_label_card.config(text=user_name)

        # 更新客户端ID
        client_id = self.client.client_id if self.client else "未知"
        if hasattr(self, "client_id_label") and self.client_id_label:
            self.client_id_label.config(text=client_id)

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
            self.root.deiconify()  # 失败时尝试恢复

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
                self.root.deiconify()  # 显示主窗口
                self.log_message(
                    f"用户已更改为: {self.identity_manager.get_user_name()}"
                )
            else:
                self.log_message("用户更改已取消")
                self.root.deiconify()  # 取消也恢复显示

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
                # 连接服务器 - 优先从输入框获取，否则从保存的配置获取
                server_url = ""

                # 1. 尝试从输入框获取
                if (
                    hasattr(self, "server_url_entry")
                    and self.server_url_entry
                    and self.server_url_entry.winfo_exists()
                ):
                    server_url = self.server_url_entry.get().strip()

                # 2. 如果输入框为空或不存在，从客户端已设置的URL获取
                if not server_url and self.client.server_url:
                    server_url = self.client.server_url
                    self.log_message(f"使用已保存的服务器地址: {server_url}")

                # 3. 如果还是空，尝试从配置文件加载
                if not server_url:
                    user_config = self.config_manager.load_user_config()
                    server_url = user_config.get("server_url", "")
                    if server_url:
                        self.log_message(f"从配置文件加载服务器地址: {server_url}")

                if server_url:
                    # 验证URL格式
                    if not server_url.startswith("ws://") and not server_url.startswith(
                        "wss://"
                    ):
                        self.log_message(f"地址格式错误，自动添加 ws:// 前缀")
                        server_url = f"ws://{server_url}"

                    # 手动连接到指定服务器
                    self.log_message(f"正在尝试物理连接: {server_url}")
                    # 按钮即时反馈
                    if hasattr(self, "connect_button") and self.connect_button:
                        self._update_button_text(self.connect_button, "⌛ 连接中...")
                        self._update_button_state(self.connect_button, tk.DISABLED)

                    def connect_thread():
                        try:
                            success = self.client.connect_to_server(server_url)
                            if not success:
                                if self.root and self.root.winfo_exists():
                                    self.root.after(
                                        0,
                                        lambda: self.log_message(
                                            "无法建立连接，请检查服务器是否启动"
                                        ),
                                    )
                                    self.root.after(
                                        0,
                                        lambda: messagebox.showwarning(
                                            "连接失败",
                                            f"无法连接到服务器:\n{server_url}\n\n请确认:\n1. 服务器已启动\n2. 地址和端口正确\n3. 网络畅通",
                                        ),
                                    )
                        except Exception as e:
                            if self.root and self.root.winfo_exists():
                                self.root.after(
                                    0, lambda: self.log_message(f"连接异常: {e}")
                                )
                        finally:
                            # 即使失败也恢复按钮状态，让用户重试
                            if self.root and self.root.winfo_exists():
                                self.root.after(
                                    0,
                                    lambda: (
                                        self._update_button_state(
                                            self.connect_button, tk.NORMAL
                                        )
                                        if hasattr(self, "connect_button")
                                        and self.connect_button
                                        else None
                                    ),
                                )

                        # 注意：真正的按钮文本更新会在 update_gui (1s一次) 中进行

                    threading.Thread(target=connect_thread, daemon=True).start()
                else:
                    # 没有任何地址可用
                    self.log_message("未设置服务器地址，请先在配置页面设置或扫描服务器")
                    messagebox.showwarning(
                        "无服务器地址",
                        "请先在【参数配置】页面设置服务器地址，或使用【扫描网络】功能发现服务器。",
                    )

        except Exception as e:
            self.log_message(f"连接操作逻辑异常: {e}")
            messagebox.showerror("连接错误", str(e))

    def toggle_monitoring(self):
        """切换监控状态（带防抖和确认提示）"""
        # 防止重复点击 (Debounce - 1秒)
        current_time = time.time()
        if (
            hasattr(self, "_last_toggle_time")
            and current_time - self._last_toggle_time < 1.0
        ):
            self.log_message("操作过于频繁，已忽略")
            return
        self._last_toggle_time = current_time

        # 检查是否初始化
        if not self.client:
            self.log_message("客户端未初始化")
            messagebox.showwarning("错误", "客户端未初始化，请先启动客户端")
            return

        # 检查连接状态
        self.log_message(
            f"点击监控按钮: 连接状态={self.client.connected_to_server}, 监控状态={self.client.is_monitoring}"
        )

        if not self.client.connected_to_server:
            # 有时候 connected_to_server 状态更新可能有延迟，尝试检查 websocket
            if (
                self.client
                and hasattr(self.client, "websocket_client")
                and self.client.websocket_client
                and self.client.websocket_client.is_connected()
            ):
                self.client.connected_to_server = True
                self.log_message("修正连接状态为: 已连接")
            else:
                self.log_message("无法启动: 未连接服务器")
                messagebox.showwarning("无法启动", "请先连接到服务器后再开始监控。")
                return

        try:
            if self.client.is_monitoring:
                # 停止监控
                self.client.stop_monitoring()
                self._update_button_text(self.monitoring_button, "开始监控")
                if hasattr(self, "root"):
                    self.root.after(
                        0,
                        lambda: self._update_button_bg(
                            self.monitoring_button, self.colors["success"]
                        ),
                    )
                self._update_status_label(
                    self.monitoring_status_label, "未启动", "#ef4444"
                )
                self.log_message("监控已停止")
            else:
                # 开始监控
                if self.client.start_monitoring():
                    self.log_message("监控已启动")
                    self._update_button_text(self.monitoring_button, "停止监控")
                    if hasattr(self, "root"):
                        self.root.after(
                            0,
                            lambda: self._update_button_bg(
                                self.monitoring_button, self.colors["danger"]
                            ),
                        )
                    self._update_status_label(
                        self.monitoring_status_label, "运行中", "#22c55e"
                    )
                else:
                    self.log_message("启动监控失败，请检查配置")
                    messagebox.showerror(
                        "启动失败",
                        "启动监控失败，请确保已正确加载配置。\n\n建议：\n1. 点击'保存配置'按钮\n2. 检查监控规则是否已设置\n3. 查看日志了解详细错误",
                    )

        except Exception as e:
            self.log_message(f"监控操作失败: {e}")
            import traceback

            traceback.print_exc()
            messagebox.showerror("操作失败", f"监控操作失败：\n{str(e)}")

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

                result_str = "\n".join(texts[:5])
                if len(texts) > 5:
                    result_str += f"\n... (共 {len(texts)} 个)"
                messagebox.showinfo(
                    "OCR测试结果", f"识别成功 ({len(texts)} 个片段):\n\n{result_str}"
                )

            else:
                self.log_message("OCR测试完成，未识别到文字")
                messagebox.showinfo("OCR测试结果", "未识别到任何文字")
        except Exception as e:
            self.log_message(f"OCR测试失败: {e}")
            messagebox.showerror("OCR测试失败", str(e))

    def test_screenshot(self):
        """测试截图功能"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            self.log_message("正在测试截图功能...")
            screenshot_data = self.client.test_capture()
            if screenshot_data:
                size_kb = len(screenshot_data) / 1024
                self.log_message(f"截图测试完成，截图大小: {len(screenshot_data)} 字节")
                messagebox.showinfo(
                    "截图测试成功", f"截图成功！\n大小: {size_kb:.2f} KB"
                )
            else:
                self.log_message("截图测试失败")
                messagebox.showerror("截图测试失败", "未能获取屏幕截图数据")
        except Exception as e:
            self.log_message(f"截图测试失败: {e}")
            messagebox.showerror("截图测试失败", str(e))

    def scan_servers(self):
        """扫描服务器"""
        if not self.client:
            self.log_message("客户端未初始化")
            return

        try:
            self.log_message("正在扫描网络中的服务器...")
            # 按钮反馈：变色并禁用，显示停止按钮
            if hasattr(self, "scan_btn") and self.scan_btn:
                self._update_button_text(self.scan_btn, "⌛ 扫描中...")
                self._update_button_bg(self.scan_btn, "#f59e0b")  # 变为橘黄色
                self._update_button_state(self.scan_btn, tk.DISABLED)

                if hasattr(self, "stop_scan_btn"):
                    self.stop_scan_btn.pack(side=tk.RIGHT, padx=5)

            def scan_thread():
                try:
                    servers = self.client.manual_server_scan()
                    self.root.after(0, self.on_scan_complete, servers)
                except Exception as e:
                    self.logger.error(f"扫描执行异常: {e}")
                    self.root.after(0, self.on_scan_complete, [])
                finally:
                    # 恢复按钮状态会在 on_scan_complete 中处理
                    pass

            threading.Thread(target=scan_thread, daemon=True).start()

        except Exception as e:
            self.log_message(f"准备扫描失败: {e}")
            self._restore_scan_buttons()

    def stop_scan_gui(self):
        """停止扫描的 GUI 处理"""
        if self.client:
            self.log_message("正在请求停止扫描...")
            self.client.stop_scan()
            if hasattr(self, "stop_scan_btn"):
                self._update_button_state(self.stop_scan_btn, tk.DISABLED)
                self._update_button_text(self.stop_scan_btn, "正在停止...")

    def _restore_scan_buttons(self):
        """恢复扫描相关按钮的原始状态"""
        if hasattr(self, "scan_btn") and self.scan_btn:
            self._update_button_text(self.scan_btn, "🚀 扫描网络")
            self._update_button_bg(self.scan_btn, self.colors["primary"])
            self._update_button_state(self.scan_btn, tk.NORMAL)

        if hasattr(self, "stop_scan_btn") and self.stop_scan_btn:
            self.stop_scan_btn.pack_forget()
            self._update_button_state(self.stop_scan_btn, tk.NORMAL)
            self._update_button_text(self.stop_scan_btn, "🛑 停止扫描")

    def _on_server_found_gui(self, host: str, port: int, admin: str):
        """后台发现服务器时的 GUI 回调 (由 MonitoringClient 调用)"""
        display_name = f"{host}:{port} (管理员: {admin})"

        def update_ui():
            if not hasattr(self, "server_list_combo") or not self.server_list_combo:
                return
            if not self.server_list_combo.winfo_exists():
                return

            # 避免重复添加
            try:
                current_values = list(self.server_list_combo["values"])
                if display_name not in current_values:
                    current_values.append(display_name)
                    self.server_list_combo["values"] = current_values
                    self.discovered_servers[display_name] = f"ws://{host}:{port}"
                    self.log_message(f"后台发现新服务器: {display_name}")

                    # 如果当前地址为空，自动选择它
                    if (
                        hasattr(self, "server_url_entry")
                        and self.server_url_entry
                        and self.server_url_entry.winfo_exists()
                    ):
                        current_url = self.server_url_entry.get().strip()
                        if not current_url:
                            self.server_list_combo.current(len(current_values) - 1)
                            self.on_server_selected(None)
            except Exception:
                pass  # Widget destroyed during update

        if self.root and self.root.winfo_exists():
            self.root.after(0, update_ui)

    def _on_discovery_complete_gui(self, servers):
        """后台发现完成时的 GUI 回调"""
        if not servers:
            return

        def update_ui():
            self.log_message(f"后台自动搜索完成，共找到 {len(servers)} 个服务器")
            # 可以在这里做全量刷新，但目前 _on_server_found_gui 已经做了增量更新
            pass

        if self.root and self.root.winfo_exists():
            self.root.after(0, update_ui)

    def on_scan_complete(self, servers):
        """手动扫描完成回调"""
        self._restore_scan_buttons()

        if servers:
            self.log_message(f"发现 {len(servers)} 个服务器:")
            combo_values = []
            self.discovered_servers = {}  # 保存 (host:port) -> URL 映射

            for host, port, admin in servers:
                display_name = f"{host}:{port} (管理员: {admin})"
                self.log_message(f"  {display_name}")
                combo_values.append(display_name)
                self.discovered_servers[display_name] = f"ws://{host}:{port}"

            if (
                hasattr(self, "server_list_combo")
                and self.server_list_combo
                and self.server_list_combo.winfo_exists()
            ):
                self.server_list_combo["values"] = combo_values

            # 如果当前地址为空且有发现服务器，自动选择第一个
            current_url = self.server_url_entry.get().strip()
            if not current_url and combo_values:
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
            # 获取当前界面上的值 (如果控件存在)
            server_url = (
                self.server_url_entry.get().strip()
                if hasattr(self, "server_url_entry")
                and self.server_url_entry
                and self.server_url_entry.winfo_exists()
                else ""
            )
            scan_interval = (
                self.scan_interval_var.get()
                if hasattr(self, "scan_interval_var") and self.scan_interval_var
                else 3
            )
            auto_discover = (
                self.auto_discover_var.get()
                if hasattr(self, "auto_discover_var") and self.auto_discover_var
                else True
            )

            config = {
                "server_url": server_url,
                "scan_interval": scan_interval,
                "auto_discover": auto_discover,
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
                messagebox.showinfo(
                    "保存成功",
                    f"配置已成功保存！\n\n服务器地址: {server_url or '(未设置)'}\n扫描间隔: {scan_interval} 秒",
                )
            else:
                self.log_message("保存配置失败")
                messagebox.showerror("保存失败", "无法保存配置文件，请检查磁盘权限。")

        except Exception as e:
            self.log_message(f"保存配置失败: {e}")
            messagebox.showerror("保存失败", f"保存配置时发生错误:\n{e}")

    def load_config(self):
        """加载配置"""
        try:
            user_config = self.config_manager.load_user_config()
            self.log_message(f"加载配置: {user_config}")  # Debug log

            # 更新界面
            server_url = user_config.get("server_url", "")
            if hasattr(self, "server_url_entry") and self.server_url_entry:
                try:
                    if self.server_url_entry.winfo_exists():
                        self.server_url_entry.delete(0, tk.END)
                        if server_url:
                            self.server_url_entry.insert(0, server_url)
                except Exception:
                    pass

            scan_interval = user_config.get("scan_interval", 3)
            if hasattr(self, "scan_interval_var") and self.scan_interval_var:
                self.scan_interval_var.set(scan_interval)

            auto_discover = user_config.get("auto_discover", True)
            if hasattr(self, "auto_discover_var") and self.auto_discover_var:
                self.auto_discover_var.set(auto_discover)

            # 应用到客户端
            if self.client:
                self.client.set_auto_discover(auto_discover)
                if server_url:
                    self.client.server_url = server_url
                elif (
                    not self.client.server_url and server_url
                ):  # explicit set if missing
                    self.client.server_url = server_url

            self.log_message("配置已应用到客户端")

        except Exception as e:
            self.log_message(f"加载配置失败: {e}")

    def reset_config(self):
        """重置配置"""
        try:
            # 重置界面
            if (
                hasattr(self, "server_url_entry")
                and self.server_url_entry
                and self.server_url_entry.winfo_exists()
            ):
                self.server_url_entry.delete(0, tk.END)

            if hasattr(self, "scan_interval_var") and self.scan_interval_var:
                self.scan_interval_var.set(3)

            if hasattr(self, "auto_discover_var") and self.auto_discover_var:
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

    def log_message(self, message):
        """记录日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}\n"
        print(message)  # 控制台输出

        if hasattr(self, "log_text") and self.log_text:
            try:
                if self.log_text.winfo_exists():
                    self.log_text.configure(state=tk.NORMAL)
                    self.log_text.insert(tk.END, formatted_message)
                    self.log_text.see(tk.END)
                    self.log_text.configure(state=tk.DISABLED)
            except Exception:
                pass

    def start_update_timer(self):
        """启动定时更新"""
        self.update_gui()
        if self.root and self.root.winfo_exists():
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
                btn_bg = self.colors["danger"]
            else:
                status_text = "● 未连接"
                status_color = "#ef4444"  # 红色
                btn_text = "连接服务器"
                btn_bg = self.colors["primary"]

            # 顶部状态
            if (
                hasattr(self, "connection_status_label")
                and self.connection_status_label
                and self.connection_status_label.winfo_exists()
            ):
                self.connection_status_label.config(text=status_text, fg=status_color)

            # 子界面状态
            if (
                hasattr(self, "connection_status_label_sub")
                and self.connection_status_label_sub
                and self.connection_status_label_sub.winfo_exists()
            ):
                self.connection_status_label_sub.config(
                    text=status_text[2:], foreground=status_color
                )

            # 按钮文本和背景
            if hasattr(self, "connect_button"):
                self._update_button_text(self.connect_button, btn_text)
                self._update_button_bg(self.connect_button, btn_bg)

            # 更新监控状态
            if (
                hasattr(self, "monitoring_status_label")
                and self.monitoring_status_label
                and self.monitoring_status_label.winfo_exists()
            ):
                if self.client.is_monitoring:
                    self.monitoring_status_label.config(
                        text="监控中", foreground="green"
                    )
                    if hasattr(self, "monitoring_button"):
                        self._update_button_text(self.monitoring_button, "停止监控")
                        self._update_button_bg(
                            self.monitoring_button, self.colors["danger"]
                        )
                else:
                    self.monitoring_status_label.config(text="未启动", foreground="red")
                    if hasattr(self, "monitoring_button"):
                        self._update_button_text(self.monitoring_button, "开始监控")
                        self._update_button_bg(
                            self.monitoring_button, self.colors["success"]
                        )

            # 更新匹配计数
            self.update_match_count_display()

        except Exception as e:
            self.logger.error(f"更新GUI失败: {e}")

    def update_match_count_display(self):
        """更新匹配计数显示"""
        if (
            hasattr(self, "match_count_label")
            and self.match_count_label
            and self.match_count_label.winfo_exists()
        ):
            self.match_count_label.config(text=str(self.match_count))

    def on_match_found(self, match_event: MatchEvent):
        """匹配事件回调"""
        self.match_count += 1
        self.last_match_time = match_event.timestamp

        # 在主线程中更新GUI
        if self.root and self.root.winfo_exists():
            self.root.after(0, self._update_match_display, match_event)

    def _update_match_display(self, match_event: MatchEvent):
        """更新匹配显示（主线程）"""
        self.log_message(
            f"发现匹配: '{match_event.matched_text}' (类型: {match_event.match_type})"
        )
        self.update_match_count_display()

    def on_connected(self):
        """连接成功回调"""
        if hasattr(self, "root") and self.root and self.root.winfo_exists():
            self.root.after(0, lambda: self.log_message("已连接到服务器，正在登录..."))

        self._update_connection_ui(True)
        # 重新发送一次身份信息以确保服务端更新
        try:
            if self.client and hasattr(self.client, "websocket_client"):
                # 优先从配置或应用上下文中获取用户名，而不是依赖 UI 标签
                user_name = None

                # 尝试1: 从 UI 获取
                if hasattr(self, "user_name_label"):
                    try:
                        name_text = self.user_name_label.cget("text")
                        if name_text and name_text != "加载中...":
                            user_name = name_text
                    except:
                        pass

                # 尝试2: 如果 UI 没准备好，尝试从 monitor_client 的配置获取 (如果有)
                if not user_name:
                    # 此时 self.client 可能还没有 loaded config，但我们可以尝试读取 self.app.config_manager
                    # 或者是 self.client 应该已经有了 user_name 属性?
                    # 查看 monitoring_client.py 发现 MonitoringClient 初始化时传入 user_name
                    if hasattr(self.client, "user_name") and self.client.user_name:
                        user_name = self.client.user_name

                if user_name:
                    # 异步发送登录/身份更新
                    import asyncio

                    if self.client.websocket_client.loop:
                        # 优先从 client 对象获取密码，如果不存在则从 identity_manager 获取
                        password = getattr(self.client, "_password", "")
                        if not password:
                            password = self.client.identity_manager.get_password()
                        asyncio.run_coroutine_threadsafe(
                            self.client.websocket_client.login(user_name, password),
                            self.client.websocket_client.loop,
                        )
                    self.log_message(f"已发送登录请求: {user_name}")
                else:
                    self.log_message("无法获取用户名，暂未请求登录")
        except Exception as e:
            self.log_message(f"自动重登录失败: {e}")

    def on_disconnected(self):
        """断开连接回调"""
        if self.root and self.root.winfo_exists():
            self.root.after(0, lambda: self.log_message("与服务器断开连接"))

        # 如果是因为登录失败而断开，显示警告
        if (
            hasattr(self, "client")
            and self.client
            and hasattr(self.client, "_login_failed")
        ):
            if self.client._login_failed:
                if self.root and self.root.winfo_exists():
                    self.root.after(
                        0, lambda: self.log_message("登录失败，请检查用户名和密码")
                    )
                delattr(self.client, "_login_failed")

        # 更新UI状态
        self._update_connection_ui(False)

        # 如果正在监控，停止监控
        if self.client and self.client.is_monitoring:
            self.log_message("连接断开，停止监控")
            try:
                self.client.stop_monitoring()
            except Exception as e:
                self.logger.error(f"停止监控失败: {e}")

        # 显示错误提示
        if self.root and self.root.winfo_exists():
            self.root.after(
                0,
                lambda: messagebox.showwarning(
                    "连接断开", "与服务器的连接已断开，请重新连接。"
                ),
            )

    def on_login_failed(self, message: str):
        """登录失败回调"""
        if self.root and self.root.winfo_exists():
            self.root.after(0, lambda: self.log_message(f"登录失败: {message}"))
            self.root.after(
                0,
                lambda: messagebox.showerror(
                    "登录失败", f"登录失败：{message}\n\n请检查用户名和密码是否正确。"
                ),
            )

        # 更新UI状态
        self._update_connection_ui(False)

        # 重置用户身份信息，强制用户重新登录
        if hasattr(self, "client") and self.client:
            self.client.connected_to_server = False
            # 重置用户名显示
            if hasattr(self, "user_name_label") and self.user_name_label:
                self.user_name_label.config(text="未登录")
            if hasattr(self, "user_name_label_card") and self.user_name_label_card:
                self.user_name_label_card.config(text="未登录")

    def on_config_updated(self, config: MonitorConfig):
        """配置更新回调"""
        if self.root and self.root.winfo_exists():
            self.root.after(
                0,
                lambda: self.log_message(
                    f"收到配置更新，监控模式数: {len(config.monitor_texts)}"
                ),
            )

    def on_closing(self):
        """窗口关闭事件"""
        try:
            # 停止客户端 (增加异常捕获，确保不影响窗口关闭)
            if self.client:
                try:
                    self.client.shutdown()
                except Exception as e:
                    self.logger.error(f"客户端关停逻辑异常: {e}")

            # 取消定时器
            if self.update_timer:
                try:
                    self.root.after_cancel(self.update_timer)
                except:
                    pass

            # 立即销毁根窗口资源，实现瞬间关闭
            self.root.destroy()

            # 强制退出程序，确保所有线程和进程都被终止
            import sys
            import os

            os._exit(0)

        except Exception as e:
            self.logger.error(f"关闭程序失败: {e}")
            # 最后的兜底：强制退出
            import sys
            import os

            os._exit(0)

    def run(self):
        """运行GUI"""
        try:
            # 1. 创建唯一的全局 Root
            if not self.root:
                self.root = tk.Tk()
            self.root.withdraw()

            # 2. 每次启动都显示登录对话框，不自动使用保存的凭据
            # 这样可以确保每次连接都是全新的登录状态，避免服务器重启后状态不同步的问题
            login_result = self.identity_manager.prompt_for_login(self.root)

            if not login_result:
                # 用户取消登录，退出程序
                self.logger.info("用户取消登录，程序退出")
                self.root.destroy()
                return

            # 3. 登录成功，构建完整 GUI
            self.create_gui(self.root)

            # 4. 初始化客户端业务 (这时已有用户信息)
            if not self.initialize_client():
                # initialize_client 失败会弹窗，这里安全退出
                if self.root and self.root.winfo_exists():
                    self.root.destroy()
                return

            # 5. 启动GUI主循环
            self.root.mainloop()

        except Exception as e:
            self.logger.error(f"运行GUI程序崩溃: {e}", exc_info=True)
            try:
                # 最后的错误兜底弹窗
                err_root = tk.Tk()
                err_root.withdraw()
                messagebox.showerror("启动失败", f"程序运行时发生致命错误:\n{e}")
                err_root.destroy()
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
