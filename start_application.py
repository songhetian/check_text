#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
屏幕监控系统启动器
用于启动现代化的客户端和服务端
"""

import sys
import os
import argparse
import subprocess
import threading
from pathlib import Path


def start_server():
    """启动服务器"""
    print("正在启动服务器...")
    try:
        subprocess.run([sys.executable, "-m", "server.main"], cwd=os.getcwd())
    except KeyboardInterrupt:
        print("服务器已被停止")


def start_client():
    """启动客户端"""
    print("正在启动客户端...")
    try:
        subprocess.run([sys.executable, "-m", "client.main"], cwd=os.getcwd())
    except KeyboardInterrupt:
        print("客户端已被停止")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="屏幕监控系统启动器")
    parser.add_argument(
        "--mode",
        choices=["server", "client", "both"],
        default="both",
        help="启动模式: server(仅服务端), client(仅客户端), both(两者)",
    )

    args = parser.parse_args()

    print("屏幕监控系统 - 现代化版本")
    print("=" * 40)

    if args.mode == "server":
        print("启动服务器模式")
        start_server()
    elif args.mode == "client":
        print("启动客户端模式")
        start_client()
    else:  # both
        print("启动客户端和服务端")
        # 启动服务器线程
        server_thread = threading.Thread(target=start_server, daemon=True)
        server_thread.start()

        # 启动客户端
        start_client()


if __name__ == "__main__":
    main()
