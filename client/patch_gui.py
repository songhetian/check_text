import os

file_path = r"d:\code\python\tools\jiankong01\client\client_gui.py"

new_method = """    def toggle_monitoring(self):
        \"\"\"切换监控状态\"\"\"
        # 检查是否初始化
        if not self.client:
            self.log_message("客户端未初始化")
            return

        self.log_message(f"点击开始监控: 连接状态={self.client.connected_to_server}, 监控状态={self.client.is_monitoring}")

        # 强制检查连接状态
        if not self.client.connected_to_server:
             # 有时候 connected_to_server 状态更新可能有延迟，尝试检查 websocket
             if self.client and hasattr(self.client, 'websocket_client') and self.client.websocket_client and self.client.websocket_client.is_connected():
                 self.client.connected_to_server = True
                 self.log_message("修正连接状态为: 已连接")
             else:
                 self.log_message("无法启动: 未连接服务器")
                 import tkinter.messagebox as messagebox
                 messagebox.showwarning("无法启动", "请先连接到服务器后再开始监控。")
                 return

        try:
            if self.client.is_monitoring:
                # 停止监控
                self.client.stop_monitoring()
                self._update_button_text(self.monitoring_button, "开始监控")
                if hasattr(self, 'root'):
                    self.root.after(0, lambda: self._update_button_bg(self.monitoring_button, self.colors["success"]))
                self._update_status_label(self.monitoring_status_label, "未启动", "#ef4444")
                self.log_message("监控已停止")
            else:
                # 开始监控
                if self.client.start_monitoring():
                     self.log_message("监控已启动")
                     self._update_button_text(self.monitoring_button, "停止监控")
                     if hasattr(self, 'root'):
                         self.root.after(0, lambda: self._update_button_bg(self.monitoring_button, self.colors["danger"]))
                     self._update_status_label(self.monitoring_status_label, "运行中", "#22c55e")
                else:
                     self.log_message("启动监控失败，请检查配置")
                     import tkinter.messagebox as messagebox
                     messagebox.showerror("启动失败", "启动监控失败，请确保已正确加载配置。\\n(尝试重新点击'保存配置')")

        except Exception as e:
            self.log_message(f"监控操作失败: {e}")
            import traceback
            traceback.print_exc()
"""

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_index = -1
end_index = -1

# Find method start
for i, line in enumerate(lines):
    if "def toggle_monitoring(self):" in line:
        start_index = i
        break

if start_index != -1:
    # Find method end (start of next method)
    for i in range(start_index + 1, len(lines)):
        if "def " in line: # Naive check for next method
             # It assumes methods are indented. but "def " at start of line (or with 4 spaces)
             pass
        if lines[i].strip().startswith("def ") and lines[i].startswith("    def "):
            end_index = i
            break

    if end_index == -1: # End of file or nested
         # If no next method, maybe look for reset_match_count which we saw earlier
         pass

    # Let's fallback to replacing until we see "def reset_match_count"
    if end_index == -1:
        for i in range(start_index + 1, len(lines)):
            if "def reset_match_count(self):" in lines[i]:
                end_index = i
                break

    if start_index != -1 and end_index != -1:
        print(f"Replacing lines {start_index} to {end_index}")
        new_lines = lines[:start_index] + [new_method + "\n"] + lines[end_index:]

        with open(file_path, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        print("Success")
    else:
        print("Could not find start or end index")
else:
    print("Method not found")
