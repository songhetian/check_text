import sys
import os
import json

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.database_manager import DatabaseManager
from shared.database_config_manager import DatabaseConfigManager

def fix_config():
    """修复配置问题"""
    try:
        # 从配置文件读取数据库配置
        config_path = os.path.join(os.path.dirname(__file__), 'config', 'database.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)
        
        print(f"数据库配置: {db_config}")
        print()
        
        db_manager = DatabaseManager(db_config)
        config_manager = DatabaseConfigManager(db_manager)
        
        # 1. 重新加载配置
        print("=" * 60)
        print("重新加载配置:")
        print("=" * 60)
        
        config = config_manager.load_config()
        print(f"配置加载成功")
        print(f"监控关键词数量: {len(config.get('monitor', {}).get('texts', []))}")
        
        # 2. 检查监控关键词
        monitor_texts = db_manager.get_monitor_texts(enabled_only=False)
        print(f"\n数据库中的关键词数量: {len(monitor_texts)}")
        
        # 3. 手动保存配置
        print("\n" + "=" * 60)
        print("手动保存配置:")
        print("=" * 60)
        
        # 构建配置
        config_to_save = {
            "server": {
                "host": "0.0.0.0",
                "port": 8765,
                "max_clients": 50
            },
            "client": {
                "scan_interval": 3,
                "auto_discover": True,
                "port_range": [8000, 9000]
            },
            "monitor": {
                "texts": [
                    {
                        "id": text["text_id"],
                        "text": text["text_content"],
                        "match_type": text["match_type"],
                        "enabled": text["is_enabled"],
                        "alert_sound": text.get("alert_sound"),
                        "priority": text.get("priority", 0),
                        "description": text.get("description", "")
                    }
                    for text in monitor_texts
                ],
                "match_modes": ["contains", "exact", "regex"]
            },
            "audio": {
                "enabled": True,
                "volume": 50,
                "notification_interval": 5
            },
            "logging": {
                "level": "INFO",
                "max_file_size": 52428800,
                "max_backup_count": 5
            }
        }
        
        success = config_manager.save_config(config_to_save)
        if success:
            print("配置保存成功")
        else:
            print("配置保存失败")
        
        # 4. 再次验证
        print("\n" + "=" * 60)
        print("验证配置:")
        print("=" * 60)
        
        config_after = config_manager.load_config()
        print(f"配置加载成功")
        print(f"监控关键词数量: {len(config_after.get('monitor', {}).get('texts', []))}")
        
        for text in config_after.get('monitor', {}).get('texts', []):
            print(f"  - {text['text']} (启用: {text['enabled']})")
        
        print("\n" + "=" * 60)
        print("修复完成！请重启服务器。")
        print("=" * 60)
        
    except Exception as e:
        print(f"[错误] 修复失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    fix_config()