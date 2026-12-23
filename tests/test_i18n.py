"""测试界面多语言：语言包完整、占位符一致、代码里用到的文案键都存在，以及系统语言匹配与回退。"""

import json
from pathlib import Path
import re
import string

import pytest

from hf_downloader.core import i18n
from hf_downloader.core.i18n import SUPPORTED_LANGUAGES, match_language, set_language, t

_PKG = Path(i18n.__file__).resolve().parent.parent
_LOCALES = _PKG / "locales"
_EN = json.loads((_LOCALES / "en.json").read_text(encoding="utf-8"))


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("code", [code for code, _ in SUPPORTED_LANGUAGES])
def test_every_language_has_every_key_with_the_same_placeholders(code: str):
    path = _LOCALES / f"{code}.json"
    assert path.is_file(), f"missing locale file {path.name}"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == set(_EN), f"{code}: missing {sorted(set(_EN) - set(data))[:10]}, extra {sorted(set(data) - set(_EN))[:10]}"
    for key, english in _EN.items():
        assert _fields(data[key]) == _fields(english), f"{code}:{key} placeholders differ"
        assert data[key].strip(), f"{code}:{key} is empty"
        # Qt 按钮/复选框把 & 当作快捷键标记吞掉（"Configs & docs" 会显示成 "Configs  docs"），词条里一律写成 and/和
        assert "&" not in data[key], f"{code}:{key} contains '&', which Qt buttons swallow; write it out instead"


def test_every_literal_key_used_in_code_exists():
    pattern = re.compile(r"""\bt\(\s*["']([a-z0-9_.]+)["']""")
    missing: list[str] = []
    for source in _PKG.rglob("*.py"):
        for key in pattern.findall(source.read_text(encoding="utf-8")):
            if not key.endswith(".") and key not in _EN:
                missing.append(f"{source.name}: {key}")
    assert missing == []


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (["zh-Hans-CN"], "zh_CN"),
        (["zh-CN"], "zh_CN"),
        (["zh-Hant-TW"], "zh_TW"),
        (["zh-HK"], "zh_TW"),
        (["pt-PT"], "pt_BR"),
        (["fil-PH"], "fil"),
        (["tl"], "fil"),
        (["in-ID"], "id"),
        (["ms-MY"], "ms"),
        (["de-DE", "ja-JP"], "ja"),
        (["de-DE"], "en"),
        ([], "en"),
    ],
)
def test_match_language(tags: list[str], expected: str):
    assert match_language(tags) == expected


def test_translate_falls_back_to_english_and_key():
    set_language("ja")
    try:
        assert t("no.such.key") == "no.such.key"
        # 缺少格式参数时不抛异常
        assert t("dl.files_done")
    finally:
        set_language("en")
    assert set_language("xx") == "en"
