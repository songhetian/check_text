"""
客户端主程序入口
"""

import sys
import os
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from shared.logging_config import setup_basic_logging
from client.custom_ui.modern_client import ModernClientApp


def main():
    """主函数"""
    try:
        # 设置日志
        setup_basic_logging()

        # 启动现代化客户端GUI
        gui = ModernClientApp()
        gui.run()

    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序运行失败: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
