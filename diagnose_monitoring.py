"""
诊断监控功能问题
"""

import logging
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from shared.database_manager import DatabaseManager
from shared.database_config_manager import DatabaseConfigManager
from shared.config import ConfigManager

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def diagnose():
    """诊断监控功能问题"""
    logger.info("=" * 60)
    logger.info("开始诊断监控功能")
    logger.info("=" * 60)

    # 1. 检查数据库连接
    logger.info("\n1. 检查数据库连接...")
    try:
        db_manager = DatabaseManager()
        logger.info("✓ 数据库连接成功")
    except Exception as e:
        logger.error(f"✗ 数据库连接失败: {e}")
        return False

    # 2. 检查监控关键词
    logger.info("\n2. 检查监控关键词...")
    try:
        monitor_texts = db_manager.get_monitor_texts(enabled_only=False)
        if monitor_texts:
            logger.info(f"✓ 找到 {len(monitor_texts)} 个监控关键词:")
            for text in monitor_texts:
                logger.info(f"  - ID: {text['text_id']}")
                logger.info(f"    文字: {text['text_content']}")
                logger.info(f"    类型: {text['match_type']}")
                logger.info(f"    状态: {'启用' if text['is_enabled'] else '禁用'}")
        else:
            logger.warning("⚠ 数据库中没有监控关键词！")
            logger.info("  请在服务器端添加监控关键词（例如: '你好'、'错误' 等）")
    except Exception as e:
        logger.error(f"✗ 查询监控关键词失败: {e}")
        return False

    # 3. 检查配置
    logger.info("\n3. 检查服务器配置...")
    try:
        config_manager = ConfigManager()
        config = config_manager.load_config()
        if config:
            logger.info("✓ 配置加载成功")
            monitor_texts = config.get("monitor", {}).get("texts", [])
            logger.info(f"  监控关键词数量: {len(monitor_texts)}")
            for text in monitor_texts:
                logger.info(f"  - {text.get('text', '')} ({text.get('match_type', 'contains')})")
        else:
            logger.warning("⚠ 配置为空")
    except Exception as e:
        logger.error(f"✗ 加载配置失败: {e}")
        return False

    # 4. 检查用户
    logger.info("\n4. 检查用户...")
    try:
        users = db_manager.get_users()
        if users:
            logger.info(f"✓ 找到 {len(users)} 个用户:")
            for user in users:
                logger.info(f"  - {user['user_name']} ({user['role']})")
        else:
            logger.warning("⚠ 数据库中没有用户！")
            logger.info("  默认管理员账号: admin / 123456")
    except Exception as e:
        logger.error(f"✗ 查询用户失败: {e}")
        return False

    logger.info("\n" + "=" * 60)
    logger.info("诊断完成")
    logger.info("=" * 60)

    # 5. 提供解决方案
    logger.info("\n解决方案:")
    if not monitor_texts:
        logger.info("  1. 启动服务器")
        logger.info("  2. 登录服务器（admin / 123456）")
        logger.info("  3. 进入'配置管理'页面")
        logger.info("  4. 添加监控关键词（例如: '你好'、'错误' 等）")
        logger.info("  5. 保存配置")
        logger.info("  6. 重启客户端")

    return True

if __name__ == "__main__":
    try:
        success = diagnose()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"诊断失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)