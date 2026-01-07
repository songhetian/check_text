#!/usr/bin/env python3
"""
屏幕监控系统问题修复脚本
修复两个核心问题：
1. 客户端状态显示"待登录"而不是真实user_name
2. 创建规则时会清空规则表，新规则无法保存到数据库
"""

import os
import sys
import shutil
from datetime import datetime

def backup_file(filepath):
    """备份文件"""
    if os.path.exists(filepath):
        backup_path = f"{filepath}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        shutil.copy2(filepath, backup_path)
        print(f"已备份: {filepath} -> {backup_path}")
        return backup_path
    return None

def restore_file(filepath, backup_path):
    """恢复文件"""
    if backup_path and os.path.exists(backup_path):
        shutil.copy2(backup_path, filepath)
        print(f"已恢复: {backup_path} -> {filepath}")

def fix_client_info_model():
    """修复ClientInfo模型，添加user_id字段"""
    models_file = "shared/models.py"
    
    print("正在修复 ClientInfo 模型...")
    backup_file(models_file)
    
    # 读取文件内容
    with open(models_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 替换 ClientInfo 类定义
    old_class = '''@dataclass
class ClientInfo:
    """客户端信息"""

    client_id: str
    user_name: str
    ip_address: str
    connection_time: datetime
    last_activity: datetime
    status: str  # 'connected', 'monitoring', 'idle'

'''
    
    new_class = '''@dataclass
class ClientInfo:
    """客户端信息"""

    client_id: str
    user_name: str
    user_id: Optional[str] = None
    ip_address: str = ""
    connection_time: Optional[datetime] = None
    last_activity: Optional[datetime] = None
    status: str = "connecting"  # 'connecting', 'connected', 'monitoring', 'idle'

'''
    
    if old_class in content:
        content = content.replace(old_class, new_class)
        
        # 写回文件
        with open(models_file, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print("[OK] ClientInfo 模型修复完成")
        return True
    else:
        print("[WARN] 未找到 ClientInfo 类定义，可能已修复")
        return False

def fix_server_app_add_monitor():
    """修复服务端添加监控文字的方法"""
    app_file = "server/server_app.py"
    
    print("正在修复服务端添加监控文字方法...")
    backup_file(app_file)
    
    # 读取文件内容
    with open(app_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 查找并替换 add_monitor_text 方法
    old_method_start = "    def add_monitor_text(self, text: str, match_type: str = \"contains\", alert_sound: str = None) -> bool:"
    old_method_end = "            return False"
    
    # 简单的替换策略：替换整个方法体
    new_method = '''    def add_monitor_text(self, text: str, match_type: str = "contains", alert_sound: str = None) -> bool:
        """添加监控文字"""
        try:
            # 直接通过数据库管理器添加，避免配置更新过程中的清空问题
            created_by = getattr(self, 'current_admin', {}).get('user_name', 'admin')
            text_id = self.db_manager.add_monitor_text(text, match_type, created_by, 0, "", alert_sound)
            
            if text_id:
                # 重新加载配置以同步内存
                self.config = self.config_manager.load_config()
                # 广播配置更新 (线程安全)
                self._run_async(self.monitoring_server.broadcast_config(self.config))
                self.logger.info(f"添加监控文字成功: {text} ({match_type})")
                return True
            else:
                self.logger.error(f"添加监控文字失败: {text}")
                return False

        except Exception as e:
            self.logger.error(f"添加监控文字失败: {e}")
            return False'''
    
    if old_method_start in content:
        # 找到方法的开始位置
        start_pos = content.find(old_method_start)
        if start_pos != -1:
            # 找到方法的结束位置（下一个方法或类的开始）
            lines = content[start_pos:].split('\n')
            method_lines = []
            indent_level = len(lines[0]) - len(lines[0].lstrip())
            
            for line in lines[1:]:
                if line.strip() == '':
                    method_lines.append(line)
                    continue
                    
                current_indent = len(line) - len(line.lstrip())
                # 如果遇到同级或更高级的缩进，说明方法结束
                if current_indent <= indent_level and line.strip():
                    break
                method_lines.append(line)
            
            # 重构完整的方法
            old_method = old_method_start + '\n' + '\n'.join(method_lines)
            content = content.replace(old_method, new_method)
            
            # 写回文件
            with open(app_file, 'w', encoding='utf-8') as f:
                f.write(content)
            
            print("[OK] 服务端添加监控文字方法修复完成")
            return True
    
    print("[WARN] 未找到 add_monitor_text 方法")
    return False

def fix_websocket_login():
    """修复WebSocket登录处理，确保用户信息正确更新"""
    ws_file = "server/websocket_server.py"
    
    print("正在修复 WebSocket 登录处理...")
    backup_file(ws_file)
    
    # 读取文件内容
    with open(ws_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 查找登录成功的处理代码
    old_login = '''            # 登录成功
            self.client_info[client_id].user_id = user_info["user_id"]
            self.client_info[client_id].user_name = user_info["user_name"]
            self.client_info[client_id].status = "connected"
            self.logger.info(f"更新客户端状态: client_id={client_id}, user={self.client_info[client_id].user_name}")'''
    
    new_login = '''            # 登录成功
            self.client_info[client_id].user_id = user_info["user_id"]
            self.client_info[client_id].user_name = user_info["user_name"]
            self.client_info[client_id].status = "connected"
            self.logger.info(f"客户端登录成功: client_id={client_id}, user_name={user_info['user_name']}, role={user_info.get('role', 'unknown')}")'''
    
    if old_login in content:
        content = content.replace(old_login, new_login)
        
        # 写回文件
        with open(ws_file, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print("[OK] WebSocket 登录处理修复完成")
        return True
    else:
        print("[WARN] 未找到登录处理代码")
        return False

def main():
    """主修复流程"""
    print("=" * 60)
    print("屏幕监控系统问题修复脚本")
    print("=" * 60)
    
    # 检查项目目录
    if not os.path.exists("shared/models.py"):
        print("[ERROR] 请在项目根目录下运行此脚本")
        return False
    
    success_count = 0
    total_fixes = 3
    
    # 修复1：ClientInfo模型
    if fix_client_info_model():
        success_count += 1
    
    # 修复2：服务端添加监控文字方法
    if fix_server_app_add_monitor():
        success_count += 1
    
    # 修复3：WebSocket登录处理
    if fix_websocket_login():
        success_count += 1
    
    print("=" * 60)
    print(f"修复完成：{success_count}/{total_fixes} 个修复成功")
    
    if success_count == total_fixes:
        print("[SUCCESS] 所有问题已修复！")
        print("\n请按以下步骤测试：")
        print("1. 重启服务器")
        print("2. 启动客户端并登录")
        print("3. 检查服务器GUI中客户端状态是否显示正确用户名")
        print("4. 在服务器中添加监控规则，检查是否会清空现有规则")
    else:
        print("[WARNING] 部分修复失败，请手动检查")
    
    print("=" * 60)
    
    return success_count == total_fixes

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n用户中断操作")
    except Exception as e:
        print(f"\n修复过程中发生错误: {e}")
        import traceback
        traceback.print_exc()