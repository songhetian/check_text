import sys
import os
import json
import hashlib

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def reset_test_user_password():
    """重置测试用户密码"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("重置测试用户密码")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        # 重置 "测试-用户" 的密码为 123456
        from shared.auth_utils import hash_password
        
        password_hash = hash_password("123456")
        
        success = db_manager.update_user(
            "4077c23b-3c30-4e95-b743-f2d4f2d572f1",  # 测试-用户的 user_id
            password_hash=password_hash
        )
        
        if success:
            print("[成功] 已重置 '测试-用户' 的密码为: 123456")
        else:
            print("[失败] 重置密码失败")
        
        # 验证密码
        print("\n验证密码:")
        user_info = db_manager.verify_user("测试-用户", "123456")
        if user_info:
            print(f"[成功] '测试-用户' 验证通过")
            print(f"  user_id: {user_info.get('user_id')}")
            print(f"  user_name: {user_info.get('user_name')}")
            print(f"  role: {user_info.get('role')}")
        else:
            print("[失败] 验证失败")
        
        print("\n" + "=" * 60)
        print("现在可以使用以下账号登录客户端:")
        print("  1. tian / 123456")
        print("  2. 测试-用户 / 123456")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 重置失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    reset_test_user_password()