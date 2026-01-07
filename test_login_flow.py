import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def test_login_flow():
    """测试登录流程"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("测试登录流程")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        # 测试用户列表
        test_users = [
            ("tian", "123456"),
            ("测试-用户", "123456"),
            ("随便写", "123456")
        ]
        
        print("\n1. 测试用户验证:")
        print("-" * 60)
        
        for user_name, password in test_users:
            print(f"\n测试用户: {user_name}")
            user_info = db_manager.verify_user(user_name, password)
            
            if user_info:
                print(f"  [成功] 验证通过")
                print(f"  user_id: {user_info.get('user_id')}")
                print(f"  user_name: {user_info.get('user_name')}")
                print(f"  role: {user_info.get('role')}")
                print(f"  dept_id: {user_info.get('dept_id')}")
            else:
                print(f"  [失败] 验证失败")
        
        # 检查用户表
        print("\n\n2. 检查用户表:")
        print("-" * 60)
        
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_id, user_name, role, is_active FROM users WHERE role = 'user'")
            users = cursor.fetchall()
            
            if not users:
                print("[错误] 数据库中没有普通用户！")
            else:
                print(f"共有 {len(users)} 个普通用户:")
                for user in users:
                    user_id, user_name, role, is_active = user
                    status = "[启用]" if is_active else "[禁用]"
                    print(f"  - {user_name} (ID: {user_id}, {status})")
        
        print("\n" + "=" * 60)
        print("测试完成")
        print("=" * 60)
        
        print("\n说明:")
        print("1. 只有数据库中的普通用户（role = 'user'）才能登录客户端")
        print("2. 管理员账号（role = 'admin'）只能登录服务端管理后台")
        print("3. 如果验证失败，请检查用户名和密码是否正确")
        
    except Exception as e:
        print(f"[错误] 测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_login_flow()