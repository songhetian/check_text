import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager
from shared.auth_utils import hash_password, verify_password

def test_verify_user():
    """测试 verify_user 方法"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print("=" * 60)
        print("测试 verify_user 方法")
        print("=" * 60)
        
        db_manager = DatabaseManager(db_config)
        
        # 测试用户
        test_cases = [
            ("tian", "123456"),
            ("测试-用户", "123456"),
            ("随便写", "123456")
        ]
        
        for user_name, password in test_cases:
            print(f"\n测试: {user_name} / {password}")
            print("-" * 60)
            
            # 直接调用 verify_user
            result = db_manager.verify_user(user_name, password)
            
            print(f"返回结果: {result}")
            
            if result:
                print(f"[成功] 验证通过")
            else:
                print(f"[失败] 验证失败")
                
            # 手动检查数据库
            with db_manager._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT user_name, password_hash, is_active FROM users WHERE user_name = %s",
                    (user_name,)
                )
                row = cursor.fetchone()
                
                if row:
                    db_user_name, db_password_hash, is_active = row
                    print(f"数据库记录:")
                    print(f"  user_name: {db_user_name}")
                    print(f"  password_hash: {db_password_hash}")
                    print(f"  is_active: {is_active}")
                    
                    # 手动验证密码
                    if verify_password(password, db_password_hash):
                        print(f"  [手动验证] 密码正确")
                    else:
                        print(f"  [手动验证] 密码错误")
                else:
                    print(f"数据库中未找到用户: {user_name}")
        
        print("\n" + "=" * 60)
        print("测试完成")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_verify_user()