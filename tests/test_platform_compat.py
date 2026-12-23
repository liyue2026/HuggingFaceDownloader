"""跨平台适配层与系统语言优先顺序测试（不依赖真实 Mac / Linux 机器）。"""

from __future__ import annotations

from pathlib import Path
import sys

from hf_downloader.core import i18n, platform_compat


def test_match_language_strips_encoding_and_modifiers():
    assert i18n.match_language(["zh_CN.UTF-8"]) == "zh_CN"
    assert i18n.match_language(["zh_TW.UTF-8"]) == "zh_TW"
    assert i18n.match_language(["ja_JP.UTF-8@variant"]) == "ja"
    assert i18n.match_language(["C", "POSIX", "ko_KR.UTF-8"]) == "ko"


def test_detect_system_language_prefers_native_os_ui_language_over_qt(monkeypatch):
    # 模拟 Windows 11 中文系统安装了英文语言包时 Qt 返回 en-US 在前，但原生 API 返回 zh-CN
    monkeypatch.setattr(i18n, "get_system_ui_languages", lambda: ["zh-CN", "en-US"])
    qt_tags = ["en-Latn-US", "en-US", "zh-Hans-SG", "zh-CN"]
    assert i18n.detect_system_language(qt_tags) == "zh_CN"

    # 若原生 API 未返回任何有效语言，仍会回退 Qt 列表
    monkeypatch.setattr(i18n, "get_system_ui_languages", lambda: [])
    assert i18n.detect_system_language(["ja-JP", "en-US"]) == "ja"


def test_suggest_default_save_root_on_posix_uses_downloads_not_root(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(platform_compat.os, "name", "posix")
    monkeypatch.setattr(platform_compat.Path, "home", classmethod(lambda cls: tmp_path))
    assert platform_compat.get_fixed_drives() == ["/"]
    suggested = platform_compat.suggest_default_save_root()
    assert suggested == tmp_path / "Downloads" / "HF_Models"
    assert str(suggested) != "/HF_Models"


def test_get_app_data_dir_handles_frozen_macos_and_windows(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(platform_compat.Path, "home", classmethod(lambda cls: tmp_path))

    # 1. 源码运行保持在仓库根 data/
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert platform_compat.get_app_data_dir() == platform_compat.get_project_root() / "data"

    # 2. 冻结版 macOS .app 必须存到 Application Support
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(platform_compat.sys, "platform", "darwin")
    assert platform_compat.get_app_data_dir() == tmp_path / "Library" / "Application Support" / "HuggingFaceDownloader"

    # 3. 冻结版 Windows 便携目录可写时留在 exe 旁 data/
    portable_exe = tmp_path / "PortableApp" / "HuggingFaceDownloader.exe"
    portable_exe.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(platform_compat.sys, "platform", "win32")
    monkeypatch.setattr(platform_compat.sys, "executable", str(portable_exe))
    assert platform_compat.get_app_data_dir() == portable_exe.parent / "data"

    # 4. 冻结版 Windows 若装在 Program Files 下则转入 %LOCALAPPDATA%
    prog_files = tmp_path / "Program Files"
    installed_exe = prog_files / "HuggingFaceDownloader" / "HuggingFaceDownloader.exe"
    installed_exe.parent.mkdir(parents=True, exist_ok=True)
    local_app = tmp_path / "LocalAppData"
    monkeypatch.setenv("ProgramFiles", str(prog_files))
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))
    monkeypatch.setattr(platform_compat.sys, "executable", str(installed_exe))
    assert platform_compat.get_app_data_dir() == local_app / "HuggingFaceDownloader"


def test_secret_fallback_on_posix_without_keychain(monkeypatch):
    monkeypatch.setattr(platform_compat.os, "name", "posix")
    monkeypatch.setattr(platform_compat.sys, "platform", "darwin")
    monkeypatch.setenv("HF_DOWNLOADER_NO_KEYCHAIN", "1")
    cipher = platform_compat.encrypt_secret("hf_secret_macos_123")
    assert cipher.startswith("b64:")
    assert platform_compat.decrypt_secret(cipher) == "hf_secret_macos_123"
    # 跨平台配置安全兜底：DPAPI 密文在非 Windows 上安全返回空字符串而不崩溃
    assert platform_compat.decrypt_secret("dpapi:abc") == ""


def test_language_font_family_per_platform(monkeypatch):
    monkeypatch.setattr(platform_compat.sys, "platform", "darwin")
    assert "PingFang SC" in i18n.language_font_family("zh_CN")
    assert "Hiragino Sans" in i18n.language_font_family("ja")

    monkeypatch.setattr(platform_compat.sys, "platform", "win32")
    monkeypatch.setattr(platform_compat.os, "name", "nt")
    assert "Microsoft YaHei UI" in i18n.language_font_family("zh_CN")


def test_normalize_display_path_windows_and_posix(monkeypatch):
    monkeypatch.setattr(platform_compat.os, "name", "nt")
    assert platform_compat.normalize_display_path("F:/") == "F:\\"
    assert platform_compat.normalize_display_path("f:") == "F:\\"
    assert platform_compat.normalize_display_path("F://") == "F:\\"
    assert platform_compat.normalize_display_path("D:/HF_Models/") == "D:\\HF_Models"
    assert platform_compat.normalize_display_path(r"\\server\share\models") == r"\\server\share\models"

    monkeypatch.setattr(platform_compat.os, "name", "posix")
    assert platform_compat.normalize_display_path("/Users/me//HF_Models/") == "/Users/me/HF_Models"
    assert platform_compat.normalize_display_path("/") == "/"
    assert platform_compat.normalize_display_path("") == ""
