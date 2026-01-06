import os

file_path = r"d:\code\python\tools\jiankong01\client\client_gui.py"

new_method = """    def on_connected(self):
        \"\"\"连接成功回调\"\"\"
        if hasattr(self, 'root') and self.root and self.root.winfo_exists():
            self.root.after(0, lambda: self.log_message("已连接到服务器"))

        self._update_connection_ui(True)
        # 重新发送一次身份信息以确保服务端更新
        try:
             if self.client and hasattr(self.client, "websocket_client"):
                 # 确保使用当前 GUI 中的用户名
                 if hasattr(self, 'user_name_label'):
                     user_name = self.user_name_label.cget("text")
                     if user_name and user_name != "加载中...":
                          # 异步发送登录/身份更新
                          import asyncio
                          if self.client.websocket_client.loop:
                              asyncio.run_coroutine_threadsafe(
                                  self.client.websocket_client.login(user_name, "123456"),
                                  self.client.websocket_client.loop
                              )
                          self.log_message(f"已请求重新登录: {user_name}")
        except Exception as e:
             self.log_message(f"自动重登录失败: {e}")
"""

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_index = -1
end_index = -1

# Find method start
for i, line in enumerate(lines):
    if "def on_connected(self):" in line:
        start_index = i
        break

if start_index != -1:
    # Find method end (start of next method)
    for i in range(start_index + 1, len(lines)):
        if "def " in line:
             pass
        if lines[i].strip().startswith("def ") and lines[i].startswith("    def "):
            end_index = i
            break

    if end_index == -1:
         pass

    if start_index != -1 and end_index != -1:
        print(f"Replacing lines {start_index} to {end_index}")
        # Keep indentation correct? new_method has indentation.
        # But we need to be careful with trailing newlines.
        new_lines = lines[:start_index] + [new_method + "\n"] + lines[end_index:]

        with open(file_path, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        print("Success")
    else:
        print("Could not find start or end index")
else:
    print("Method not found")
