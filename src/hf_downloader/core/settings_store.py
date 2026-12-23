"""用户设置本地持久化（原子写入 + 平台原生凭据保护 + 平滑迁移）。"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .disk_guard import suggest_default_save_root
from .i18n import SUPPORTED_LANGUAGES, t
from .network_route import ROUTE_MODES, Route, build_routes
from .platform_compat import decrypt_secret, encrypt_secret, get_app_data_dir, normalize_display_path
from .selection_rules import FILTER_PRESETS

SCHEMA_VERSION = 2


BATCH_TYPES = ("model", "dataset", "space", "bucket")
BATCH_COLUMN_WIDTHS = (430, 80, 70, 110, 95, 270)
PAGES = ("repo", "batch")


@dataclass
class AppSettings:
    """完整持久化应用设置（新增字段时保留老配置已有值）。"""

    schema_version: int = SCHEMA_VERSION

    # 界面语言："" 表示跟随系统
    language: str = ""

    # 下载线路（规则见 core/network_route.py）
    route_mode: str = "auto"  # "auto" | "official" | "mirror" | "custom"
    auto_route_choice: str = "official"  # 自动模式最近一次探测选中的主线路，启动时先用它，探测完再更新
    custom_endpoint: str = ""
    hf_token_encrypted: str = ""
    proxy_mode: str = "system"  # "system" | "none" | "manual"
    proxy_url: str = ""
    max_workers: int = 3
    max_retries: int = 3
    xet_mode: str = "auto"  # "auto" | "enabled" | "disabled"

    # 下载与筛选偏好
    save_root: str = ""
    auto_repo_subdir: bool = True
    repo_type: str = "model"
    last_repo_input: str = ""
    recent_repos: list[str] = field(default_factory=list)
    last_revision: str = "main"
    filter_preset: str = "all"
    search_keyword: str = ""
    auto_link_shards: bool = True

    # 界面布局状态
    theme: str = "dark"
    active_page: str = "repo"  # "repo" 单个仓库 | "batch" 作者主页批量
    window_width: int = 1200
    window_height: int = 840
    window_x: int | None = None
    window_y: int | None = None
    window_maximized: bool = False
    tree_column_widths: list[int] = field(default_factory=lambda: [460, 170, 110, 190])
    log_expanded: bool = True
    log_only_errors: bool = False
    main_splitter_sizes: list[int] = field(default_factory=lambda: [430, 160])

    # 作者主页批量下载页
    batch_namespace: str = ""  # 最近一次打开的作者，重启后自动重新列举
    batch_type_filters: list[str] = field(default_factory=lambda: list(BATCH_TYPES))
    batch_file_preset: str = "all"
    batch_keyword: str = ""
    batch_column_widths: list[int] = field(default_factory=lambda: list(BATCH_COLUMN_WIDTHS))
    # 按作者记忆被取消勾选的仓库键（"类型:作者/名字"），下次打开同一作者时保持
    batch_unchecked: dict[str, list[str]] = field(default_factory=dict)

    def routes(self) -> tuple[Route, Route | None]:
        """当前设置下的 (主线路, 备用线路)。"""
        return build_routes(
            self.route_mode,
            auto_choice=self.auto_route_choice,
            custom_endpoint=self.custom_endpoint,
            proxy_mode=self.proxy_mode,
            proxy_url=self.proxy_url,
            xet_mode=self.xet_mode,
        )

    def get_token(self) -> str:
        """返回解密后的 Hugging Face Access Token（未设置时返回空串）。"""
        return decrypt_secret(self.hf_token_encrypted)

    def set_token(self, plain_token: str) -> None:
        """使用 DPAPI 加密保存 Token。"""
        cleaned = plain_token.strip()
        self.hf_token_encrypted = encrypt_secret(cleaned) if cleaned else ""

    def record_recent_repo(self, repo_input: str, limit: int = 20) -> None:
        """将最近使用过的仓库输入放到历史列表最前并去重。"""
        cleaned = repo_input.strip()
        if not cleaned:
            return
        deduped = [cleaned] + [item for item in self.recent_repos if item != cleaned]
        self.recent_repos = deduped[:limit]
        self.last_repo_input = cleaned


def get_default_settings_path() -> Path:
    """默认配置路径：按平台与是否系统安装返回 ``data/settings.json`` 或用户配置目录。"""
    return get_app_data_dir() / "settings.json"


def _create_default_settings() -> AppSettings:
    settings = AppSettings()
    settings.save_root = normalize_display_path(suggest_default_save_root())
    return settings


def _coerce_settings_dict(raw: dict[str, Any]) -> AppSettings:
    """将磁盘读取到的字典平滑映射到 AppSettings，缺失键补默认值，不覆盖已有值。"""
    defaults = _create_default_settings()
    data = asdict(defaults)
    _migrate_v1_network_fields(raw)
    for key, val in raw.items():
        if key not in data:
            continue
        if val is None and key not in {"window_x", "window_y"}:
            continue
        data[key] = val

    # 仅保留合法枚举值与安全边界
    if data["language"] not in {code for code, _ in SUPPORTED_LANGUAGES}:
        data["language"] = ""
    if data["route_mode"] not in ROUTE_MODES:
        data["route_mode"] = "auto"
    if data["auto_route_choice"] not in {"official", "mirror"}:
        data["auto_route_choice"] = "official"
    data["custom_endpoint"] = str(data.get("custom_endpoint") or "")
    if data["proxy_mode"] not in {"system", "none", "manual"}:
        data["proxy_mode"] = "system"
    if data["xet_mode"] not in {"auto", "enabled", "disabled"}:
        data["xet_mode"] = "auto"
    if data["repo_type"] not in {"model", "dataset", "space", "bucket"}:
        data["repo_type"] = "model"
    if data["theme"] not in {"dark", "light"}:
        data["theme"] = "dark"
    if data["active_page"] not in PAGES:
        data["active_page"] = "repo"
    data["save_root"] = normalize_display_path(str(data.get("save_root") or "")) or normalize_display_path(
        suggest_default_save_root()
    )

    data["max_workers"] = max(1, min(8, int(data.get("max_workers", 3))))
    data["max_retries"] = max(0, min(10, int(data.get("max_retries", 3))))
    data["window_width"] = max(860, int(data.get("window_width", 1200)))
    data["window_height"] = max(620, int(data.get("window_height", 840)))

    if not isinstance(data.get("recent_repos"), list):
        data["recent_repos"] = []
    else:
        data["recent_repos"] = [str(x) for x in data["recent_repos"] if str(x).strip()][:20]

    if not isinstance(data.get("tree_column_widths"), list) or len(data["tree_column_widths"]) != 4:
        data["tree_column_widths"] = [460, 170, 110, 190]
    else:
        data["tree_column_widths"] = [max(50, int(w)) for w in data["tree_column_widths"]]

    if not isinstance(data.get("main_splitter_sizes"), list) or len(data["main_splitter_sizes"]) != 2:
        data["main_splitter_sizes"] = [430, 160]
    else:
        data["main_splitter_sizes"] = [max(80, int(s)) for s in data["main_splitter_sizes"]]

    _coerce_batch_fields(data)
    data["schema_version"] = SCHEMA_VERSION
    return AppSettings(**data)


def _migrate_v1_network_fields(raw: dict[str, Any]) -> None:
    """v1 用 endpoint_mode + direct_mirror_mode（会把代理改成直连、Xet 改成关闭，并备份原值）表达线路；
    v2 改为 route_mode，镜像线路自带直连与关 Xet，所以把被临时改掉的代理 / Xet 设置还原回用户原值。"""
    if "route_mode" in raw or "endpoint_mode" not in raw and "direct_mirror_mode" not in raw:
        return
    endpoint_mode = raw.get("endpoint_mode")
    if raw.get("direct_mirror_mode"):
        raw["route_mode"] = "mirror"
        raw["proxy_mode"] = raw.get("saved_proxy_mode_before_direct") or "system"
        raw["xet_mode"] = raw.get("saved_xet_mode_before_direct") or "auto"
    elif endpoint_mode == "mirror":
        raw["route_mode"] = "mirror"
    elif endpoint_mode == "custom":
        raw["route_mode"] = "custom"
    else:
        raw["route_mode"] = "auto"


def _coerce_batch_fields(data: dict[str, Any]) -> None:
    filters = data.get("batch_type_filters")
    data["batch_type_filters"] = (
        [t for t in filters if t in BATCH_TYPES] if isinstance(filters, list) else list(BATCH_TYPES)
    )
    if data.get("batch_file_preset") not in FILTER_PRESETS:
        data["batch_file_preset"] = "all"
    data["batch_keyword"] = str(data.get("batch_keyword") or "")
    data["batch_namespace"] = str(data.get("batch_namespace") or "")
    widths = data.get("batch_column_widths")
    data["batch_column_widths"] = (
        [max(40, int(w)) for w in widths]
        if isinstance(widths, list) and len(widths) == len(BATCH_COLUMN_WIDTHS)
        else list(BATCH_COLUMN_WIDTHS)
    )
    unchecked = data.get("batch_unchecked")
    data["batch_unchecked"] = (
        {str(ns): [str(k) for k in keys] for ns, keys in unchecked.items() if isinstance(keys, list)}
        if isinstance(unchecked, dict)
        else {}
    )


def load_settings(path: Path | None = None) -> tuple[AppSettings, str | None]:
    """读取本地持久化配置。

    返回 ``(settings, warning_message)``；若配置文件损坏，先备份损坏文件再恢复默认设置。
    """
    target = path or get_default_settings_path()
    if not target.exists():
        return _create_default_settings(), None

    try:
        text = target.read_text(encoding="utf-8")
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("settings root is not a JSON object")
        return _coerce_settings_dict(raw), None
    except Exception as exc:
        # 保留损坏现场供排查，绝不静默丢弃
        backup_name = f"{target.stem}.corrupted.{int(time.time())}{target.suffix}"
        backup_path = target.with_name(backup_name)
        try:
            os.replace(target, backup_path)
            warn = t("settings.corrupted_backup", error=exc, backup=backup_name)
        except OSError:
            warn = t("settings.corrupted", error=exc)
        return _create_default_settings(), warn


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    """使用同目录临时文件 + fsync + os.replace 原子写入配置。"""
    target = path or get_default_settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(settings)
    payload["schema_version"] = SCHEMA_VERSION
    if payload.get("save_root"):
        payload["save_root"] = normalize_display_path(str(payload["save_root"]))

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(target.parent),
            prefix=f".{target.stem}_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
