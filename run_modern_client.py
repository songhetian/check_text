"""
现代化客户端启动器
用于启动使用CustomTkinter构建的现代化客户端界面
"""

import sys
import os
import subprocess

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


def check_dependencies():
    """检查必要的依赖"""
    missing_deps = []

    try:
        import customtkinter
    except ImportError:
        missing_deps.append("customtkinter")

    try:
        import tkinter
    except ImportError:
        missing_deps.append("tkinter")

    try:
        import PIL
    except ImportError:
        missing_deps.append("Pillow")

    try:
        import websockets
    except ImportError:
        missing_deps.append("websockets")

    try:
        import easyocr
    except ImportError:
        missing_deps.append("easyocr")

    try:
        import cv2
    except ImportError:
        missing_deps.append("opencv-python")

    return missing_deps


def install_dependencies():
    """安装缺失的依赖"""
    deps_to_install = [
        "customtkinter",
        "Pillow",
        "websockets",
        "easyocr",
        "opencv-python",
        "numpy",
        "scipy",
        "PyMuPDF",
        "torch",
        "psutil",
    ]

    print("正在安装必要的依赖...")
    for dep in deps_to_install:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", dep])
            print(f"✓ {dep} 安装成功")
        except subprocess.CalledProcessError:
            print(f"✗ {dep} 安装失败")


def main():
    """主函数"""
    print("屏幕监控客户端 - 现代化版本")
    print("=" * 40)

    print("\n启动现代化客户端...")

    try:
        # 尝试导入并运行现代化客户端
        from client.custom_ui.modern_client import main as run_modern_client

        print("成功加载现代化客户端，正在启动...")
        run_modern_client()
    except ImportError as e:
        print(f"导入现代化客户端失败: {e}")
        print("尝试使用备用启动方式...")

        # 尝试使用原来的客户端
        try:
            from client.client_gui import main as run_original_client

            print("回退到原始客户端...")
            run_original_client()
        except ImportError:
            print("无法启动任何客户端，请检查安装。")
    except Exception as e:
        print(f"启动客户端时发生错误: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
