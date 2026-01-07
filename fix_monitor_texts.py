import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager

def fix_monitor_texts():
    """修复监控关键词配置"""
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
            print("正在添加默认关键词...")
            
            # 添加默认关键词
            db_manager.add_monitor_text("你好", "contains", None, 10, "测试关键词")
            db_manager.add_monitor_text("错误", "contains", None, 9, "错误监控")
            db_manager.add_monitor_text("警告", "contains", None, 8, "警告监控")
            
            print("已添加默认关键词: 你好, 错误, 警告")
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
                
                # 如果关键词被禁用，启用它
                if not text['is_enabled']:
                    print(f"正在启用关键词: {text['text_content']}")
                    db_manager.update_monitor_text(
                        text['text_id'],
                        is_enabled=True
                    )
                    print(f"已启用关键词: {text['text_content']}")
                
                # 如果匹配类型是 "exact"，改为 "contains"
                if text['match_type'] == 'exact':
                    print(f"正在修改匹配类型: {text['text_content']} (exact -> contains)")
                    db_manager.update_monitor_text(
                        text['text_id'],
                        match_type='contains'
                    )
                    print(f"已修改匹配类型: {text['text_content']}")
        
        print("\n修复完成！")
        print("现在请重启服务器和客户端。")
        
    except Exception as e:
        print(f"[错误] 修复失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    fix_monitor_texts()