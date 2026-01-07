"""
服务器主程序入口
"""

import sys
import os
import logging
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from server.custom_ui.modern_server import ModernServerApp


def setup_logging():
    """设置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("logs/server.log", encoding="utf-8"),
        ],
    )


def main():
    """主函数"""
    try:
        # 确保日志目录存在
        os.makedirs("logs", exist_ok=True)
        os.makedirs("data", exist_ok=True)

        # 设置日志
        setup_logging()

        # 启动现代化GUI
        gui = ModernServerApp()
        gui.run()

    except Exception as e:
        print(f"启动服务器失败: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
