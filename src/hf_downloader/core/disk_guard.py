"""目标落盘路径推导、非 C 盘默认选盘与磁盘剩余空间安全校验。"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from .i18n import t
from .models import DiskSpaceReport, RepoFileEntry
from .platform_compat import (
    get_fixed_drives as _compat_get_fixed_drives,
    get_project_root,
    normalize_display_path,
    suggest_default_save_root,
)
from .selection_rules import format_bytes

_INVALID_PATH_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _get_fixed_drives() -> list[str]:
    """枚举本机固定本地磁盘根路径（如 ['C:\\', 'E:\\', ...]）。"""
    return _compat_get_fixed_drives()


def sanitize_repo_folder_name(repo_id: str) -> str:
    """从 author/repo_name 提取安全的本地文件夹名称。"""
    repo_name = repo_id.strip().strip("/").split("/")[-1]
    cleaned = _INVALID_PATH_CHARS.sub("_", repo_name).strip(". ")
    return cleaned or "hf_model"


def resolve_target_local_dir(save_root: str | Path, repo_id: str, auto_repo_subdir: bool = True) -> Path:
    """计算最终实际落盘目录；开启自动子目录时防止重复套娃。"""
    root_text = normalize_display_path(save_root)
    root_path = Path(root_text) if root_text else suggest_default_save_root()
    if not auto_repo_subdir or not repo_id.strip():
        return root_path

    repo_folder = sanitize_repo_folder_name(repo_id)
    alt_folder = _INVALID_PATH_CHARS.sub("_", repo_id.replace("/", "--")).strip(". ")
    tail_lower = root_path.name.lower()
    if tail_lower in {repo_folder.lower(), alt_folder.lower()}:
        return root_path
    return root_path / repo_folder


def find_existing_anchor(path: Path) -> Path:
    """向上查找已存在且可查询磁盘容量的祖先路径或盘符根目录。"""
    candidate = path
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    while True:
        if candidate.exists():
            return candidate
        parent = candidate.parent
        if parent == candidate:
            return candidate
        candidate = parent


def get_drive_label(path: Path) -> str:
    """获取 Windows 盘符标签（如 E:）或根路径提示。"""
    anchor = find_existing_anchor(path)
    drive = anchor.drive
    if drive:
        return drive.upper()
    return str(anchor)


def is_c_drive_path(path: Path) -> bool:
    """判断路径是否位于系统 C 盘。"""
    if os.name != "nt":
        return False
    return get_drive_label(path).startswith("C:")


def evaluate_disk_space(
    target_dir: Path,
    selected_files: list[RepoFileEntry],
    safety_ratio: float = 1.05,
) -> DiskSpaceReport:
    """评估已勾选文件体积与目标盘符剩余空间的匹配安全性。"""
    anchor = find_existing_anchor(target_dir)
    drive_label = get_drive_label(target_dir)
    try:
        usage = shutil.disk_usage(anchor)
        total_bytes = int(usage.total)
        free_bytes = int(usage.free)
    except OSError:
        total_bytes = 0
        free_bytes = 0

    selected_total_bytes = sum(max(0, f.size) for f in selected_files)
    already_on_disk_bytes = 0
    for f in selected_files:
        if f.local_status in {"verified", "size_matched"}:
            already_on_disk_bytes += max(0, f.size)
        elif f.local_status == "resumable":
            already_on_disk_bytes += min(max(0, f.size), max(0, f.downloaded_bytes))

    remaining_need_bytes = max(0, selected_total_bytes - already_on_disk_bytes)
    recommended_free_bytes = int(remaining_need_bytes * safety_ratio)

    fmt = {
        "drive": drive_label,
        "free": format_bytes(free_bytes),
        "need": format_bytes(remaining_need_bytes),
        "recommended": format_bytes(recommended_free_bytes),
        "total": format_bytes(selected_total_bytes),
        "shortage": format_bytes(max(0, remaining_need_bytes - free_bytes)),
    }
    if selected_total_bytes == 0:
        level = "warn_c_drive" if is_c_drive_path(target_dir) else "ok"
        key = "disk.c_drive_empty" if level == "warn_c_drive" else "disk.nothing_selected"
    elif remaining_need_bytes == 0:
        level, key = "ok", "disk.all_local"
    elif free_bytes < remaining_need_bytes:
        level, key = "blocked_insufficient", "disk.insufficient"
    elif free_bytes < recommended_free_bytes:
        level, key = "warn_tight", "disk.tight"
    elif is_c_drive_path(target_dir):
        level, key = "warn_c_drive", "disk.c_drive"
    else:
        level, key = "ok", "disk.ok"
    message = t(key, **fmt)

    return DiskSpaceReport(
        target_dir=normalize_display_path(target_dir),
        drive_label=drive_label,
        total_bytes=total_bytes,
        free_bytes=free_bytes,
        selected_total_bytes=selected_total_bytes,
        already_on_disk_bytes=already_on_disk_bytes,
        remaining_need_bytes=remaining_need_bytes,
        recommended_free_bytes=recommended_free_bytes,
        level=level,
        message=message,
    )
