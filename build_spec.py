# -*- mode: python ; coding: utf-8 -*-
"""
屏幕监控系统打包配置文件
用于PyInstaller打包应用程序
"""

import os
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

# 收集所有需要的模块
hiddenimports = (
    [
        "customtkinter",
        "customtkinter.windows",
        "customtkinter.windows.widgets",
        "customtkinter.windows.widgets.scaling",
        "customtkinter.windows.widgets.theme",
        "customtkinter.windows.widgets.core_rendering",
        "customtkinter.windows.widgets.core_widget_classes",
        "websockets",
        "PIL",
        "easyocr",
        "cv2",
        "numpy",
        "scipy",
        "sqlalchemy",
        "pymysql",
        "psutil",
    ]
    + collect_submodules("shared")
    + collect_submodules("client")
    + collect_submodules("server")
)

# 收集数据文件
datas = collect_data_files("customtkinter")

block_cipher = None

a = Analysis(
    ["client/main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="ScreenMonitorClient",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# 服务器端打包配置
a_server = Analysis(
    ["server/main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_server = PYZ(a_server.pure, a_server.zipped_data, cipher=block_cipher)

exe_server = EXE(
    pyz_server,
    a_server.scripts,
    a_server.binaries,
    a_server.zipfiles,
    a_server.datas,
    [],
    name="ScreenMonitorServer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # 服务器端需要控制台输出
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
