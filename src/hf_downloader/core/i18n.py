"""界面多语言：扁平 JSON 词条 + 进程级当前语言（纯 Python，主界面与下载子进程共用）。

- 词条文件：``hf_downloader/locales/<语言代码>.json``，键为点分英文 ID，值为可含 ``{name}`` 占位符的文本。
- ``en.json`` 是唯一的源语言与兜底：其它语言缺键或占位符写错时自动回退英文，绝不显示空白。
- 子进程通过任务里的 ``language`` 字段调用 ``set_language``，保证日志与错误提示与界面同语言。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .platform_compat import get_system_ui_languages, platform_font_families

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
SOURCE_LANGUAGE = "en"

# (代码, 本族语名称)。顺序即界面下拉顺序；新增语言只需在此登记并放入同名 JSON。
SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("zh_CN", "简体中文"),
    ("zh_TW", "繁體中文"),
    ("ja", "日本語"),
    ("ko", "한국어"),
    ("ru", "Русский"),
    ("hi", "हिन्दी"),
    ("vi", "Tiếng Việt"),
    ("id", "Bahasa Indonesia"),
    ("ms", "Bahasa Melayu"),
    ("fil", "Tagalog"),
    ("es", "Español"),
    ("pt_BR", "Português (Brasil)"),
)
_CODES = {code for code, _ in SUPPORTED_LANGUAGES}

_catalogs: dict[str, dict[str, str]] = {}
_current = SOURCE_LANGUAGE


def _load(code: str) -> dict[str, str]:
    if code not in _catalogs:
        path = LOCALES_DIR / f"{code}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _catalogs[code] = {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    return _catalogs[code]


def match_language(tags: list[str] | tuple[str, ...]) -> str:
    """把系统语言标签（如 ``zh-Hant-TW``、``zh_CN.UTF-8``、``pt-BR``、``tl``）匹配到支持的语言，匹配不到回退英文。"""
    for raw in tags:
        cleaned = raw.strip().split(".", 1)[0].split("@", 1)[0]
        if not cleaned:
            continue
        tag = cleaned.replace("_", "-").lower()
        parts = tag.split("-")
        base = parts[0]
        if base == "zh":
            traditional = any(p in {"hant", "tw", "hk", "mo"} for p in parts[1:])
            return "zh_TW" if traditional else "zh_CN"
        if base == "pt":
            return "pt_BR"
        if base in {"tl", "fil"}:
            return "fil"
        if base == "in":  # Java 旧式印尼语代码
            return "id"
        if base in _CODES:
            return base
    return SOURCE_LANGUAGE


def detect_system_language(qt_tags: list[str] | tuple[str, ...] = ()) -> str:
    """优先使用系统原生 UI 语言列表，再补充 Qt 语言列表，匹配出默认界面语言。"""
    combined = [*get_system_ui_languages(), *qt_tags]
    return match_language(combined)


def set_language(code: str) -> str:
    """切换进程当前语言；不支持的代码回退英文。返回实际生效的代码。"""
    global _current
    _current = code if code in _CODES else SOURCE_LANGUAGE
    return _current


def current_language() -> str:
    return _current


def t(key: str, **kwargs: Any) -> str:
    """取当前语言文本并填充占位符；缺键或占位符不匹配时回退英文，英文也没有就返回键本身。"""
    for code in (_current, SOURCE_LANGUAGE):
        text = _load(code).get(key)
        if text is None:
            continue
        try:
            return text.format(**kwargs) if kwargs else text
        except (KeyError, IndexError, ValueError):
            continue
    return key


def language_font_family(code: str | None = None) -> str:
    """按当前系统与语言选择最合适的界面字体（日文汉字不用中文字形，印地语配天城文字体）。"""
    fonts = platform_font_families()
    return fonts.get(code or _current, fonts["default"]) + ", sans-serif"
