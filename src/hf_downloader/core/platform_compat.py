"""跨平台系统适配层：统一封装 Windows / macOS / Linux（及未来移动端核心复用）的 OS 差异。

设计原则：
1. 本模块严禁导入 PySide6，保证下载子进程与纯核心测试无界面依赖。
2. 所有 Windows 专用类型（如 ``ctypes.wintypes`` / ``windll``）均在 Windows 分支内按需延迟导入，
   避免在 macOS / Linux 导入时因缺少 ``ctypes.wintypes`` 或 ``windll`` 而崩溃。
"""

from __future__ import annotations

import base64
import ctypes
import locale
import ntpath
import os
from pathlib import Path
import posixpath
import shutil
import signal
import subprocess
import sys
import tempfile

_DRIVE_FIXED = 3
_DPAPI_PREFIX = "dpapi:"
_KEYCHAIN_PREFIX = "keychain:"
_KEYCHAIN_SERVICE = "HuggingFaceDownloader"
_KEYCHAIN_ACCOUNT = "hf_token"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


def get_system_ui_languages() -> list[str]:
    """读取当前操作系统的首选界面语言列表（BCP-47 标签优先顺序）。

    在 Windows 上直接读取 ``GetUserPreferredUILanguages`` 与 ``GetUserDefaultUILanguage``，
    绕开 Qt6 ``QLocale.system().uiLanguages()`` 在安装了英文语言包/输入法时把 ``en-US``
    排在中文显示语言前面的问题。
    """
    tags: list[str] = []

    def _add(tag: str) -> None:
        cleaned = tag.strip()
        if cleaned and cleaned not in tags:
            tags.append(cleaned)

    if sys.platform == "win32":
        try:
            k32 = ctypes.windll.kernel32
            # MUI_LANGUAGE_NAME = 0x08：返回如 ["zh-CN", "en-US"] 的 BCP-47 标签
            num_langs = ctypes.c_ulong(0)
            buf_size = ctypes.c_ulong(0)
            if k32.GetUserPreferredUILanguages(0x08, ctypes.byref(num_langs), None, ctypes.byref(buf_size)) and buf_size.value > 0:
                buf = ctypes.create_unicode_buffer(buf_size.value)
                if k32.GetUserPreferredUILanguages(0x08, ctypes.byref(num_langs), buf, ctypes.byref(buf_size)):
                    raw_multi = ctypes.wstring_at(buf, buf_size.value)
                    for item in raw_multi.split("\x00"):
                        _add(item)

            lcid = k32.GetUserDefaultUILanguage()
            if lcid:
                loc_buf = ctypes.create_unicode_buffer(85)
                if k32.LCIDToLocaleName(lcid, loc_buf, 85, 0):
                    _add(loc_buf.value)
        except Exception:
            pass
    elif sys.platform == "darwin":
        for env_key in ("LC_ALL", "LC_MESSAGES", "LANG"):
            val = os.environ.get(env_key, "").strip()
            if val and val.upper() not in {"C", "POSIX"}:
                _add(val)
        try:
            proc = subprocess.run(
                ["defaults", "read", "-g", "AppleLanguages"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                for raw_line in proc.stdout.splitlines():
                    token = raw_line.strip().strip('()," ')
                    if token and token not in {"(", ")"}:
                        _add(token)
        except Exception:
            pass
    else:
        language_env = os.environ.get("LANGUAGE", "").strip()
        if language_env:
            for item in language_env.split(":"):
                if item.strip().upper() not in {"C", "POSIX"}:
                    _add(item)
        for env_key in ("LC_ALL", "LC_MESSAGES", "LANG"):
            val = os.environ.get(env_key, "").strip()
            if val and val.upper() not in {"C", "POSIX"}:
                _add(val)

    try:
        loc_name, _ = locale.getlocale()
        if loc_name and loc_name.upper() not in {"C", "POSIX"} and "_" in loc_name and len(loc_name) <= 16:
            _add(loc_name)
    except Exception:
        pass

    return tags


def get_project_root() -> Path:
    """动态推导应用根目录（源码模式取仓库根，打包模式取可执行文件所在目录）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=str(path), prefix=".write_test_", delete=True):
            pass
        return True
    except OSError:
        return False


def get_app_data_dir() -> Path:
    """返回应用配置落盘目录：源码/Windows便携版用 ``data/``，系统安装/macOS .app 用用户配置目录。"""
    if not getattr(sys, "frozen", False):
        return get_project_root() / "data"

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "HuggingFaceDownloader"

    if sys.platform == "win32":
        exe_dir = Path(sys.executable).resolve().parent
        exe_norm = os.path.normcase(str(exe_dir))
        protected_roots = [
            os.environ.get("ProgramFiles", ""),
            os.environ.get("ProgramFiles(x86)", ""),
            os.environ.get("SystemRoot", ""),
        ]
        in_protected = any(
            root and (exe_norm == os.path.normcase(root) or exe_norm.startswith(os.path.normcase(root) + os.sep))
            for root in protected_roots
        )
        portable_dir = exe_dir / "data"
        if not in_protected and _is_writable_dir(portable_dir):
            return portable_dir
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local_app_data) / "HuggingFaceDownloader"

    xdg_cfg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg_cfg) / "HuggingFaceDownloader"


def get_runtime_dir() -> Path:
    """返回运行期临时任务清单目录，不可写时回退系统临时目录。"""
    candidate = get_app_data_dir()
    if _is_writable_dir(candidate):
        return candidate
    fallback = Path(tempfile.gettempdir()) / "HuggingFaceDownloader"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def normalize_display_path(raw: str | Path) -> str:
    """把本地文件系统路径规范为当前操作系统的标准分隔符（Windows 一律反斜杠 ``\\``，POSIX 一律 ``/``）。"""
    text = str(raw).strip()
    if not text:
        return ""
    if os.name == "nt":
        text = text.replace("/", "\\")
        if len(text) == 2 and text[1] == ":" and text[0].isalpha():
            return f"{text[0].upper()}:\\"
        norm = ntpath.normpath(text)
        if len(norm) >= 2 and norm[1] == ":" and norm[0].isalpha():
            norm = norm[0].upper() + norm[1:]
        if len(norm) == 2 and norm[1] == ":":
            norm += "\\"
        return norm
    return posixpath.normpath(text)


def get_fixed_drives() -> list[str]:
    """枚举本机固定本地磁盘根路径（Windows 返回如 ``['C:\\', 'E:\\']``，POSIX 返回 ``['/']``）。"""
    if os.name != "nt":
        return ["/"]
    drives: list[str] = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for offset in range(26):
        if bitmask & (1 << offset):
            letter = chr(ord("A") + offset)
            root = f"{letter}:\\"
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root)
            if drive_type == _DRIVE_FIXED:
                drives.append(root)
    return drives


def suggest_default_save_root() -> Path:
    """推荐首次启动的默认模型保存根目录。

    Windows 上优先选择除 C 盘外剩余空间最大的固定磁盘下的 ``HF_Models``；
    macOS / Linux 上指向用户下载目录下的 ``HF_Models``（绝不写系统只读根目录 ``/HF_Models``）。
    """
    if os.name != "nt":
        return Path.home() / "Downloads" / "HF_Models"

    candidates: list[tuple[int, str]] = []
    for root in get_fixed_drives():
        if root.upper().startswith("C:"):
            continue
        try:
            usage = shutil.disk_usage(root)
            candidates.append((usage.free, root))
        except OSError:
            continue

    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        return Path(candidates[0][1]) / "HF_Models"

    project_parent = get_project_root().parent
    if not str(project_parent).upper().startswith("C:"):
        return project_parent / "HF_Models"
    return Path.home() / "Downloads" / "HF_Models"


def _win_dpapi_encrypt(plain_text: str) -> str:
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    raw = plain_text.encode("utf-8")
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    in_blob = _DataBlob(len(raw), buf)
    out_blob = _DataBlob()

    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "HuggingFaceDownloaderToken",
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("Windows DPAPI failed to encrypt the token.")
    try:
        cipher_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    return _DPAPI_PREFIX + base64.b64encode(cipher_bytes).decode("ascii")


def _win_dpapi_decrypt(cipher_text: str) -> str:
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    try:
        raw = base64.b64decode(cipher_text[len(_DPAPI_PREFIX) :])
        if not raw:
            return ""
        buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        in_blob = _DataBlob(len(raw), buf)
        out_blob = _DataBlob()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            return ""
        try:
            plain_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return plain_bytes.decode("utf-8")
        finally:
            ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return ""


def _macos_keychain_set(plain_text: str) -> bool:
    if sys.platform != "darwin" or os.environ.get("HF_DOWNLOADER_NO_KEYCHAIN") == "1":
        return False
    # 通过 security -i 的 stdin 传密码，确保 Token 绝不出现在命令行参数与 ps 进程列表里
    escaped = plain_text.replace("\\", "\\\\").replace('"', '\\"')
    stdin_cmd = f'add-generic-password -U -s "{_KEYCHAIN_SERVICE}" -a "{_KEYCHAIN_ACCOUNT}" -w "{escaped}"\n'
    try:
        proc = subprocess.run(
            ["/usr/bin/security", "-i"],
            input=stdin_cmd,
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _macos_keychain_get() -> str:
    if sys.platform != "darwin" or os.environ.get("HF_DOWNLOADER_NO_KEYCHAIN") == "1":
        return ""
    try:
        proc = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", _KEYCHAIN_SERVICE, "-a", _KEYCHAIN_ACCOUNT, "-w"],
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.rstrip("\r\n")
        return ""
    except Exception:
        return ""


def encrypt_secret(plain_text: str) -> str:
    """按当前平台安全存储敏感凭据（Windows 用 DPAPI，macOS 优先系统钥匙串，其余 POSIX 用受权限保护编码）。"""
    if not plain_text:
        return ""
    if os.name == "nt":
        return _win_dpapi_encrypt(plain_text)
    if sys.platform == "darwin" and _macos_keychain_set(plain_text):
        return f"{_KEYCHAIN_PREFIX}{_KEYCHAIN_ACCOUNT}"
    encoded = base64.b64encode(plain_text.encode("utf-8")).decode("ascii")
    return f"b64:{encoded}"


def decrypt_secret(cipher_text: str) -> str:
    """读取并解密已存储的凭据；格式不匹配或损坏时安全返回空字符串。"""
    if not cipher_text:
        return ""
    if cipher_text.startswith(_DPAPI_PREFIX):
        return _win_dpapi_decrypt(cipher_text) if os.name == "nt" else ""
    if cipher_text.startswith(_KEYCHAIN_PREFIX):
        return _macos_keychain_get() if sys.platform == "darwin" else ""
    if cipher_text.startswith("b64:") and os.name != "nt":
        try:
            return base64.b64decode(cipher_text[4:]).decode("utf-8")
        except Exception:
            return ""
    return ""


def terminate_process_tree(pid: int) -> bool:
    """按平台强制结束指定进程及其子进程/进程组。"""
    if pid <= 0:
        return False
    if os.name == "nt":
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                creationflags=creation_flags,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    sigkill = getattr(signal, "SIGKILL", signal.SIGTERM)
    try:
        if hasattr(os, "killpg"):
            os.killpg(pid, sigkill)
            return True
    except ProcessLookupError:
        return True
    except Exception:
        pass
    try:
        os.kill(pid, sigkill)
        return True
    except ProcessLookupError:
        return True
    except Exception:
        return False


def platform_font_families() -> dict[str, str]:
    """按运行操作系统返回各语言最清晰的原生字体栈。"""
    if sys.platform == "darwin":
        return {
            "zh_CN": '"PingFang SC", "Hiragino Sans GB", "-apple-system"',
            "zh_TW": '"PingFang TC", "Hiragino Sans CNS", "-apple-system"',
            "ja": '"Hiragino Sans", "Hiragino Kaku Gothic ProN", "-apple-system"',
            "ko": '"Apple SD Gothic Neo", "-apple-system"',
            "hi": '"Kohinoor Devanagari", "Devanagari Sangam MN", "-apple-system"',
            "default": '"-apple-system", "SF Pro Text", "PingFang SC"',
        }
    if os.name == "nt":
        return {
            "zh_CN": '"Microsoft YaHei UI", "Segoe UI"',
            "zh_TW": '"Microsoft JhengHei UI", "Segoe UI"',
            "ja": '"Yu Gothic UI", "Meiryo UI", "Segoe UI"',
            "ko": '"Malgun Gothic", "Segoe UI"',
            "hi": '"Nirmala UI", "Segoe UI"',
            "default": '"Segoe UI", "Microsoft YaHei UI"',
        }
    return {
        "zh_CN": '"Noto Sans CJK SC", "WenQuanYi Micro Hei", "Noto Sans"',
        "zh_TW": '"Noto Sans CJK TC", "Noto Sans"',
        "ja": '"Noto Sans CJK JP", "Noto Sans"',
        "ko": '"Noto Sans CJK KR", "Noto Sans"',
        "hi": '"Noto Sans Devanagari", "Noto Sans"',
        "default": '"Noto Sans", "DejaVu Sans", "Liberation Sans"',
    }
