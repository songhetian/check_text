import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager
from shared.auth_utils import hash_password

def create_test_user():
    """创建测试用户"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("创建测试用户")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        # 创建测试用户
        user_name = "testuser"
        password = "123456"
        password_hash = hash_password(password)
        
        # 获取部门ID
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT dept_id FROM departments LIMIT 1")
            result = cursor.fetchone()
            dept_id = result[0] if result else None
        
        success = db_manager.add_user(
            user_name=user_name,
            password_hash=password_hash,
            role='user',
            display_name='测试用户',
            dept_id=dept_id
        )
        
        if success:
            print(f"[成功] 已创建测试用户: {user_name}")
            print(f"  密码: {password}")
            print(f"  角色: user")
        else:
            print(f"[失败] 创建用户失败")
        
        # 验证用户
        print("\n验证用户:")
        user_info = db_manager.verify_user(user_name, password)
        if user_info:
            print(f"[成功] 验证通过")
            print(f"  user_id: {user_info.get('user_id')}")
            print(f"  user_name: {user_info.get('user_name')}")
            print(f"  role: {user_info.get('role')}")
        else:
            print(f"[失败] 验证失败")
        
        print("\n" + "=" * 60)
        print("可以使用以下账号登录客户端:")
        print("  - testuser / 123456")
        print("  - tian / 123456 (需要确认密码)")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 创建用户失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    create_test_user()