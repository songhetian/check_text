import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager
from shared.auth_utils import hash_password, verify_password

def debug_user_password():
    """调试用户密码"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("调试用户密码")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        # 检查数据库中的密码哈希
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_name, password_hash FROM users WHERE user_name IN ('tian', '测试-用户')")
            results = cursor.fetchall()
            
            print("\n数据库中的密码哈希:")
            print("-" * 60)
            for user_name, password_hash in results:
                print(f"用户: {user_name}")
                print(f"密码哈希: {password_hash}")
                
                # 测试验证
                if verify_password("123456", password_hash):
                    print(f"  [成功] 密码 '123456' 验证通过")
                else:
                    print(f"  [失败] 密码 '123456' 验证失败")
                
                # 生成新的哈希
                new_hash = hash_password("123456")
                print(f"  新的哈希: {new_hash}")
                print()
        
        # 更新密码
        print("\n更新密码:")
        print("-" * 60)
        
        # 为 "测试-用户" 生成新的密码哈希
        new_hash = hash_password("123456")
        print(f"为 '测试-用户' 生成新的密码哈希: {new_hash}")
        
        # 更新数据库
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE user_name = %s",
                (new_hash, "测试-用户")
            )
            conn.commit()
            print("已更新数据库")
        
        # 再次验证
        print("\n再次验证:")
        print("-" * 60)
        user_info = db_manager.verify_user("测试-用户", "123456")
        if user_info:
            print(f"[成功] '测试-用户' 验证通过")
            print(f"  user_id: {user_info.get('user_id')}")
            print(f"  user_name: {user_info.get('user_name')}")
            print(f"  role: {user_info.get('role')}")
        else:
            print(f"[失败] 验证失败")
        
        print("\n" + "=" * 60)
        print("调试完成")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 调试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_user_password()