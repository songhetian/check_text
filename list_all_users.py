import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def list_all_users():
    """列出所有用户"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("列出所有用户")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_id, user_name, role, is_active, display_name FROM users")
            users = cursor.fetchall()
            
            print(f"\n共有 {len(users)} 个用户:")
            print("-" * 60)
            
            for user_id, user_name, role, is_active, display_name in users:
                status = "[启用]" if is_active else "[禁用]"
                print(f"  user_id: {user_id}")
                print(f"  user_name: {user_name}")
                print(f"  display_name: {display_name}")
                print(f"  role: {role}")
                print(f"  is_active: {status}")
                print("-" * 60)
        
        print("\n" + "=" * 60)
        print("可以使用以下账号登录客户端:")
        print("=" * 60)
        
        # 列出所有普通用户
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_name, role FROM users WHERE role = 'user' AND is_active = 1")
            users = cursor.fetchall()
            
            if users:
                print("\n普通用户（可以登录客户端）:")
                for user_name, role in users:
                    print(f"  - {user_name} (密码: 需要询问管理员)")
            else:
                print("\n[警告] 没有可用的普通用户！")
                print("请先在服务端创建普通用户账号。")
        
        print("\n" + "=" * 60)
        print("说明:")
        print("1. 只有普通用户（role = 'user'）才能登录客户端")
        print("2. 管理员账号（role = 'admin'）只能登录服务端管理后台")
        print("3. 如果没有普通用户，请在服务端创建一个")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 列出用户失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    list_all_users()