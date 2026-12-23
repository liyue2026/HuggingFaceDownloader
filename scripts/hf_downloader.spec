# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 Windows 独立目录版 EXE 或 macOS .app 应用包（均支持 --worker-mode 下载子进程）。"""

from pathlib import Path
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, copy_metadata

SPEC_DIR = Path(SPECPATH).resolve()
ROOT_DIR = SPEC_DIR.parent
SRC_DIR = ROOT_DIR / "src"

datas = []
binaries = []
hiddenimports = [
    "hf_downloader.core.download_worker",
    "socksio",
    "huggingface_hub.utils._xet",
    "huggingface_hub.utils._xet_progress_reporting",
]

for pkg in ("hf_xet", "huggingface_hub", "certifi"):
    pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
    datas.extend(pkg_datas)
    binaries.extend(pkg_bins)
    hiddenimports.extend(pkg_hidden)

binaries.extend(collect_dynamic_libs("hf_xet"))
datas.extend(copy_metadata("huggingface_hub"))
datas.extend(copy_metadata("hf_xet"))
# 界面勾选框图标与窗口图标（theme.py 的 QSS 与主窗口引用）
datas.append((str(SRC_DIR / "hf_downloader" / "ui" / "assets"), "hf_downloader/ui/assets"))
# 13 种界面语言词条（core/i18n.py 按模块相对路径 hf_downloader/locales 读取，漏打包会整窗显示英文键名）
datas.append((str(SRC_DIR / "hf_downloader" / "locales"), "hf_downloader/locales"))

win_icon = ROOT_DIR / "assets" / "icon.ico"
mac_icon = ROOT_DIR / "assets" / "icon.icns"
if not mac_icon.is_file():
    mac_icon = ROOT_DIR / "assets" / "icon.png"

a = Analysis(
    [str(SRC_DIR / "hf_downloader" / "__main__.py")],
    pathex=[str(SRC_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe_kwargs = {
    "exclude_binaries": True,
    "name": "HuggingFaceDownloader",
    "debug": False,
    "bootloader_ignore_signals": False,
    "strip": False,
    "upx": sys.platform == "win32",
    "console": False,
}
if sys.platform == "win32" and win_icon.is_file():
    exe_kwargs["icon"] = str(win_icon)

exe = EXE(
    pyz,
    a.scripts,
    [],
    **exe_kwargs,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=sys.platform == "win32",
    upx_exclude=[],
    name="HuggingFaceDownloader",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="HuggingFaceDownloader.app",
        icon=str(mac_icon) if mac_icon.is_file() else None,
        bundle_identifier="io.github.hfdownloader",
        info_plist={
            "CFBundleDisplayName": "Hugging Face Downloader",
            "CFBundleShortVersionString": os.environ.get("APP_VERSION", "1.0.1"),
            "NSHighResolutionCapable": True,
        },
    )
