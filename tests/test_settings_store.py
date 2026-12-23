"""测试配置原子持久化、Windows DPAPI Token 加密、损坏配置备份与 v1 → v2 线路字段迁移。"""

import json
import os
from pathlib import Path

import pytest

from hf_downloader.core.settings_store import (
    AppSettings,
    decrypt_secret,
    encrypt_secret,
    load_settings,
    save_settings,
)


def test_dpapi_encrypt_decrypt_roundtrip():
    secret = "hf_TestExampleToken1234567890"
    cipher = encrypt_secret(secret)
    assert cipher
    assert secret not in cipher
    assert decrypt_secret(cipher) == secret
    assert decrypt_secret("dpapi:invalid_base64!!!") == ""


def test_settings_save_load_and_no_plaintext_token(tmp_path: Path):
    cfg_path = tmp_path / "settings.json"
    settings = AppSettings(
        route_mode="mirror",
        language="ja",
        proxy_mode="manual",
        proxy_url="socks5://127.0.0.1:10808",
        max_workers=4,
        theme="light",
        save_root=str(tmp_path / "models"),
    )
    token_plain = "hf_SuperSecretTokenValue999"
    settings.set_token(token_plain)
    settings.record_recent_repo("Qwen/Qwen2.5-7B-Instruct-GGUF")

    save_settings(settings, path=cfg_path)
    raw_disk_text = cfg_path.read_text(encoding="utf-8")
    assert token_plain not in raw_disk_text
    assert settings.hf_token_encrypted in raw_disk_text

    loaded, warn = load_settings(path=cfg_path)
    assert warn is None
    assert loaded.route_mode == "mirror"
    assert loaded.routes()[0].endpoint == "https://hf-mirror.com"
    assert loaded.language == "ja"
    assert loaded.proxy_mode == "manual"
    assert loaded.proxy_url == "socks5://127.0.0.1:10808"
    assert loaded.max_workers == 4
    assert loaded.theme == "light"
    assert loaded.get_token() == token_plain
    assert loaded.recent_repos == ["Qwen/Qwen2.5-7B-Instruct-GGUF"]


def test_settings_partial_migration_preserves_existing_values(tmp_path: Path):
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text(json.dumps({"theme": "light", "max_workers": 6}), encoding="utf-8")

    loaded, warn = load_settings(path=cfg_path)
    assert warn is None
    assert loaded.theme == "light"
    assert loaded.max_workers == 6
    assert loaded.auto_link_shards is True


def test_settings_corrupted_json_creates_backup(tmp_path: Path):
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text("{broken json!!!", encoding="utf-8")

    loaded, warn = load_settings(path=cfg_path)
    assert warn is not None
    assert loaded.theme == "dark"
    backups = list(tmp_path.glob("settings.corrupted.*.json"))
    assert len(backups) == 1


def test_v1_direct_mirror_mode_migrates_to_mirror_route_and_restores_proxy(tmp_path: Path):
    """v1 的「国内镜像直连」会把代理改成直连、Xet 改成关闭；迁移后线路为镜像，代理 / Xet 还原成用户原值。"""
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "endpoint_mode": "mirror",
                "direct_mirror_mode": True,
                "proxy_mode": "none",
                "xet_mode": "disabled",
                "saved_proxy_mode_before_direct": "manual",
                "saved_xet_mode_before_direct": "enabled",
                "proxy_url": "http://127.0.0.1:7890",
                "batch_save_root": "D:/old",
            }
        ),
        encoding="utf-8",
    )
    loaded, warn = load_settings(path=cfg_path)
    assert warn is None
    assert (loaded.route_mode, loaded.proxy_mode, loaded.xet_mode) == ("mirror", "manual", "enabled")
    primary, fallback = loaded.routes()
    assert (primary.proxy_mode, primary.xet_mode, fallback) == ("none", "disabled", None)
    assert loaded.schema_version == 2


@pytest.mark.parametrize(
    ("endpoint_mode", "expected"),
    [("official", "auto"), ("mirror", "mirror"), ("custom", "custom")],
)
def test_v1_endpoint_mode_migration(tmp_path: Path, endpoint_mode: str, expected: str):
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text(json.dumps({"endpoint_mode": endpoint_mode, "custom_endpoint": "https://hub.example.com"}), encoding="utf-8")
    loaded, _ = load_settings(path=cfg_path)
    assert loaded.route_mode == expected


def test_invalid_enum_values_fall_back_to_defaults(tmp_path: Path):
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text(
        json.dumps({"route_mode": "warp", "language": "xx", "active_page": "nope", "auto_route_choice": "custom"}),
        encoding="utf-8",
    )
    loaded, _ = load_settings(path=cfg_path)
    assert (loaded.route_mode, loaded.language, loaded.active_page, loaded.auto_route_choice) == ("auto", "", "repo", "official")


def test_settings_save_root_normalizes_slashes(tmp_path: Path):
    cfg_path = tmp_path / "settings.json"
    raw_dir = "F:/" if os.name == "nt" else "/tmp//hf_models/"
    expected = "F:\\" if os.name == "nt" else "/tmp/hf_models"
    cfg_path.write_text(json.dumps({"save_root": raw_dir}), encoding="utf-8")

    loaded, warn = load_settings(path=cfg_path)
    assert warn is None
    assert loaded.save_root == expected

    loaded.save_root = raw_dir
    save_settings(loaded, path=cfg_path)
    persisted = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert persisted["save_root"] == expected
