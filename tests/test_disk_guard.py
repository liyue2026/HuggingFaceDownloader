"""测试目标落盘路径防套娃与磁盘剩余空间 1.05x 安全阈值评估。"""

import os
from collections import namedtuple
from pathlib import Path

from hf_downloader.core import disk_guard
from hf_downloader.core.models import RepoFileEntry


def test_suggest_default_save_root_avoids_c_drive_when_other_drives_exist():
    suggested = disk_guard.suggest_default_save_root()
    if os.name == "nt":
        other_drives = [d for d in disk_guard._get_fixed_drives() if not d.upper().startswith("C:")]
        if other_drives:
            assert not str(suggested).upper().startswith("C:")
    assert suggested.name == "HF_Models"


def test_resolve_target_local_dir_no_double_nesting(tmp_path: Path):
    base = tmp_path / "HF_Models"
    resolved = disk_guard.resolve_target_local_dir(base, "Qwen/Qwen2.5-7B-Instruct-GGUF", auto_repo_subdir=True)
    assert resolved == base / "Qwen2.5-7B-Instruct-GGUF"

    # 若用户选的路径末级已经就是仓库名，不重复套一层
    already_named = tmp_path / "Qwen2.5-7B-Instruct-GGUF"
    resolved2 = disk_guard.resolve_target_local_dir(
        already_named,
        "Qwen/Qwen2.5-7B-Instruct-GGUF",
        auto_repo_subdir=True,
    )
    assert resolved2 == already_named

    # 关闭自动建子目录时直接返回保存目录
    flat = disk_guard.resolve_target_local_dir(base, "Qwen/Qwen2.5-7B-Instruct-GGUF", auto_repo_subdir=False)
    assert flat == base


def test_evaluate_disk_space_thresholds(monkeypatch, tmp_path: Path):
    Usage = namedtuple("Usage", ["total", "used", "free"])

    # 1. 空间硬不足 (< 1.0x 净需体积)
    monkeypatch.setattr(disk_guard.shutil, "disk_usage", lambda _p: Usage(1000, 500, 500))
    monkeypatch.setattr(disk_guard, "is_c_drive_path", lambda _p: False)
    selected = [
        RepoFileEntry(path="a.gguf", name="a.gguf", parent_dir="", size=600, blob_id="b1"),
    ]
    report = disk_guard.evaluate_disk_space(tmp_path / "model", selected)
    assert report.level == "blocked_insufficient"

    # 2. 余量偏紧 (>= 1.0x 且 < 1.05x)
    monkeypatch.setattr(disk_guard.shutil, "disk_usage", lambda _p: Usage(2000, 1000, 1020))
    selected2 = [
        RepoFileEntry(path="a.gguf", name="a.gguf", parent_dir="", size=1000, blob_id="b1"),
    ]
    report2 = disk_guard.evaluate_disk_space(tmp_path / "model", selected2)
    assert report2.level == "warn_tight"

    # 3. 扣除本地已完整文件后空间充足
    selected3 = [
        RepoFileEntry(
            path="done.gguf",
            name="done.gguf",
            parent_dir="",
            size=900,
            blob_id="b1",
            local_status="verified",
            downloaded_bytes=900,
        ),
        RepoFileEntry(path="need.gguf", name="need.gguf", parent_dir="", size=100, blob_id="b2"),
    ]
    report3 = disk_guard.evaluate_disk_space(tmp_path / "model", selected3)
    assert report3.remaining_need_bytes == 100
    assert report3.level == "ok"
