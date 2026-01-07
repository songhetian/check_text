import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def debug_monitoring():
    """调试监控功能"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print(f"数据库配置: {db_config}")
        print()
        
        db_manager = DatabaseManager(db_config)
        
        # 1. 检查监控关键词
        monitor_texts = db_manager.get_monitor_texts(enabled_only=False)
        
        print("=" * 60)
        print("1. 检查监控关键词:")
        print("=" * 60)
        
        if not monitor_texts:
            print("[错误] 数据库中没有监控关键词！")
            return
        else:
            for text in monitor_texts:
                status = "[启用]" if text['is_enabled'] else "[禁用]"
                print(f"关键词: {text['text_content']}")
                print(f"匹配类型: {text['match_type']}")
                print(f"状态: {status}")
                print(f"ID: {text['text_id']}")
                print("-" * 60)
        
        # 2. 检查用户表
        print("\n" + "=" * 60)
        print("2. 检查用户表:")
        print("=" * 60)
        
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_id, user_name, role, is_active FROM users")
            users = cursor.fetchall()
            
            if not users:
                print("[错误] 数据库中没有用户！")
            else:
                for user in users:
                    user_id, user_name, role, is_active = user
                    status = "[启用]" if is_active else "[禁用]"
                    print(f"用户名: {user_name}")
                    print(f"角色: {role}")
                    print(f"状态: {status}")
                    print(f"用户ID: {user_id}")
                    print("-" * 60)
        
        # 3. 检查配置表
        print("\n" + "=" * 60)
        print("3. 检查系统配置:")
        print("=" * 60)
        
        config = db_manager.load_config("main_config")
        if config:
            print(f"配置已加载")
            print(f"监控关键词数量: {len(config.get('monitor', {}).get('texts', []))}")
            print(f"扫描间隔: {config.get('client', {}).get('scan_interval', 3)}秒")
        else:
            print("[警告] 未找到系统配置")
        
        # 4. 测试密码验证
        print("\n" + "=" * 60)
        print("4. 测试密码验证:")
        print("=" * 60)
        
        test_users = [
            ("admin", "123456"),
            ("test", "123456"),
            ("随便写", "123456")
        ]
        
        for user_name, password in test_users:
            user_info = db_manager.verify_user(user_name, password)
            if user_info:
                print(f"[成功] 用户 '{user_name}' 验证通过")
                print(f"  角色: {user_info.get('role')}")
                print(f"  用户ID: {user_info.get('user_id')}")
            else:
                print(f"[失败] 用户 '{user_name}' 验证失败")
        
        print("\n" + "=" * 60)
        print("调试完成")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 调试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_monitoring()