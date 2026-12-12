# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包脚本：生成单文件可执行程序。

用法（在项目根目录）：
    python -m PyInstaller packaging/osu-hitmeter.spec --noconfirm --clean
"""

import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.dirname(SPECPATH)
ENTRY = os.path.join(ROOT, "main.py")
ICON_PNG = os.path.join(ROOT, "packaging", "icon.png")
ICON_ICO = os.path.join(ROOT, "packaging", "icon.ico")

hiddenimports = collect_submodules("websockets")
for _plat in ("_windows", "_macos", "_linux", "_hotkey", "_hotkey_windows",
              "_hotkey_macos", "_hotkey_x11", "_tray_windows", "_tray_macos",
              "_tray_linux"):
    hiddenimports.append(f"osu_hitmeter.platforms.{_plat}")
hiddenimports.append("osu_hitmeter.tray")

a = Analysis(
    [ENTRY],
    pathex=[ROOT],
    binaries=[],
    datas=[(ICON_PNG, ".")] if os.path.exists(ICON_PNG) else [],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "numpy", "PIL", "setuptools", "pip"],
    noarchive=False,
)

pyz = PYZ(a.pure)

icon = ICON_ICO if sys.platform.startswith("win") and os.path.exists(ICON_ICO) else (
    ICON_PNG if os.path.exists(ICON_PNG) else None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="osu-hitmeter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
)

if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="osu-hitmeter.app",
        icon=None,
        bundle_identifier="dev.osu-hitmeter",
        info_plist={
            "CFBundleName": "osu-hitmeter",
            "CFBundleDisplayName": "osu! Hit Error Meter",
            "CFBundleShortVersionString": "1.0.2",
            "LSUIElement": True,          # 不显示 Dock 图标
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,
        },
    )
