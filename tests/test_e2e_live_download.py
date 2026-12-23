"""真实 Hugging Face 仓库端到端下载、C盘缓存隔离、防重下跳过与暂停续传测试。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from hf_downloader.core.disk_guard import get_project_root
from hf_downloader.core.repo_parser import fetch_repo_snapshot


def _snapshot_c_xet_tree() -> set[str]:
    xet_dir = Path.home() / ".cache" / "huggingface" / "xet"
    if not xet_dir.exists():
        return set()
    return {str(p.relative_to(xet_dir)) for p in xet_dir.rglob("*")}


def _run_worker_subprocess(
    job_file: Path,
    *,
    pause_after_first_event: bool = False,
    timeout: float = 90.0,
) -> list[dict]:
    src_dir = str(get_project_root() / "src")
    env = os.environ.copy()
    env["PYTHONPATH"] = src_dir
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    proc = subprocess.Popen(
        [sys.executable, "-m", "hf_downloader.core.download_worker", "--job-file", str(job_file)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )

    stderr_lines: list[str] = []

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        for err_line in proc.stderr:
            stderr_lines.append(err_line)

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    events: list[dict] = []
    sent_pause = False
    deadline = time.monotonic() + timeout
    assert proc.stdout is not None
    while True:
        if time.monotonic() > deadline:
            proc.kill()
            raise TimeoutError("download_worker subprocess timed out")
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            continue
        cleaned = line.strip()
        if not cleaned:
            continue
        evt = json.loads(cleaned)
        events.append(evt)

        if pause_after_first_event and not sent_pause and evt.get("event") in {"file_state", "progress"}:
            sent_pause = True
            assert proc.stdin is not None
            proc.stdin.write('{"cmd":"pause"}\n')
            proc.stdin.flush()

    rc = proc.wait(timeout=10)
    stderr_thread.join(timeout=2)
    stderr_out = "".join(stderr_lines)
    assert rc == 0, f"worker failed (rc={rc}): {stderr_out}"
    return events


@pytest.mark.live
def test_live_e2e_download_xet_isolation_skip_and_pause_resume(tmp_path: Path):
    repo_id = "hf-internal-testing/tiny-random-LlamaForCausalLM"
    local_dir = tmp_path / "tiny-random-LlamaForCausalLM"

    snap = fetch_repo_snapshot(repo_id=repo_id, repo_type="model", revision="main")
    assert len(snap.files) >= 5
    # 确认包含子目录文件与 Xet 文件
    target_paths = {"config.json", "tokenizer.json", "onnx/model.onnx", "model.safetensors"}
    selected = [f for f in snap.files if f.path in target_paths]
    assert len(selected) == len(target_paths)

    before_c_xet = _snapshot_c_xet_tree()

    def _write_job(files_subset):
        job_path = tmp_path / "job.json"
        job = {
            "repo_id": snap.repo_id,
            "repo_type": snap.repo_type,
            "revision": snap.revision,
            "commit_hash": snap.commit_hash,
            "local_dir": str(local_dir),
            "endpoint": "https://huggingface.co",
            "proxy_mode": "system",
            "proxy_url": "",
            "max_workers": 2,
            "max_retries": 2,
            "xet_mode": "auto",
            "files": [
                {
                    "path": f.path,
                    "size": f.size,
                    "blob_id": f.blob_id,
                    "lfs_sha256": f.lfs_sha256,
                    "xet_hash": f.xet_hash,
                }
                for f in files_subset
            ],
        }
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        return job_path

    # 阶段 1：测试中途暂停
    job_file_1 = _write_job(selected)
    pause_events = _run_worker_subprocess(job_file_1, pause_after_first_event=True)
    finish_1 = [e for e in pause_events if e.get("event") == "finished"][-1]
    assert finish_1["outcome"] == "paused"

    # 阶段 2：继续下载剩余文件（应包含子目录 onnx/model.onnx 与 Xet 文件 model.safetensors）
    resume_events = _run_worker_subprocess(job_file_1, pause_after_first_event=False)
    finish_2 = [e for e in resume_events if e.get("event") == "finished"][-1]
    assert finish_2["outcome"] == "completed"
    assert finish_2["failed_files"] == []

    # 校验文件实际落盘、子目录保留、大小完全一致
    for f in selected:
        disk_file = local_dir.joinpath(*f.path.split("/"))
        assert disk_file.is_file(), f"Missing downloaded file: {disk_file}"
        assert disk_file.stat().st_size == f.size

    # 校验 Xet 缓存隔离在目标目录，未污染 C 盘默认缓存
    after_c_xet = _snapshot_c_xet_tree()
    assert after_c_xet == before_c_xet
    assert (local_dir / ".cache" / "huggingface" / "xet").is_dir()

    # 阶段 3：二次运行同一目录，必须全部自动跳过
    skip_events = _run_worker_subprocess(job_file_1, pause_after_first_event=False)
    skipped_paths = {
        e["path"] for e in skip_events if e.get("event") == "file_state" and e.get("status") == "skipped"
    }
    assert skipped_paths == target_paths


_LIVE_BUCKET = "xtools-at/precious-datasets"


def _bucket_job(tmp_path: Path, local_dir: Path, files, xet_mode: str) -> Path:
    job_path = tmp_path / f"bucket_job_{xet_mode}.json"
    job = {
        "repo_id": _LIVE_BUCKET,
        "repo_type": "bucket",
        "revision": "",
        "commit_hash": "",
        "local_dir": str(local_dir),
        "endpoint": "https://huggingface.co",
        "proxy_mode": "system",
        "proxy_url": "",
        "max_workers": 2,
        "max_retries": 2,
        "xet_mode": xet_mode,
        "files": [
            {"path": f.path, "size": f.size, "blob_id": f.blob_id, "lfs_sha256": None, "xet_hash": f.xet_hash}
            for f in files
        ],
    }
    job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    return job_path


@pytest.mark.live
def test_live_bucket_download_xet_then_http_resume(tmp_path: Path):
    import httpx

    from hf_downloader.core.repo_parser import incomplete_path_for

    snap = fetch_repo_snapshot(repo_id=_LIVE_BUCKET, repo_type="bucket")
    small = [f for f in snap.files if 0 < f.size < 300_000][:3]
    assert len(small) == 3 and all(f.xet_hash and f.blob_id == f.xet_hash for f in small)

    # Xet 通道：下载、落盘大小一致，二次运行全部秒跳
    xet_dir = tmp_path / "bucket_xet"
    job = _bucket_job(tmp_path, xet_dir, small, "auto")
    done = [e for e in _run_worker_subprocess(job) if e.get("event") == "finished"][-1]
    assert done["outcome"] == "completed", done
    for f in small:
        assert xet_dir.joinpath(*f.path.split("/")).stat().st_size == f.size
    skipped = {e["path"] for e in _run_worker_subprocess(job) if e.get("status") == "skipped"}
    assert skipped == {f.path for f in small}

    # HTTP 通道：预置真实前 1000 字节的 .incomplete 断点，应只续传剩余部分且内容完整
    target = next(f for f in small if f.size > 1000)
    url = f"https://huggingface.co/buckets/{_LIVE_BUCKET}/resolve/" + target.path.replace("/", "%2F")
    full = httpx.get(url, follow_redirects=True, timeout=30).content
    assert len(full) == target.size
    http_dir = tmp_path / "bucket_http"
    part = incomplete_path_for(http_dir, target.path, target.expected_etag)
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_bytes(full[:1000])
    job = _bucket_job(tmp_path, http_dir, [target], "disabled")
    done = [e for e in _run_worker_subprocess(job) if e.get("event") == "finished"][-1]
    assert done["outcome"] == "completed", done
    assert http_dir.joinpath(*target.path.split("/")).read_bytes() == full
    assert not part.exists()


@pytest.mark.live
def test_live_list_author_namespace_includes_buckets():
    from hf_downloader.core.namespace_catalog import list_namespace_repos

    repos = list_namespace_repos("xtools-at")
    types = {r.repo_type for r in repos}
    assert {"model", "dataset", "bucket"} <= types
    bucket = next(r for r in repos if r.key == f"bucket:{_LIVE_BUCKET}")
    assert bucket.size and bucket.file_count


@pytest.mark.live
def test_live_auto_route_switches_to_fallback_when_primary_is_dead(tmp_path: Path):
    """「自动」线路：主线路完全连不上时，下载子进程应换到备用线路并下完，而不是卡住或直接失败。"""
    repo_id = "hf-internal-testing/tiny-random-LlamaForCausalLM"
    snap = fetch_repo_snapshot(repo_id=repo_id, repo_type="model", revision="main")
    selected = [f for f in snap.files if f.path == "config.json"]
    local_dir = tmp_path / "fallback"
    job_path = tmp_path / "fallback_job.json"
    job = {
        "repo_id": snap.repo_id,
        "repo_type": snap.repo_type,
        "revision": snap.revision,
        "commit_hash": snap.commit_hash,
        "local_dir": str(local_dir),
        # 主线路：本机一个没人监听的端口，连接立即被拒（模拟镜像 / CDN 不通）
        "endpoint": "http://127.0.0.1:9",
        "route_kind": "mirror",
        "proxy_mode": "none",
        "proxy_url": "",
        "xet_mode": "disabled",
        "fallback_route": {
            "kind": "official",
            "endpoint": "https://huggingface.co",
            "proxy_mode": "system",
            "proxy_url": "",
            "xet_mode": "auto",
        },
        "language": "en",
        "max_workers": 1,
        "max_retries": 1,
        "files": [
            {"path": f.path, "size": f.size, "blob_id": f.blob_id, "lfs_sha256": f.lfs_sha256, "xet_hash": f.xet_hash}
            for f in selected
        ],
    }
    job_path.write_text(json.dumps(job), encoding="utf-8")

    events = _run_worker_subprocess(job_path)
    switched = [e for e in events if e.get("event") == "route_switched"]
    assert [(e["kind"], e["endpoint"]) for e in switched] == [("official", "https://huggingface.co")]
    finish = [e for e in events if e.get("event") == "finished"][-1]
    assert finish["outcome"] == "completed"
    assert (local_dir / "config.json").stat().st_size == selected[0].size
