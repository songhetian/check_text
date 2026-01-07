"""
现代化服务器启动器
用于启动使用CustomTkinter构建的现代化服务器界面
"""

import sys
import os
import subprocess


def main():
    """主函数"""
    print("屏幕监控服务器 - 现代化版本")
    print("=" * 40)

    print("\n启动现代化服务器...")

    try:
        # 尝试导入并运行现代化服务器
        from server.custom_ui.modern_server import main as run_modern_server

        print("成功加载现代化服务器，正在启动...")
        run_modern_server()
    except ImportError as e:
        print(f"导入现代化服务器失败: {e}")
        print("请确保已安装所有依赖项。")
    except Exception as e:
        print(f"启动服务器时发生错误: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
