"""
现代化服务器界面
使用CustomTkinter的完整服务器应用
"""

import customtkinter as ctk
import threading
import time
from typing import Optional, Dict, Any
from datetime import datetime
import json
import os
from pathlib import Path
import sys

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from server.server_app import ServerApplication
from shared.models import MatchRecord, RecordFilter
from shared.utils import sanitize_filename
from shared.auth_utils import hash_password, verify_password


class ServerLoginDialog:
    """服务端登录对话框"""

    def __init__(self, parent=None):
        self.result = None
        self.dialog = ctk.CTkToplevel(parent) if parent else ctk.CTk()
        self.dialog.title("服务器管理登录")
        self.dialog.geometry("400x300")
        self.dialog.resizable(False, False)

        # 居中显示
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self._create_widgets()

    def _create_widgets(self):
        """创建控件"""
        main_frame = ctk.CTkFrame(self.dialog, fg_color="transparent")
        main_frame.pack(expand=True, fill="both", padx=20, pady=20)

        # 标题
        title_label = ctk.CTkLabel(
            main_frame, text="服务器管理登录", font=ctk.CTkFont(size=20, weight="bold")
        )
        title_label.pack(pady=(0, 20))

        # 用户名
        username_label = ctk.CTkLabel(
            main_frame, text="用户名", font=ctk.CTkFont(size=14)
        )
        username_label.pack(anchor="w", pady=(0, 5))

        self.username_entry = ctk.CTkEntry(
            main_frame,
            placeholder_text="请输入用户名",
            font=ctk.CTkFont(size=12),
            height=35,
        )
        self.username_entry.pack(fill="x", pady=(0, 15))
        self.username_entry.focus()

        # 密码
        password_label = ctk.CTkLabel(
            main_frame, text="密码", font=ctk.CTkFont(size=14)
        )
        password_label.pack(anchor="w", pady=(0, 5))

        self.password_entry = ctk.CTkEntry(
            main_frame,
            placeholder_text="请输入密码",
            font=ctk.CTkFont(size=12),
            height=35,
            show="*",
        )
        self.password_entry.pack(fill="x", pady=(0, 15))

        # 显示/隐藏密码复选框
        self.show_password_var = ctk.BooleanVar()
        show_password_check = ctk.CTkCheckBox(
            main_frame,
            text="显示密码",
            variable=self.show_password_var,
            command=self._toggle_password_visibility,
            font=ctk.CTkFont(size=12),
        )
        show_password_check.pack(anchor="w", pady=(0, 15))

        # 按钮框架
        button_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        button_frame.pack(fill="x", pady=(10, 0))

        # 登录按钮
        login_button = ctk.CTkButton(
            button_frame,
            text="登录",
            command=self._on_login,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=35,
        )
        login_button.pack(side="left", fill="x", expand=True, padx=(0, 5))

        # 取消按钮
        cancel_button = ctk.CTkButton(
            button_frame,
            text="取消",
            command=self._on_cancel,
            font=ctk.CTkFont(size=12),
            height=35,
            fg_color="#9ca3af",
            hover_color="#6b7280",
        )
        cancel_button.pack(side="right", fill="x", expand=True, padx=(5, 0))

        # 绑定回车键
        self.password_entry.bind("<Return>", lambda e: self._on_login())
        self.dialog.bind("<Escape>", lambda e: self._on_cancel())

    def _toggle_password_visibility(self):
        """切换密码显示/隐藏"""
        if self.show_password_var.get():
            self.password_entry.configure(show="")
        else:
            self.password_entry.configure(show="*")

    def _on_login(self):
        """登录按钮事件"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        # 简单验证（在实际应用中应连接数据库验证）
        if username and password:
            # 这里可以添加实际的验证逻辑
            # 对于演示，我们使用默认的admin账户
            if (
                username == "admin" and password == "123456"
            ):  # 在实际应用中不应使用硬编码密码
                self.result = (username, password)
                self.dialog.destroy()
            else:
                # 显示错误信息
                error_label = ctk.CTkLabel(
                    self.dialog,
                    text="用户名或密码错误",
                    text_color="red",
                    font=ctk.CTkFont(size=12),
                )
                error_label.pack(pady=(5, 0))
                error_label.after(3000, error_label.destroy)  # 3秒后自动消失
        else:
            # 显示错误信息
            error_label = ctk.CTkLabel(
                self.dialog,
                text="请输入用户名和密码",
                text_color="red",
                font=ctk.CTkFont(size=12),
            )
            error_label.pack(pady=(5, 0))
            error_label.after(3000, error_label.destroy)  # 3秒后自动消失

    def _on_cancel(self):
        """取消按钮事件"""
        self.result = None
        self.dialog.destroy()

    def show(self):
        """显示对话框并等待结果"""
        self.dialog.wait_window()
        return self.result


class ModernServerApp:
    """现代化服务器应用"""

    def __init__(self):
        # 初始化组件
        self.root = None
        self.app = None
        self.is_running = False

        # 状态变量
        self.client_count = 0
        self.match_count = 0
        self.last_match_time = None
        self.performance_stats = {}

        # UI组件
        self.sidebar_frame = None
        self.main_frame = None
        self.nav_buttons = {}

        # 状态标签
        self.server_status_label = None
        self.client_count_label = None
        self.match_count_label = None
        self.performance_label = None

        # 控制按钮
        self.start_button = None
        self.stop_button = None

        # 日志显示组件
        self.log_textbox = None

        # 定时器
        self.update_timer = None
        self.performance_timer = None

        # 设置默认主题 - 微信风格
        ctk.set_appearance_mode("light")  # 使用浅色主题，类似微信
        ctk.set_default_color_theme("green")  # 使用绿色主题，类似微信

    def run(self):
        """运行主窗口"""
        # 创建主窗口
        self.root = ctk.CTk()
        self.root.title("屏幕监控服务器 - 现代版")
        self.root.geometry("1400x900")
        self.root.minsize(1200, 800)

        # 显示登录对话框
        if not self._show_login_dialog():
            return  # 用户取消登录

        # 创建界面
        self._create_interface()

        # 初始化服务器应用
        if not self._initialize_app():
            return

        # 启动定时更新
        self._start_update_timer()
        self._start_performance_timer()

        # 运行主循环
        self.root.mainloop()

    def _show_login_dialog(self):
        """显示登录对话框"""
        dialog = ServerLoginDialog(self.root)
        result = dialog.show()

        if result:
            username, password = result
            # 可以在这里存储登录信息或进行其他操作
            self.current_user = username
            return True
        else:
            return False

    def _create_interface(self):
        """创建界面"""
        # 配置网格权重
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        # 顶部工具栏
        self._create_top_toolbar()

        # 侧边栏
        self._create_sidebar()

        # 主内容区
        self._create_main_content()

        # 默认显示仪表盘
        self._switch_page("dashboard")

    def _create_top_toolbar(self):
        """创建顶部工具栏"""
        toolbar = ctk.CTkFrame(
            self.root, height=70, corner_radius=0, fg_color="#f0f0f0"
        )  # 浅灰色背景，类似微信
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0, pady=0)
        toolbar.grid_configure(padx=(0, 0), pady=0)

        # 配置toolbar的网格
        toolbar.grid_columnconfigure(0, weight=1)  # 左侧信息
        toolbar.grid_columnconfigure(1, weight=0)  # 右侧按钮

        # 左侧信息
        left_frame = ctk.CTkFrame(toolbar, fg_color="transparent")
        left_frame.grid(row=0, column=0, sticky="w", padx=20, pady=15)

        # 服务器状态
        status_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        status_frame.grid(row=0, column=0, sticky="w")

        status_label = ctk.CTkLabel(
            status_frame, text="🔗 状态:", font=ctk.CTkFont(size=14)  # 增大字体
        )
        status_label.grid(row=0, column=0, sticky="w")

        self.server_status_label = ctk.CTkLabel(
            status_frame,
            text="已停止",
            font=ctk.CTkFont(size=14),
            text_color="#9ca3af",  # 增大字体
        )
        self.server_status_label.grid(row=0, column=1, sticky="w", padx=(5, 20))

        # 客户端计数
        client_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        client_frame.grid(row=0, column=1, sticky="w", padx=(10, 0))

        client_label = ctk.CTkLabel(
            client_frame, text="👥 客户端:", font=ctk.CTkFont(size=14)  # 增大字体
        )
        client_label.grid(row=0, column=0, sticky="w")

        self.client_count_label = ctk.CTkLabel(
            client_frame, text="0", font=ctk.CTkFont(size=14, weight="bold")  # 增大字体
        )
        self.client_count_label.grid(row=0, column=1, sticky="w", padx=(5, 20))

        # 匹配计数
        match_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        match_frame.grid(row=0, column=2, sticky="w", padx=(10, 0))

        match_label = ctk.CTkLabel(
            match_frame, text="🔍 匹配:", font=ctk.CTkFont(size=14)  # 增大字体
        )
        match_label.grid(row=0, column=0, sticky="w")

        self.match_count_label = ctk.CTkLabel(
            match_frame, text="0", font=ctk.CTkFont(size=14, weight="bold")  # 增大字体
        )
        self.match_count_label.grid(row=0, column=1, sticky="w", padx=(5, 20))

        # 性能信息
        perf_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        perf_frame.grid(row=0, column=3, sticky="w", padx=(20, 0))

        perf_label = ctk.CTkLabel(
            perf_frame, text="⚡ 性能:", font=ctk.CTkFont(size=14)  # 增大字体
        )
        perf_label.grid(row=0, column=0, sticky="w")

        self.performance_label = ctk.CTkLabel(
            perf_frame, text="正常", font=ctk.CTkFont(size=14)  # 增大字体
        )
        self.performance_label.grid(row=0, column=1, sticky="w", padx=(5, 0))

        # 右侧按钮
        right_frame = ctk.CTkFrame(toolbar, fg_color="transparent")
        right_frame.grid(row=0, column=1, sticky="e", padx=20, pady=10)

        self.start_button = ctk.CTkButton(
            right_frame,
            text="▶️ 启动服务器",
            command=self._start_server,
            font=ctk.CTkFont(size=14),  # 增大字体
            width=120,
            height=35,
            fg_color="#07c160",  # 微信绿色
            hover_color="#069e51",
        )
        self.start_button.grid(row=0, column=0, padx=(0, 10))

        self.stop_button = ctk.CTkButton(
            right_frame,
            text="⏹️ 停止服务器",
            command=self._stop_server,
            font=ctk.CTkFont(size=14),  # 增大字体
            width=120,
            height=35,
            fg_color="#fa5151",  # 微信红色
            hover_color="#e34a4a",
            state="disabled",
        )
        self.stop_button.grid(row=0, column=1)

        exit_button = ctk.CTkButton(
            right_frame,
            text="🚪 退出",
            command=self._exit_app,
            font=ctk.CTkFont(size=14),  # 增大字体
            width=90,
            height=35,
            fg_color="#8e8e93",  # 灰色
            hover_color="#6e6e73",
        )
        exit_button.grid(row=0, column=2, padx=(10, 0))

    def _create_sidebar(self):
        """创建侧边栏"""
        self.sidebar_frame = ctk.CTkFrame(
            self.root, width=260, corner_radius=0, fg_color="#f5f5f5"
        )  # 浅灰色背景
        self.sidebar_frame.grid(row=1, column=0, sticky="nsew", padx=0, pady=0)

        # 标题
        ctk.CTkLabel(
            self.sidebar_frame,
            text="🖥️ 服务器面板",
            font=ctk.CTkFont(size=16, weight="bold"),
            pady=20,
        ).pack()

        # 导航按钮
        nav_items = [
            ("📊 仪表盘", "dashboard"),
            ("⚙️  配置", "config"),
            ("📋 记录", "records"),
            ("📈 统计", "stats"),
            ("🔧 工具", "tools"),
            ("ℹ️  关于", "about"),
        ]

        for text, page_id in nav_items:
            btn = ctk.CTkButton(
                self.sidebar_frame,
                text=text,
                font=ctk.CTkFont(size=14),  # 增大字体
                anchor="w",
                height=50,  # 增加高度
                border_spacing=10,
                fg_color="transparent",  # 透明背景
                hover_color="#e0e0e0",  # 悬停颜色
                command=lambda p=page_id: self._switch_page(p),
            )
            btn.pack(fill="x", padx=15, pady=3)  # 增加内边距
            self.nav_buttons[page_id] = btn

    def _create_main_content(self):
        """创建主内容区"""
        self.main_frame = ctk.CTkFrame(
            self.root, corner_radius=10, fg_color="white"
        )  # 白色背景
        self.main_frame.grid(row=1, column=1, sticky="nsew", padx=20, pady=20)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        # 创建所有页面
        self._create_all_pages()

    def _create_all_pages(self):
        """创建所有页面"""
        # 仪表盘页面
        self.dashboard_frame = ctk.CTkFrame(self.main_frame)
        self.dashboard_frame.grid(row=0, column=0, sticky="nsew")
        self._create_dashboard_page()

        # 配置页面
        self.config_frame = ctk.CTkFrame(self.main_frame)
        self.config_frame.grid(row=0, column=0, sticky="nsew")
        self._create_config_page()

        # 记录页面
        self.records_frame = ctk.CTkFrame(self.main_frame)
        self.records_frame.grid(row=0, column=0, sticky="nsew")
        self._create_records_page()

        # 统计页面
        self.stats_frame = ctk.CTkFrame(self.main_frame)
        self.stats_frame.grid(row=0, column=0, sticky="nsew")
        self._create_stats_page()

        # 工具页面
        self.tools_frame = ctk.CTkFrame(self.main_frame)
        self.tools_frame.grid(row=0, column=0, sticky="nsew")
        self._create_tools_page()

        # 关于页面
        self.about_frame = ctk.CTkFrame(self.main_frame)
        self.about_frame.grid(row=0, column=0, sticky="nsew")
        self._create_about_page()

        # 隐藏所有页面
        for frame in [
            self.config_frame,
            self.records_frame,
            self.stats_frame,
            self.tools_frame,
            self.about_frame,
        ]:
            frame.grid_remove()

    def _create_dashboard_page(self):
        """创建仪表盘页面"""
        # 使用grid布局管理整个页面
        self.dashboard_frame.grid_columnconfigure(0, weight=1)
        self.dashboard_frame.grid_rowconfigure(1, weight=1)

        # 标题
        title_label = ctk.CTkLabel(
            self.dashboard_frame,
            text="📊 服务器仪表盘",
            font=ctk.CTkFont(size=24, weight="bold"),  # 增大字体
        )
        title_label.grid(row=0, column=0, sticky="w", padx=20, pady=(20, 10))

        # 状态卡片区域
        cards_frame = ctk.CTkFrame(self.dashboard_frame, fg_color="transparent")
        cards_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=10)

        # 配置cards_frame列权重
        cards_frame.grid_columnconfigure((0, 1, 2), weight=1)

        # 服务器状态卡片
        self._create_status_card(
            cards_frame,
            0,
            0,
            "🔗 服务器状态",
            [
                ("status", self.server_status_label),
                ("btn", self._create_control_buttons(cards_frame)),
            ],
        )

        # 客户端状态卡片
        self._create_status_card(
            cards_frame,
            1,
            0,
            "👥 客户端连接",
            [
                ("count", self.client_count_label),
                (
                    "info",
                    ctk.CTkLabel(
                        cards_frame,
                        text="当前连接数",
                        text_color="#9ca3af",
                        font=ctk.CTkFont(size=14),
                    ),  # 增大字体
                ),
            ],
        )

        # 统计卡片
        self._create_status_card(
            cards_frame,
            2,
            0,
            "📈 统计信息",
            [
                ("count", self.match_count_label),
                (
                    "info",
                    ctk.CTkLabel(
                        cards_frame,
                        text="匹配总数",
                        text_color="#9ca3af",
                        font=ctk.CTkFont(size=14),
                    ),  # 增大字体
                ),
            ],
        )

        # 实时监控区域
        live_frame = ctk.CTkFrame(
            self.dashboard_frame, fg_color="white", corner_radius=10
        )  # 白色背景
        live_frame.grid(row=2, column=0, sticky="nsew", padx=20, pady=20)
        live_frame.grid_columnconfigure(0, weight=1)
        live_frame.grid_rowconfigure(0, weight=1)

        log_title = ctk.CTkLabel(
            live_frame,
            text="📝 服务器日志",
            font=ctk.CTkFont(size=16, weight="bold"),  # 增大字体
        )
        log_title.grid(row=0, column=0, sticky="w", padx=20, pady=(15, 10))

        # 日志输出区域
        self.log_textbox = ctk.CTkTextbox(
            live_frame,
            height=200,
            font=ctk.CTkFont(size=12),
            fg_color="#f8f8f8",  # 浅灰色背景
        )
        self.log_textbox.grid(row=1, column=0, sticky="nsew", padx=20, pady=10)
        live_frame.grid_rowconfigure(1, weight=1)

    def _create_status_card(self, parent, col, row, title, widgets):
        """创建状态卡片"""
        card = ctk.CTkFrame(
            parent,
            height=130,
            corner_radius=10,
            fg_color="white",
            border_width=1,
            border_color="#e0e0e0",
        )  # 白色背景，类似微信卡片
        card.grid(row=row, column=col, padx=10, pady=10, sticky="ew", ipadx=5, ipady=5)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(0, weight=0)  # 标题行
        # 为可能的widgets预留行
        for i in range(1, len(widgets) + 1):
            card.grid_rowconfigure(i, weight=0)

        title_label = ctk.CTkLabel(
            card, text=title, font=ctk.CTkFont(size=15, weight="bold")  # 增大字体
        )
        title_label.grid(row=0, column=0, pady=(15, 10))  # 增加内边距

        for i, (widget_type, widget) in enumerate(widgets, start=1):
            if widget_type in ["status", "count", "time", "info"]:
                widget.grid(row=i, column=0, pady=5, padx=15, sticky="ew")  # 增加内边距
            elif widget_type == "btn":
                widget.grid(
                    row=i, column=0, pady=10, padx=25, sticky="ew"
                )  # 增加内边距

    def _create_control_buttons(self, parent):
        """创建控制按钮框架"""
        button_frame = ctk.CTkFrame(parent, fg_color="transparent")
        button_frame.grid(row=0, column=0, pady=15, sticky="ew", padx=10)  # 增加内边距
        button_frame.grid_columnconfigure((0, 1), weight=1)

        self.start_button = ctk.CTkButton(
            button_frame,
            text="▶️ 启动",
            command=self._start_server,
            font=ctk.CTkFont(size=14, weight="bold"),  # 增大字体
            height=35,
            fg_color="#07c160",  # 微信绿色
            hover_color="#069e51",
        )
        self.start_button.grid(row=0, column=0, padx=(0, 10), sticky="ew")

        self.stop_button = ctk.CTkButton(
            button_frame,
            text="⏹️ 停止",
            command=self._stop_server,
            font=ctk.CTkFont(size=14, weight="bold"),  # 增大字体
            height=35,
            fg_color="#fa5151",  # 微信红色
            hover_color="#e34a4a",
            state="disabled",
        )
        self.stop_button.grid(row=0, column=1, sticky="ew")

        return button_frame

    def _create_config_page(self):
        """创建配置页面"""
        # 标题
        ctk.CTkLabel(
            self.config_frame,
            text="⚙️ 服务器配置",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 配置选项卡
        config_notebook = ctk.CTkTabview(self.config_frame)
        config_notebook.pack(fill="both", expand=True, padx=20, pady=10)
        config_notebook.configure(width=300)

        # 服务器配置标签页
        server_tab = config_notebook.add("🌐 服务器")
        self._create_server_config_tab(server_tab)

        # 监控配置标签页
        monitor_tab = config_notebook.add("👁️ 监控")
        self._create_monitor_config_tab(monitor_tab)

        # 数据库配置标签页
        db_tab = config_notebook.add("💾 数据库")
        self._create_db_config_tab(db_tab)

    def _create_server_config_tab(self, parent):
        """创建服务器配置标签页"""
        # 服务器端口
        port_frame = ctk.CTkFrame(parent, fg_color="transparent")
        port_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(port_frame, text="服务器端口:").pack(anchor="w")
        self.server_port_entry = ctk.CTkEntry(
            port_frame, placeholder_text="例如: 8765", height=35
        )
        self.server_port_entry.pack(fill="x", pady=(5, 10))
        self.server_port_entry.insert(0, "8765")  # 默认端口

        # 最大连接数
        max_conn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        max_conn_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(max_conn_frame, text="最大连接数:").pack(anchor="w")
        self.max_conn_var = ctk.IntVar(value=10)
        max_conn_slider = ctk.CTkSlider(
            max_conn_frame,
            from_=1,
            to=100,
            number_of_steps=99,
            variable=self.max_conn_var,
        )
        max_conn_slider.pack(fill="x", pady=(5, 5))

        self.max_conn_label = ctk.CTkLabel(
            max_conn_frame, text="10", font=ctk.CTkFont(size=12)
        )
        self.max_conn_label.pack(anchor="w")

    def _create_monitor_config_tab(self, parent):
        """创建监控配置标签页"""
        # 保留配置相关组件
        ctk.CTkLabel(
            parent,
            text="监控配置将在后续版本中实现",
            font=ctk.CTkFont(size=12),
            text_color="#9ca3af",
        ).pack(pady=50)

    def _create_db_config_tab(self, parent):
        """创建数据库配置标签页"""
        # 数据库配置相关组件
        ctk.CTkLabel(
            parent,
            text="数据库配置将在后续版本中实现",
            font=ctk.CTkFont(size=12),
            text_color="#9ca3af",
        ).pack(pady=50)

    def _create_records_page(self):
        """创建记录页面"""
        # 标题
        ctk.CTkLabel(
            self.records_frame,
            text="📋 监控记录",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 控制区域
        control_frame = ctk.CTkFrame(self.records_frame)
        control_frame.pack(fill="x", padx=20, pady=10)

        # 筛选和搜索
        search_frame = ctk.CTkFrame(control_frame, fg_color="transparent")
        search_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkEntry(search_frame, placeholder_text="搜索记录...").pack(
            side="left", fill="x", expand=True, padx=(0, 10)
        )

        ctk.CTkButton(search_frame, text="🔍", width=40).pack(side="left")

        # 记录列表
        self.records_textbox = ctk.CTkTextbox(
            self.records_frame, wrap="word", font=ctk.CTkFont(size=12)
        )
        self.records_textbox.pack(fill="both", expand=True, padx=20, pady=10)

    def _create_stats_page(self):
        """创建统计页面"""
        # 标题
        ctk.CTkLabel(
            self.stats_frame,
            text="📈 统计信息",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 统计卡片区域
        stats_cards_frame = ctk.CTkFrame(self.stats_frame)
        stats_cards_frame.pack(fill="x", padx=20, pady=10)
        stats_cards_frame.grid_columnconfigure((0, 1), weight=1)

        # 总览统计
        overview_frame = ctk.CTkFrame(stats_cards_frame)
        overview_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        ctk.CTkLabel(
            overview_frame, text="总览", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(pady=10)

        self.total_matches_label = ctk.CTkLabel(overview_frame, text="总计匹配: 0")
        self.total_matches_label.pack()

        self.today_matches_label = ctk.CTkLabel(overview_frame, text="今日匹配: 0")
        self.today_matches_label.pack()

        # 性能统计
        perf_frame = ctk.CTkFrame(stats_cards_frame)
        perf_frame.grid(row=0, column=1, padx=10, pady=10, sticky="ew")

        ctk.CTkLabel(
            perf_frame, text="性能", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(pady=10)

        self.fps_label = ctk.CTkLabel(perf_frame, text="FPS: 0")
        self.fps_label.pack()

        self.memory_label = ctk.CTkLabel(perf_frame, text="内存: 0 MB")
        self.memory_label.pack()

    def _create_tools_page(self):
        """创建工具页面"""
        # 标题
        ctk.CTkLabel(
            self.tools_frame,
            text="🔧 服务器工具",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 工具按钮网格
        tools_grid = ctk.CTkFrame(self.tools_frame)
        tools_grid.pack(fill="both", expand=True, padx=20, pady=10)
        tools_grid.grid_columnconfigure((0, 1), weight=1)
        tools_grid.grid_rowconfigure((0, 1), weight=1)

        # 第一行工具
        self._create_tool_button(
            tools_grid, 0, 0, "🔍 测试连接", self._test_connection, "测试服务器连接功能"
        )
        self._create_tool_button(
            tools_grid, 0, 1, "📊 性能测试", self._performance_test, "服务器性能测试"
        )

        # 第二行工具
        self._create_tool_button(
            tools_grid, 1, 0, "🗑️ 清空日志", self._clear_logs, "清空服务器日志"
        )
        self._create_tool_button(
            tools_grid, 1, 1, "⚙️ 诊断", self._diagnose_system, "系统诊断工具"
        )

    def _create_tool_button(self, parent, row, col, text, command, tooltip):
        """创建工具按钮"""
        btn = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=80,
        )
        btn.grid(row=row, column=col, padx=10, pady=10, sticky="ew")

        # 添加提示标签
        tip_label = ctk.CTkLabel(
            parent, text=tooltip, font=ctk.CTkFont(size=10), text_color="#9ca3af"
        )
        tip_label.grid(row=row, column=col, sticky="s", padx=10, pady=(0, 5))

    def _create_about_page(self):
        """创建关于页面"""
        # 标题
        ctk.CTkLabel(
            self.about_frame,
            text="ℹ️ 关于服务器",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 应用信息
        info_frame = ctk.CTkFrame(self.about_frame)
        info_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(
            info_frame, text="屏幕监控服务器", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=10)

        ctk.CTkLabel(
            info_frame,
            text="版本: 2.0.0\n现代化UI，增强安全性，优化性能",
            font=ctk.CTkFont(size=12),
            justify="left",
        ).pack(pady=(0, 10))

        # 版权信息
        copyright_frame = ctk.CTkFrame(self.about_frame, fg_color="transparent")
        copyright_frame.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(
            copyright_frame,
            text="© 2023-2026 屏幕监控系统. 保留所有权利.",
            font=ctk.CTkFont(size=10),
            text_color="#9ca3af",
        ).pack()

    def _switch_page(self, page_id: str):
        """切换页面"""
        # 隐藏所有页面
        all_frames = [
            self.dashboard_frame,
            self.config_frame,
            self.records_frame,
            self.stats_frame,
            self.tools_frame,
            self.about_frame,
        ]
        for frame in all_frames:
            frame.grid_remove()

        # 显示选中的页面
        page_map = {
            "dashboard": self.dashboard_frame,
            "config": self.config_frame,
            "records": self.records_frame,
            "stats": self.stats_frame,
            "tools": self.tools_frame,
            "about": self.about_frame,
        }

        if page_id in page_map:
            page_map[page_id].grid()

        # 更新按钮状态
        for btn_id, btn in self.nav_buttons.items():
            if btn_id == page_id:
                btn.configure(fg_color=("gray75", "gray25"))
            else:
                btn.configure(fg_color="transparent")

    def _initialize_app(self) -> bool:
        """初始化服务器应用"""
        try:
            self.app = ServerApplication()

            # 设置回调函数
            if self.app and self.app.monitoring_server:
                self.app.monitoring_server.set_gui_callback(self._on_match_event)

            return True
        except Exception as e:
            print(f"初始化服务器应用失败: {e}")
            import traceback

            traceback.print_exc()
            return False

    def _start_server(self):
        """启动服务器"""
        if not self.app:
            return

        try:
            # 在新线程中启动服务器
            threading.Thread(target=self._run_server, daemon=True).start()
            self.is_running = True

            # 更新UI状态
            if self.server_status_label:
                self.server_status_label.configure(text="运行中", text_color="#10b981")

            if self.start_button:
                self.start_button.configure(state="disabled")

            if self.stop_button:
                self.stop_button.configure(state="normal")

            self._add_log("服务器启动成功")

        except Exception as e:
            print(f"启动服务器失败: {e}")
            self._add_log(f"启动服务器失败: {e}")

    def _run_server(self):
        """运行服务器"""
        try:
            if self.app and self.app.monitoring_server:
                # 这里启动WebSocket服务器
                import asyncio

                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

                # 启动服务器
                loop.run_until_complete(self.app.monitoring_server.start_server())
        except Exception as e:
            print(f"服务器运行错误: {e}")
            self._add_log(f"服务器运行错误: {e}")

    def _stop_server(self):
        """停止服务器"""
        if not self.app or not self.is_running:
            return

        try:
            # 停止服务器
            if self.app and self.app.monitoring_server:
                self.app.monitoring_server.stop()

            self.is_running = False

            # 更新UI状态
            if self.server_status_label:
                self.server_status_label.configure(text="已停止", text_color="#ef4444")

            if self.start_button:
                self.start_button.configure(state="normal")

            if self.stop_button:
                self.stop_button.configure(state="disabled")

            self._add_log("服务器已停止")

        except Exception as e:
            print(f"停止服务器失败: {e}")
            self._add_log(f"停止服务器失败: {e}")

    def _on_match_event(self, match_record: MatchRecord):
        """匹配事件回调"""
        self.match_count += 1
        self.last_match_time = match_record.timestamp

        # 在主线程中更新UI
        self.root.after(0, self._update_match_display, match_record)

    def _update_match_display(self, match_record: MatchRecord):
        """更新匹配显示"""
        # 更新计数
        if self.match_count_label:
            self.match_count_label.configure(text=f"{self.match_count}")

        # 更新仪表盘统计
        if hasattr(self, "total_matches_label"):
            self.total_matches_label.configure(text=f"总计匹配: {self.match_count}")

        # 更新日志
        self._add_log(
            f"[{match_record.timestamp.strftime('%H:%M:%S')}] "
            f"客户端 {match_record.client_id} 匹配: {match_record.matched_text}"
        )

    def _start_update_timer(self):
        """启动UI定时更新"""
        self._update_ui()
        self.update_timer = self.root.after(1000, self._start_update_timer)

    def _update_ui(self):
        """更新UI显示"""
        if not self.app:
            return

        # 更新客户端计数
        if self.app and self.app.monitoring_server:
            client_count = len(self.app.monitoring_server.get_connected_clients())
            if self.client_count_label:
                self.client_count_label.configure(text=f"{client_count}")

    def _add_log(self, message: str):
        """添加日志消息"""
        if self.log_textbox:
            self.log_textbox.configure(state="normal")
            self.log_textbox.insert(
                "end",
                f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n",
            )
            self.log_textbox.see("end")
            self.log_textbox.configure(state="disabled")

    def _exit_app(self):
        """退出应用"""
        # 停止服务器
        if self.is_running:
            self._stop_server()

        # 关闭窗口
        if self.root:
            self.root.destroy()

    def _test_connection(self):
        """测试连接"""
        print("执行连接测试...")
        self._add_log("连接测试执行中...")

    def _performance_test(self):
        """性能测试"""
        print("执行性能测试...")
        self._add_log("性能测试执行中...")

    def _clear_logs(self):
        """清空日志"""
        if self.log_textbox:
            self.log_textbox.configure(state="normal")
            self.log_textbox.delete("1.0", "end")
            self.log_textbox.configure(state="disabled")

    def _diagnose_system(self):
        """系统诊断"""
        print("执行系统诊断...")
        self._add_log("系统诊断执行中...")

    def _start_performance_timer(self):
        """启动性能监控定时器"""
        self._update_performance()
        self.performance_timer = self.root.after(2000, self._start_performance_timer)

    def _update_performance(self):
        """更新性能信息"""
        try:
            import psutil
            import os

            # 获取CPU和内存使用率
            cpu_percent = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            memory_used_gb = memory.used / (1024**3)

            # 获取进程内存使用
            process = psutil.Process(os.getpid())
            process_memory = process.memory_info().rss / (1024**2)  # MB

            perf_text = f"CPU: {cpu_percent:.1f}%, 内存: {process_memory:.1f}MB"
            perf_color = (
                "#10b981"
                if cpu_percent < 50
                else "#f59e0b" if cpu_percent < 80 else "#ef4444"
            )

            if self.performance_label:
                self.performance_label.configure(text=perf_text, text_color=perf_color)

        except Exception as e:
            print(f"更新性能信息失败: {e}")


def main():
    """主函数"""
    app = ModernServerApp()
    app.run()


if __name__ == "__main__":
    main()
