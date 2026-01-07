"""
现代化客户端实现
使用CustomTkinter的完整客户端应用
"""

import customtkinter as ctk
import threading
import time
from typing import Optional, Dict, Any
from datetime import datetime
import json
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from client.auth.login_manager import secure_login
from client.auth.secure_identity_manager import (
    get_identity_manager,
    is_user_authenticated,
)
from client.utils.performance_optimizer import (
    OptimizedMonitoringClient,
    get_performance_optimizer,
)
from shared.utils import generate_id


class ModernClientApp:
    """现代化客户端应用"""

    def __init__(self):
        # 初始化组件
        self.root = None
        self.client = None
        self.identity_manager = get_identity_manager()
        self.optimizer = get_performance_optimizer()

        # 状态变量
        self.is_monitoring = False
        self.match_count = 0
        self.last_match_time = None
        self.performance_stats = {}

        # UI组件
        self.sidebar_frame = None
        self.main_frame = None
        self.nav_buttons = {}

        # 状态标签
        self.connection_status_label = None
        self.monitoring_status_label = None
        self.match_count_label = None
        self.user_name_label = None
        self.performance_label = None

        # 控制按钮
        self.connect_button = None
        self.monitoring_button = None

        # 定时器
        self.update_timer = None
        self.performance_timer = None

        # 设置默认主题
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

    def show_login_dialog(self):
        """显示登录对话框"""
        result = secure_login()
        if result:
            username, password = result
            # 尝试认证用户
            authenticated = self.identity_manager.authenticate_user(username, password)
            if authenticated:
                return True
            else:
                # 登录失败，再次显示登录对话框
                return self.show_login_dialog()
        return False

    def run(self):
        """运行主窗口"""
        # 首先进行身份验证
        if not is_user_authenticated():
            if not self.show_login_dialog():
                return  # 用户取消登录

        # 创建主窗口
        self.root = ctk.CTk()
        self.root.title("屏幕监控客户端 - 现代版")
        self.root.geometry("1400x900")
        self.root.minsize(1200, 800)

        # 创建界面
        self._create_interface()

        # 初始化监控客户端
        if not self._initialize_client():
            return

        # 启动定时更新
        self._start_update_timer()
        self._start_performance_timer()

        # 运行主循环
        self.root.mainloop()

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
        toolbar = ctk.CTkFrame(self.root, height=60, corner_radius=0)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0, pady=0)
        toolbar.grid_configure(padx=(0, 0), pady=0)

        # 左侧信息
        left_frame = ctk.CTkFrame(toolbar, fg_color="transparent")
        left_frame.pack(side="left", padx=20, pady=10)

        # 用户信息
        user_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        user_frame.pack(side="left")

        ctk.CTkLabel(user_frame, text="👤 用户:", font=ctk.CTkFont(size=12)).pack(
            side="left"
        )

        self.user_name_label = ctk.CTkLabel(
            user_frame,
            text=self.identity_manager.get_username() or "未登录",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.user_name_label.pack(side="left", padx=(5, 20))

        # 连接状态
        status_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        status_frame.pack(side="left")

        ctk.CTkLabel(status_frame, text="🔗 状态:", font=ctk.CTkFont(size=12)).pack(
            side="left"
        )

        self.connection_status_label = ctk.CTkLabel(
            status_frame, text="未连接", font=ctk.CTkFont(size=12), text_color="#9ca3af"
        )
        self.connection_status_label.pack(side="left", padx=(5, 0))

        # 性能信息
        perf_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        perf_frame.pack(side="left", padx=(20, 0))

        ctk.CTkLabel(perf_frame, text="⚡ 性能:", font=ctk.CTkFont(size=12)).pack(
            side="left"
        )

        self.performance_label = ctk.CTkLabel(
            perf_frame, text="正常", font=ctk.CTkFont(size=12)
        )
        self.performance_label.pack(side="left", padx=(5, 0))

        # 右侧按钮
        right_frame = ctk.CTkFrame(toolbar, fg_color="transparent")
        right_frame.pack(side="right", padx=20, pady=10)

        ctk.CTkButton(
            right_frame,
            text="🔄 切换用户",
            command=self._change_user,
            font=ctk.CTkFont(size=12),
            width=100,
            height=30,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            right_frame,
            text="🚪 退出",
            command=self._logout,
            font=ctk.CTkFont(size=12),
            width=80,
            height=30,
            fg_color="#dc2626",
            hover_color="#b91c1c",
        ).pack(side="left")

    def _create_sidebar(self):
        """创建侧边栏"""
        self.sidebar_frame = ctk.CTkFrame(self.root, width=240, corner_radius=0)
        self.sidebar_frame.grid(row=1, column=0, sticky="nsew", padx=0, pady=0)

        # 标题
        ctk.CTkLabel(
            self.sidebar_frame,
            text="📋 监控面板",
            font=ctk.CTkFont(size=18, weight="bold"),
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
                font=ctk.CTkFont(size=13),
                anchor="w",
                height=45,
                border_spacing=10,
                command=lambda p=page_id: self._switch_page(p),
            )
            btn.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[page_id] = btn

    def _create_main_content(self):
        """创建主内容区"""
        self.main_frame = ctk.CTkFrame(self.root, corner_radius=10)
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
        # 标题
        ctk.CTkLabel(
            self.dashboard_frame,
            text="📊 仪表盘",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 状态卡片区域
        cards_frame = ctk.CTkFrame(self.dashboard_frame)
        cards_frame.pack(fill="x", padx=20, pady=10)

        # 使用grid布局排列卡片
        cards_frame.grid_columnconfigure((0, 1, 2), weight=1)

        # 连接状态卡片
        self._create_status_card(
            cards_frame,
            0,
            0,
            "🔗 连接状态",
            [
                ("status", self.connection_status_label),
                ("btn", self._create_connect_button(cards_frame)),
            ],
        )

        # 监控状态卡片
        self._create_status_card(
            cards_frame,
            1,
            0,
            "👁️ 监控状态",
            [
                (
                    "status",
                    ctk.CTkLabel(cards_frame, text="未启动", text_color="#ef4444"),
                ),
                ("btn", self._create_monitoring_button(cards_frame)),
            ],
        )

        # 统计卡片
        self._create_status_card(
            cards_frame,
            2,
            0,
            "📈 统计信息",
            [
                ("count", ctk.CTkLabel(cards_frame, text="匹配数: 0")),
                ("time", ctk.CTkLabel(cards_frame, text="最后匹配: 无")),
            ],
        )

        # 实时监控区域
        live_frame = ctk.CTkFrame(self.dashboard_frame)
        live_frame.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            live_frame, text="📡 实时监控", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", padx=20, pady=(10, 10))

        # 监控输出区域
        self.monitor_output = ctk.CTkTextbox(
            live_frame, height=200, state="disabled", font=ctk.CTkFont(size=12)
        )
        self.monitor_output.pack(fill="both", expand=True, padx=20, pady=10)

    def _create_status_card(self, parent, col, row, title, widgets):
        """创建状态卡片"""
        card = ctk.CTkFrame(parent, height=120)
        card.grid(row=row, column=col, padx=10, pady=10, sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=14, weight="bold")).pack(
            pady=10
        )

        for widget_type, widget in widgets:
            if widget_type in ["status", "count", "time"]:
                widget.pack(pady=2)
            elif widget_type == "btn":
                widget.pack(pady=5, padx=20, fill="x")

    def _create_connect_button(self, parent):
        """创建连接按钮"""
        self.connect_button = ctk.CTkButton(
            parent,
            text="🔌 连接服务器",
            command=self._toggle_connection,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=30,
        )
        return self.connect_button

    def _create_monitoring_button(self, parent):
        """创建监控按钮"""
        self.monitoring_button = ctk.CTkButton(
            parent,
            text="▶️ 开始监控",
            command=self._toggle_monitoring,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=30,
            fg_color="#10b981",
            hover_color="#059669",
        )
        return self.monitoring_button

    def _create_config_page(self):
        """创建配置页面"""
        # 标题
        ctk.CTkLabel(
            self.config_frame,
            text="⚙️ 系统配置",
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

        # 通知配置标签页
        notification_tab = config_notebook.add("🔔 通知")
        self._create_notification_config_tab(notification_tab)

    def _create_server_config_tab(self, parent):
        """创建服务器配置标签页"""
        # 服务器地址
        addr_frame = ctk.CTkFrame(parent, fg_color="transparent")
        addr_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(addr_frame, text="服务器地址:").pack(anchor="w")
        self.server_addr_entry = ctk.CTkEntry(
            addr_frame, placeholder_text="例如: ws://localhost:8765", height=35
        )
        self.server_addr_entry.pack(fill="x", pady=(5, 10))

        # 自动发现选项
        self.auto_discover_var = ctk.BooleanVar(value=True)
        discover_check = ctk.CTkCheckBox(
            parent, text="启用自动服务器发现", variable=self.auto_discover_var
        )
        discover_check.pack(anchor="w", padx=20, pady=5)

        # 扫描服务器按钮
        ctk.CTkButton(
            parent, text="🔍 扫描可用服务器", command=self._scan_servers, height=35
        ).pack(fill="x", padx=20, pady=15)

    def _create_monitor_config_tab(self, parent):
        """创建监控配置标签页"""
        # 扫描间隔
        interval_frame = ctk.CTkFrame(parent, fg_color="transparent")
        interval_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(interval_frame, text="扫描间隔:").pack(anchor="w")

        self.scan_interval_var = ctk.IntVar(value=3)
        interval_slider = ctk.CTkSlider(
            interval_frame,
            from_=1,
            to=10,
            number_of_steps=9,
            variable=self.scan_interval_var,
            command=self._on_interval_change,
        )
        interval_slider.pack(fill="x", pady=(5, 5))

        self.interval_label = ctk.CTkLabel(
            interval_frame, text="3 秒", font=ctk.CTkFont(size=12)
        )
        self.interval_label.pack(anchor="w")

        # 监控区域设置
        region_frame = ctk.CTkFrame(parent, fg_color="transparent")
        region_frame.pack(fill="x", padx=20, pady=15)

        ctk.CTkLabel(region_frame, text="监控区域:").pack(anchor="w")
        self.region_option = ctk.CTkOptionMenu(
            region_frame,
            values=["全屏", "自定义区域", "窗口"],
            command=self._on_region_change,
        )
        self.region_option.pack(fill="x", pady=(5, 0))

    def _create_notification_config_tab(self, parent):
        """创建通知配置标签页"""
        # 提示音选项
        audio_frame = ctk.CTkFrame(parent, fg_color="transparent")
        audio_frame.pack(fill="x", padx=20, pady=10)

        self.audio_notify_var = ctk.BooleanVar(value=True)
        audio_check = ctk.CTkCheckBox(
            audio_frame, text="启用声音通知", variable=self.audio_notify_var
        )
        audio_check.pack(anchor="w")

        # 通知音量
        volume_frame = ctk.CTkFrame(parent, fg_color="transparent")
        volume_frame.pack(fill="x", padx=20, pady=15)

        ctk.CTkLabel(volume_frame, text="通知音量:").pack(anchor="w")

        self.volume_var = ctk.IntVar(value=50)
        volume_slider = ctk.CTkSlider(
            volume_frame,
            from_=0,
            to=100,
            variable=self.volume_var,
            command=self._on_volume_change,
        )
        volume_slider.pack(fill="x", pady=(5, 5))

        self.volume_label = ctk.CTkLabel(
            volume_frame, text="50%", font=ctk.CTkFont(size=12)
        )
        self.volume_label.pack(anchor="w")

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
            text="🔧 实用工具",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 工具按钮网格
        tools_grid = ctk.CTkFrame(self.tools_frame)
        tools_grid.pack(fill="both", expand=True, padx=20, pady=10)
        tools_grid.grid_columnconfigure((0, 1), weight=1)
        tools_grid.grid_rowconfigure((0, 1), weight=1)

        # 第一行工具
        self._create_tool_button(
            tools_grid, 0, 0, "🔍 OCR测试", self._test_ocr, "对当前屏幕执行OCR测试"
        )
        self._create_tool_button(
            tools_grid, 0, 1, "📸 截图测试", self._test_screenshot, "测试截图功能"
        )

        # 第二行工具
        self._create_tool_button(
            tools_grid, 1, 0, "🗑️ 清空记录", self._clear_records, "清空所有监控记录"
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
            text="ℹ️ 关于应用",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        # 应用信息
        info_frame = ctk.CTkFrame(self.about_frame)
        info_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(
            info_frame, text="屏幕监控客户端", font=ctk.CTkFont(size=16, weight="bold")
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

    def _initialize_client(self) -> bool:
        """初始化监控客户端"""
        try:
            if not is_user_authenticated():
                return False

            username = self.identity_manager.get_username()
            client_id = generate_id()

            # 使用优化的客户端
            self.client = OptimizedMonitoringClient(client_id, username)

            # 设置回调函数
            self.client._client.on_match_found = self._on_match_found
            self.client._client.on_connected = self._on_connected
            self.client._client.on_disconnected = self._on_disconnected
            self.client._client.on_config_updated = self._on_config_updated

            return True
        except Exception as e:
            print(f"初始化客户端失败: {e}")
            import traceback

            traceback.print_exc()
            return False

    def _toggle_connection(self):
        """切换连接状态"""
        if not self.client:
            return

        try:
            if self.client._client.connected_to_server:
                # 断开连接
                self.client._client.disconnect_from_server()
            else:
                # 连接服务器
                server_url = self.server_addr_entry.get().strip()
                if server_url:
                    self.client._client.connect_to_server(server_url)
                else:
                    # 尝试自动发现
                    self.client._client.start_server_discovery()
        except Exception as e:
            print(f"连接操作失败: {e}")

    def _toggle_monitoring(self):
        """切换监控状态"""
        if not self.client:
            return

        try:
            if self.client._client.is_monitoring:
                self.client.stop_monitoring()
            else:
                if not self.client._client.connected_to_server:
                    print("请先连接到服务器")
                    return
                self.client.start_monitoring()
        except Exception as e:
            print(f"监控操作失败: {e}")

    def _on_match_found(self, match_event):
        """匹配事件回调"""
        self.match_count += 1
        self.last_match_time = match_event.timestamp

        # 在主线程中更新UI
        self.root.after(0, self._update_match_display, match_event)

    def _update_match_display(self, match_event):
        """更新匹配显示"""
        # 更新计数
        if self.match_count_label:
            self.match_count_label.configure(text=f"匹配数: {self.match_count}")

        # 更新仪表盘统计
        if hasattr(self, "total_matches_label"):
            self.total_matches_label.configure(text=f"总计匹配: {self.match_count}")

        # 更新监控输出区域
        if hasattr(self, "monitor_output"):
            self.monitor_output.configure(state="normal")
            self.monitor_output.insert(
                "end",
                f"[{match_event.timestamp.strftime('%H:%M:%S')}] "
                f"发现匹配: {match_event.matched_text}\n",
            )
            self.monitor_output.see("end")
            self.monitor_output.configure(state="disabled")

    def _on_connected(self):
        """连接成功回调"""
        self.root.after(0, self._update_connection_status, True)

    def _on_disconnected(self):
        """断开连接回调"""
        self.root.after(0, self._update_connection_status, False)

    def _update_connection_status(self, connected: bool):
        """更新连接状态显示"""
        if connected:
            self.connection_status_label.configure(text="已连接", text_color="#10b981")
            if self.connect_button:
                self.connect_button.configure(text="🔌 断开连接")
        else:
            self.connection_status_label.configure(text="未连接", text_color="#ef4444")
            if self.connect_button:
                self.connect_button.configure(text="🔌 连接服务器")

    def _on_config_updated(self, config):
        """配置更新回调"""
        print(f"配置已更新，监控项数量: {len(config.monitor_texts)}")

    def _start_update_timer(self):
        """启动UI定时更新"""
        self._update_ui()
        self.update_timer = self.root.after(1000, self._start_update_timer)

    def _start_performance_timer(self):
        """启动性能监控定时器"""
        self._update_performance()
        self.performance_timer = self.root.after(2000, self._start_performance_timer)

    def _update_ui(self):
        """更新UI显示"""
        if not self.client:
            return

        # 更新监控状态
        is_monitoring = self.client._client.is_monitoring
        if is_monitoring != self.is_monitoring:
            self.is_monitoring = is_monitoring
            if self.monitoring_status_label:
                status_text = "监控中" if is_monitoring else "未启动"
                color = "#10b981" if is_monitoring else "#ef4444"
                self.monitoring_status_label.configure(
                    text=status_text, text_color=color
                )

            if self.monitoring_button:
                self.monitoring_button.configure(
                    text="⏹️ 停止监控" if is_monitoring else "▶️ 开始监控",
                    fg_color="#ef4444" if is_monitoring else "#10b981",
                )

    def _update_performance(self):
        """更新性能信息"""
        try:
            stats = self.optimizer.get_performance_stats()
            self.performance_stats = stats

            # 更新性能标签
            fps = stats.get("fps", 0)
            mem = stats.get("memory_usage", 0)

            perf_text = f"FPS: {fps:.1f}, 内存: {mem:.1f}MB"
            perf_color = "#10b981" if fps > 10 else "#f59e0b" if fps > 5 else "#ef4444"

            if self.performance_label:
                self.performance_label.configure(text=perf_text, text_color=perf_color)

            # 更新统计页面
            if hasattr(self, "fps_label"):
                self.fps_label.configure(text=f"FPS: {fps:.1f}")
            if hasattr(self, "memory_label"):
                self.memory_label.configure(text=f"内存: {mem:.1f} MB")

        except Exception as e:
            print(f"更新性能信息失败: {e}")

    def _on_interval_change(self, value):
        """间隔变化回调"""
        interval = int(float(value))
        self.interval_label.configure(text=f"{interval} 秒")

        if self.client and self.client._client.config:
            self.client._client.config.scan_interval = interval

    def _on_volume_change(self, value):
        """音量变化回调"""
        volume = int(float(value))
        self.volume_label.configure(text=f"{volume}%")

    def _on_region_change(self, value):
        """区域变化回调"""
        print(f"监控区域设置为: {value}")

    def _scan_servers(self):
        """扫描服务器"""
        if not self.client:
            return

        try:
            servers = self.client._client.manual_server_scan()
            if servers:
                # 显示第一个找到的服务器
                host, port, admin = servers[0]
                server_url = f"ws://{host}:{port}"
                self.server_addr_entry.delete(0, "end")
                self.server_addr_entry.insert(0, server_url)
        except Exception as e:
            print(f"扫描服务器失败: {e}")

    def _test_ocr(self):
        """测试OCR功能"""
        if self.client:
            try:
                texts = self.client._client.test_ocr()
                print(f"OCR测试完成，识别到 {len(texts)} 个文字")
            except Exception as e:
                print(f"OCR测试失败: {e}")

    def _test_screenshot(self):
        """测试截图功能"""
        if self.client:
            try:
                data = self.client._client.test_capture()
                if data:
                    print(f"截图测试完成，大小: {len(data)} 字节")
                else:
                    print("截图测试失败")
            except Exception as e:
                print(f"截图测试失败: {e}")

    def _clear_records(self):
        """清空记录"""
        if hasattr(self, "records_textbox"):
            self.records_textbox.configure(state="normal")
            self.records_textbox.delete("1.0", "end")
            self.records_textbox.configure(state="disabled")

        # 清空监控输出
        if hasattr(self, "monitor_output"):
            self.monitor_output.configure(state="normal")
            self.monitor_output.delete("1.0", "end")
            self.monitor_output.configure(state="disabled")

    def _diagnose_system(self):
        """系统诊断"""
        print("执行系统诊断...")
        # 这里可以添加更多诊断逻辑
        print("诊断完成")

    def _change_user(self):
        """切换用户"""
        self._logout()
        if self.show_login_dialog():
            # 更新用户显示
            if self.user_name_label:
                self.user_name_label.configure(
                    text=self.identity_manager.get_username()
                )

    def _logout(self):
        """退出登录"""
        self.identity_manager.logout()

        # 关闭客户端
        if self.client:
            self.client.shutdown()

        # 关闭定时器
        if self.update_timer:
            self.root.after_cancel(self.update_timer)
        if self.performance_timer:
            self.root.after_cancel(self.performance_timer)

        # 关闭窗口
        if self.root:
            self.root.destroy()

        # 重新显示登录界面
        if self.show_login_dialog():
            self.run()


def main():
    """主函数"""
    app = ModernClientApp()
    app.run()


if __name__ == "__main__":
    main()
