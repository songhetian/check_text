import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def check_monitor_texts():
    """检查数据库中的监控关键词"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print(f"数据库配置: {db_config}")
        print()
        
        db_manager = DatabaseManager(db_config)
        
        # 获取所有监控关键词
        monitor_texts = db_manager.get_monitor_texts(enabled_only=False)
        
        print(f"数据库中共有 {len(monitor_texts)} 个监控关键词:")
        print("=" * 60)
        
        if not monitor_texts:
            print("[警告] 数据库中没有监控关键词！")
            print("请先在服务器端添加监控关键词。")
        else:
            for text in monitor_texts:
                status = "[启用]" if text['is_enabled'] else "[禁用]"
                print(f"ID: {text['text_id']}")
                print(f"关键词: {text['text_content']}")
                print(f"匹配类型: {text['match_type']}")
                print(f"状态: {status}")
                print(f"优先级: {text['priority']}")
                print(f"描述: {text.get('description', '无')}")
                print("-" * 60)
        
        # 检查是否有"你好"这个关键词
        has_hello = any(text['text_content'] == '你好' for text in monitor_texts)
        if not has_hello:
            print("\n[警告] 数据库中没有'你好'这个关键词！")
            print("如果想要监控'你好'，请在服务器端添加这个关键词。")
        
    except Exception as e:
        print(f"[错误] 检查失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    check_monitor_texts()