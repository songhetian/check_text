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

from server.server_app import ServerApplication
from shared.models import MatchRecord, RecordFilter
from shared.utils import sanitize_filename


class ServerGUI:
    """服务器图形用户界面"""

    def __init__(self):
        try:
            self.app = ServerApplication()
            self.logger = logging.getLogger(__name__)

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

    def create_gui(self):
        """创建GUI界面"""
        self.root = tk.Tk()
        self.root.title("屏幕监控服务器")
        self.root.geometry("1200x800")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # 检查初始化错误
        if hasattr(self, "_init_error"):
            messagebox.showerror("启动失败", f"程序初始化失败，请检查配置或数据库连接：\n\n{self._init_error}")
            self.root.destroy()
            return

        # 创建主菜单
        self.create_menu()

        # 创建工具栏
        self.create_toolbar()

        # 创建主界面
        self.create_main_interface()

        # 注册拖拽上传
        windnd.hook_dropfiles(self.root, func=self.on_file_drop)

        # 启动事件循环线程
        self.start_event_loop()

        # 启动定时更新
        self.start_update_timer()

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
            toolbar, text="启动服务器", command=self.start_server
        )
        self.start_btn.pack(side=tk.LEFT, padx=2)

        self.stop_btn = ttk.Button(
            toolbar, text="停止服务器", command=self.stop_server, state=tk.DISABLED
        )
        self.stop_btn.pack(side=tk.LEFT, padx=2)

        # 分隔符
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=5)

        # 状态标签
        self.status_label = ttk.Label(toolbar, text="服务器未启动", foreground="red")
        self.status_label.pack(side=tk.LEFT, padx=10)

        # 客户端计数
        self.client_count_label = ttk.Label(toolbar, text="连接客户端: 0")
        self.client_count_label.pack(side=tk.RIGHT, padx=10)

    def create_main_interface(self):
        """创建主界面"""
        # 创建选项卡控件
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 客户端状态选项卡
        self.create_clients_tab()

        # 配置管理选项卡
        self.create_config_tab()

        # 日志查看选项卡
        self.create_logs_tab()

        # 截图查看选项卡
        self.create_screenshot_tab()

        # 历史记录选项卡
        self.create_history_tab()

        # 用户管理选项卡
        self.create_users_tab()

    def create_clients_tab(self):
        """创建客户端状态选项卡"""
        clients_frame = ttk.Frame(self.notebook)
        self.notebook.add(clients_frame, text="客户端状态")

        # 客户端列表
        list_frame = ttk.LabelFrame(clients_frame, text="连接的客户端")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 创建Treeview
        columns = ("ID", "用户姓名", "IP地址", "状态", "连接时间", "最后活动")
        self.clients_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=10
        )

        # 设置列标题
        for col in columns:
            self.clients_tree.heading(col, text=col)
            width = 100 if col == "ID" else 150
            self.clients_tree.column(col, width=width)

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

        ttk.Button(btn_frame, text="刷新列表", command=self.refresh_clients).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(btn_frame, text="远程启动监控", command=lambda: self.control_client_monitoring(True)).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(btn_frame, text="远程停止监控", command=lambda: self.control_client_monitoring(False)).pack(
            side=tk.LEFT, padx=2
        )

    def create_config_tab(self):
        """创建配置管理选项卡"""
        config_frame = ttk.Frame(self.notebook)
        self.notebook.add(config_frame, text="配置管理")

        # 监控文字配置
        monitor_frame = ttk.LabelFrame(config_frame, text="监控文字配置")
        monitor_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 监控文字列表
        list_frame = ttk.Frame(monitor_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("ID", "监控文字", "匹配类型", "状态", "提示音")
        self.monitor_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=8
        )

        for col in columns:
            self.monitor_tree.heading(col, text=col)
            width = 150 if col == "提示音" else 100
            self.monitor_tree.column(col, width=width)

        monitor_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.monitor_tree.yview
        )
        self.monitor_tree.configure(yscrollcommand=monitor_scrollbar.set)

        self.monitor_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        monitor_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 添加监控文字
        add_frame = ttk.Frame(monitor_frame)
        add_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(add_frame, text="监控文字:").pack(side=tk.LEFT)
        self.monitor_text_entry = ttk.Entry(add_frame, width=30)
        self.monitor_text_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(add_frame, text="匹配类型:").pack(side=tk.LEFT, padx=(10, 0))
        self.match_type_var = tk.StringVar(value="contains")
        match_type_combo = ttk.Combobox(
            add_frame,
            textvariable=self.match_type_var,
            values=["contains", "exact", "regex"],
            width=10,
        )
        match_type_combo.pack(side=tk.LEFT, padx=5)

        ttk.Label(add_frame, text="提示音:").pack(side=tk.LEFT, padx=(10, 0))
        self.alert_sound_var = tk.StringVar()
        self.alert_sound_entry = ttk.Entry(add_frame, textvariable=self.alert_sound_var, width=20)
        self.alert_sound_entry.pack(side=tk.LEFT, padx=5)
        ttk.Button(add_frame, text="选择", command=self.select_alert_sound).pack(side=tk.LEFT, padx=2)

        ttk.Button(add_frame, text="添加", command=self.add_monitor_text).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Button(add_frame, text="删除", command=self.remove_monitor_text).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(add_frame, text="刷新", command=self.refresh_monitor_config).pack(
            side=tk.LEFT, padx=2
        )

    def create_logs_tab(self):
        """创建日志查看选项卡"""
        logs_frame = ttk.Frame(self.notebook)
        self.notebook.add(logs_frame, text="日志查看")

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

    def create_screenshot_tab(self):
        """创建截图查看选项卡"""
        screenshot_frame = ttk.Frame(self.notebook)
        self.notebook.add(screenshot_frame, text="截图查看")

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

    def create_history_tab(self):
        """创建历史记录选项卡"""
        history_frame = ttk.Frame(self.notebook)
        self.notebook.add(history_frame, text="历史记录")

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

        ttk.Button(
            history_btn_frame, text="查看详情", command=self.show_history_detail
        ).pack(side=tk.LEFT, padx=2)
        ttk.Button(
            history_btn_frame, text="导出记录", command=self.export_history
        ).pack(side=tk.LEFT, padx=2)
        ttk.Button(history_btn_frame, text="刷新", command=self.refresh_history).pack(
            side=tk.LEFT, padx=2
        )

    def create_users_tab(self):
        """创建用户管理选项卡"""
        users_frame = ttk.Frame(self.notebook)
        self.notebook.add(users_frame, text="用户管理")

        # 用户列表
        list_frame = ttk.LabelFrame(users_frame, text="系统用户")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("ID", "用户名", "角色", "显示名称", "状态", "创建时间")
        self.users_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=12
        )

        for col in columns:
            self.users_tree.heading(col, text=col)
            self.users_tree.column(col, width=120)

        users_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.users_tree.yview
        )
        self.users_tree.configure(yscrollcommand=users_scrollbar.set)

        self.users_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        users_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 用户操作按钮
        btn_frame = ttk.Frame(users_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(btn_frame, text="刷新用户", command=self.refresh_users).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="添加用户", command=self.show_add_user_dialog).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="删除用户", command=self.delete_selected_users).pack(side=tk.LEFT, padx=2)

    def start_event_loop(self):
        """启动异步事件循环"""

        def run_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        self.loop_thread = threading.Thread(target=run_loop, daemon=True)
        self.loop_thread.start()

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
                self.client_count_label.config(text=f"连接客户端: {client_count}")

                # 更新客户端列表
                self.refresh_clients()

        except Exception as e:
            self.logger.error(f"更新GUI失败: {e}")

    def on_match_event(
        self, event_type: str, user_name: str, matched_text: str, screenshot_data: bytes
    ):
        """处理匹配事件回调"""
        if event_type == "match_event":
            # 在主线程中更新GUI
            self.root.after(
                0,
                self.show_match_notification,
                user_name,
                matched_text,
                screenshot_data,
            )

    def start_server(self):
        """启动服务器"""
        if self.server_running:
            return

        def start_async():
            try:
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
        if running:
            self.status_label.config(text="服务器运行中", foreground="green")
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
        else:
            self.status_label.config(text="服务器未启动", foreground="red")
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.client_count_label.config(text="连接客户端: 0")

    def refresh_clients(self):
        """刷新客户端列表"""
        try:
            # 清空现有项目
            for item in self.clients_tree.get_children():
                self.clients_tree.delete(item)

            if not self.server_running:
                return

            # 获取客户端状态
            status = self.app.get_server_status()
            clients = status.get("connected_clients", [])

            for client in clients:
                # 格式化显示信息
                user_name = client.get("user_name", "未知用户")
                ip_address = client.get("ip_address", "未知")
                connection_time = client.get("connection_time", "")
                if connection_time:
                    try:
                        dt = datetime.fromisoformat(
                            connection_time.replace("Z", "+00:00")
                        )
                        connection_time = dt.strftime("%H:%M:%S")
                    except:
                        pass

                status_text = client.get("status", "connected")

                # 插入到树形控件
                self.clients_tree.insert(
                    "",
                    tk.END,
                    values=(
                        client.get("client_id", ""),
                        user_name,
                        ip_address,
                        status_text,
                        connection_time,
                        "正在连接",
                    ),
                )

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

    def refresh_users(self):
        """刷新用户列表"""
        try:
            for item in self.users_tree.get_children():
                self.users_tree.delete(item)

            users = self.app.get_users()
            for user in users:
                self.users_tree.insert("", tk.END, values=(
                    user["user_id"],
                    user["user_name"],
                    user["role"],
                    user["display_name"] or "",
                    "活跃" if user["is_active"] else "停用",
                    user["created_at"].strftime("%Y-%m-%d %H:%M") if user["created_at"] else ""
                ))
        except Exception as e:
            self.logger.error(f"刷新用户列表失败: {e}")

    def show_add_user_dialog(self):
        """显示添加用户对话框"""
        # 简单实现，实际可创建专用 Dialog 类
        from tkinter import simpledialog
        user_name = simpledialog.askstring("添加用户", "输入用户名:")
        if not user_name: return
        password = simpledialog.askstring("添加用户", "输入密码:", show="*")
        if not password: return

        if self.app.add_user(user_name, password):
            messagebox.showinfo("成功", "用户添加成功")
            self.refresh_users()
        else:
            messagebox.showerror("错误", "添加用户失败")

    def delete_selected_users(self):
        """删除选中的用户"""
        selection = self.users_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请选择要删除的用户")
            return

        if not messagebox.askyesno("确认", "确定要删除选中的用户吗？"):
            return

        user_ids = [self.users_tree.item(item)["values"][0] for item in selection]
        count = self.app.delete_users(user_ids)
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

    def add_monitor_text(self):
        """添加监控文字"""
        text = self.monitor_text_entry.get().strip()
        match_type = self.match_type_var.get()

        if not text:
            messagebox.showwarning("警告", "请输入监控文字")
            return

        try:
            alert_sound = self.alert_sound_var.get().strip() or None
            success = self.app.add_monitor_text(text, match_type, alert_sound=alert_sound)
            if success:
                self.monitor_text_entry.delete(0, tk.END)
                self.alert_sound_var.set("")
                self.refresh_monitor_config()
                messagebox.showinfo("成功", "监控文字添加成功")
            else:
                messagebox.showerror("错误", "添加监控文字失败")
        except Exception as e:
            messagebox.showerror("错误", f"添加监控文字失败: {e}")

    def remove_monitor_text(self):
        """删除监控文字"""
        selection = self.monitor_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要删除的监控文字")
            return

        item = self.monitor_tree.item(selection[0])
        text_id = item["values"][0]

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
            # 清空现有项目
            for item in self.monitor_tree.get_children():
                self.monitor_tree.delete(item)

            # 获取配置
            config = self.app.config
            monitor_texts = config.get("monitor", {}).get("texts", [])

            for text_config in monitor_texts:
                text_id = text_config.get("id", "")
                text = text_config.get("text", "")
                match_type = text_config.get("match_type", "contains")
                status = "启用" if enabled else "禁用"
                alert_sound = text_config.get("alert_sound", "默认") or "默认"

                self.monitor_tree.insert(
                    "", tk.END, values=(text_id, text, match_type, status, alert_sound)
                )

        except Exception as e:
            self.logger.error(f"刷新监控配置失败: {e}")

    def refresh_logs(self):
        """刷新日志显示"""
        try:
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
        self.create_gui()

        # 隐藏主窗口，先显示登录框
        self.root.withdraw()
        if self.show_login():
            self.root.deiconify()
            self.root.mainloop()
        else:
            self._force_quit()

    def show_login(self) -> bool:
        """显示登录对话框"""
        dialog = LoginDialog(self.root, self.app)
        self.root.wait_window(dialog.dialog)
        return dialog.success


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

    def __init__(self, parent, app: ServerApplication):
        self.app = app
        self.success = False
        self.user_info = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("管理员登录")
        self.dialog.geometry("350x250")
        self.dialog.resizable(False, False)

        # 居中显示
        parent.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() // 2) - 175
        y = parent.winfo_y() + (parent.winfo_height() // 2) - 125
        self.dialog.geometry(f"+{x}+{y}")

        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.create_widgets()

    def create_widgets(self):
        """创建登录控件"""
        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="后台管理系统", font=("Arial", 16, "bold")).pack(pady=(0, 20))

        # 用户名
        user_frame = ttk.Frame(main_frame)
        user_frame.pack(fill=tk.X, pady=5)
        ttk.Label(user_frame, text="账号:", width=6).pack(side=tk.LEFT)
        self.user_entry = ttk.Entry(user_frame)
        self.user_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.user_entry.insert(0, "admin")

        # 密码
        pwd_frame = ttk.Frame(main_frame)
        pwd_frame.pack(fill=tk.X, pady=5)
        ttk.Label(pwd_frame, text="密码:", width=6).pack(side=tk.LEFT)
        self.pwd_entry = ttk.Entry(pwd_frame, show="*")
        self.pwd_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.pwd_entry.bind("<Return>", lambda e: self.on_login())

        # 按钮
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=15)
        ttk.Button(btn_frame, text="登录", command=self.on_login).pack(fill=tk.X)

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
                self.dialog.destroy()
            else:
                messagebox.showerror("错误", "权限不足：只有管理员可以登录后台", parent=self.dialog)
        else:
            messagebox.showerror("错误", "账号或密码错误", parent=self.dialog)


def main():
    """主函数"""
    try:
        gui = ServerGUI()
        gui.run()
    except Exception as e:
        # 最后的兜底：如果报错，尝试显示弹窗
        import traceback
        error_msg = f"程序启动发生严重错误:\n\n{e}\n\n{traceback.format_exc()}"
        print(error_msg)
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("严重错误", error_msg)
            root.destroy()
        except:
            pass


if __name__ == "__main__":
    main()
