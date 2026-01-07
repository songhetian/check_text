#!/usr/bin/env python3
"""
验证修复效果的测试脚本
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_database_operations():
    """测试数据库操作"""
    try:
        from shared.database_manager import DatabaseManager
        
        print("测试数据库连接...")
        # 使用默认配置连接数据库
        db_manager = DatabaseManager()
        
        print("测试添加监控文字...")
        # 添加测试监控文字
        text_id = db_manager.add_monitor_text(
            "测试关键词", 
            "contains", 
            "test_user", 
            1, 
            "测试描述", 
            None
        )
        
        if text_id:
            print(f"  [OK] 成功添加监控文字: {text_id}")
        else:
            print("  [FAIL] 添加监控文字失败")
            return False
        
        print("测试获取监控文字...")
        # 获取监控文字列表
        texts = db_manager.get_monitor_texts(enabled_only=False)
        
        print(f"  [OK] 获取到 {len(texts)} 个监控文字:")
        for text in texts:
            print(f"    - {text['text_content']} ({text['match_type']})")
        
        print("测试更新监控文字...")
        # 更新监控文字
        success = db_manager.update_monitor_text(
            text_id,
            text_content="更新后的关键词",
            is_enabled=True
        )
        
        if success:
            print(f"  [OK] 成功更新监控文字: {text_id}")
        else:
            print(f"  [FAIL] 更新监控文字失败: {text_id}")
        
        print("测试删除监控文字...")
        # 删除测试监控文字
        success = db_manager.remove_monitor_text(text_id)
        
        if success:
            print(f"  [OK] 成功删除监控文字: {text_id}")
        else:
            print(f"  [FAIL] 删除监控文字失败: {text_id}")
        
        return True
        
    except Exception as e:
        print(f"  [ERROR] 数据库测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_server_app():
    """测试服务端应用"""
    try:
        from server.server_app import ServerApplication
        
        print("测试服务端应用初始化...")
        app = ServerApplication()
        
        print("测试添加监控文字方法...")
        success = app.add_monitor_text("服务端测试关键词", "contains", None)
        
        if success:
            print("  [OK] 服务端添加监控文字成功")
        else:
            print("  [FAIL] 服务端添加监控文字失败")
        
        print("测试获取配置...")
        config = app.config
        monitor_texts = config.get("monitor", {}).get("texts", [])
        print(f"  [OK] 当前配置中有 {len(monitor_texts)} 个监控文字")
        
        return True
        
    except Exception as e:
        print(f"  [ERROR] 服务端应用测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """主测试函数"""
    print("=" * 60)
    print("监控系统修复验证测试")
    print("=" * 60)
    
    success_count = 0
    total_tests = 2
    
    print("1. 测试数据库操作...")
    if test_database_operations():
        success_count += 1
    
    print("\n2. 测试服务端应用...")
    if test_server_app():
        success_count += 1
    
    print("=" * 60)
    print(f"测试结果: {success_count}/{total_tests} 个测试通过")
    
    if success_count == total_tests:
        print("[SUCCESS] 修复验证通过！")
        print("\n建议进行以下完整测试:")
        print("1. 启动服务器应用")
        print("2. 启动客户端应用并登录")
        print("3. 在服务器GUI中检查客户端状态显示")
        print("4. 在服务器中添加多个监控规则")
        print("5. 验证规则是否正确保存，不会清空现有规则")
    else:
        print("[FAIL] 部分测试失败，请检查修复")
    
    print("=" * 60)
    
    return success_count == total_tests

if __name__ == "__main__":
    main()