"""独立下载子进程引擎（通过 stdout JSON Lines 汇报进度，stdin 接收暂停/取消指令）。

关键隔离设计：
1. 在 import huggingface_hub / hf_xet 之前，把 HF_HOME、HF_HUB_CACHE、HF_XET_CACHE
   全部重定向到目标保存盘符的隐藏 `.cache/huggingface/` 目录，彻底防止 C 盘堆积缓存。
2. 同步系统代理或手动代理到环境变量（供 Rust 版 hf_xet 使用）以及 httpx 客户端工厂。
3. 遇到暂停/取消信号时调用 abort_xet_session() 并通过自定义进度条钩子秒级中断。
4. 「自动」线路下任务会带一条备用线路：主线路遇到网络类故障（如镜像跳转的 CDN 连不上）时，
   整个进程切换到备用线路继续，已下载的断点不丢（规则见 core/network_route.py）。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
import urllib.request
from typing import Any


_PROXY_ENV_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "NO_PROXY", "no_proxy")


class _WorkerStoppedError(Exception):
    """内部控制异常：用于响应用户的暂停或取消指令。"""


def _apply_proxy_env(proxy_mode: str, proxy_url: str, system_proxies: dict[str, str]) -> None:
    """把代理写进标准环境变量，供 Rust 版 hf_xet 与 httpx 使用同一出口（换线时会再次调用）。"""
    for key in _PROXY_ENV_KEYS:
        os.environ.pop(key, None)
    if proxy_mode == "none":
        os.environ["NO_PROXY"] = "*"
        os.environ["no_proxy"] = "*"
    elif proxy_mode == "manual" and proxy_url:
        for key in _PROXY_ENV_KEYS[:6]:
            os.environ[key] = proxy_url
    elif proxy_mode == "system":
        http_p = system_proxies.get("http") or system_proxies.get("all")
        https_p = system_proxies.get("https") or http_p
        if http_p:
            os.environ["HTTP_PROXY"] = http_p
            os.environ["http_proxy"] = http_p
        if https_p:
            os.environ["HTTPS_PROXY"] = https_p
            os.environ["https_proxy"] = https_p


def _setup_environment_before_hf_import(job: dict[str, Any]) -> Path:
    """在导入 huggingface_hub 之前设置所有环境隔离与代理变量。"""
    local_dir = Path(job["local_dir"]).resolve()
    cache_root = local_dir / ".cache" / "huggingface"
    hub_cache = cache_root / "hub"
    xet_cache = cache_root / "xet"

    cache_root.mkdir(parents=True, exist_ok=True)
    hub_cache.mkdir(parents=True, exist_ok=True)
    xet_cache.mkdir(parents=True, exist_ok=True)

    os.environ["HF_HOME"] = str(cache_root)
    os.environ["HF_HUB_CACHE"] = str(hub_cache)
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(hub_cache)
    os.environ["HF_XET_CACHE"] = str(xet_cache)
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "0"
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

    endpoint = str(job.get("endpoint") or "https://huggingface.co").strip().rstrip("/")
    os.environ["HF_ENDPOINT"] = endpoint

    xet_mode = str(job.get("xet_mode") or "auto")
    if xet_mode == "disabled":
        os.environ["HF_HUB_DISABLE_XET"] = "1"
    else:
        os.environ.pop("HF_HUB_DISABLE_XET", None)
        # 禁用 hf_xet Rust 内部多轮重试，由外层 Python 重试循环统一接管（通道受阻时可秒级切回 HTTP 并响应暂停/取消）
        os.environ.setdefault("HF_XET_CLIENT_RETRY_MAX_ATTEMPTS", "1")
        os.environ.setdefault("HF_XET_CLIENT_RETRY_MAX_DURATION", "8s")
        os.environ.setdefault("HF_XET_CLIENT_CONNECT_TIMEOUT", "8s" if xet_mode == "auto" else "15s")
        os.environ.setdefault("HF_XET_CLIENT_READ_TIMEOUT", "30s")

    # 必须在改写任何代理环境变量之前读取系统代理：一旦写入 NO_PROXY，urllib 就不再去读 Windows 注册表代理
    system_proxies = urllib.request.getproxies()
    job["_system_proxies"] = system_proxies
    _apply_proxy_env(str(job.get("proxy_mode") or "system"), str(job.get("proxy_url") or "").strip(), system_proxies)

    return cache_root


def _is_xet_channel_error(exc: BaseException, advice_code: str) -> bool:
    if advice_code in {"XET_CHANNEL_ERROR", "NETWORK_TIMEOUT", "PROXY_ERROR", "SSL_CERT_ERROR"}:
        return True
    if isinstance(exc, ConnectionError):
        return True
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "xet" in name or "xet" in msg or "cas" in msg or "request middleware error" in msg


def run_job(job: dict[str, Any], token: str) -> int:
    """执行完整下载任务并输出 UTF-8 JSONL 事件流。"""
    cache_root = _setup_environment_before_hf_import(job)
    hub_cache = cache_root / "hub"
    xet_cache = cache_root / "xet"

    # 环境隔离生效后再导入 huggingface_hub 及其常量模块
    import huggingface_hub.constants as hf_constants
    from huggingface_hub import hf_hub_download
    from huggingface_hub._tree_cache import TreeCacheEntry, tree_cache_folder_for_local_dir, write_tree_cache
    from huggingface_hub.utils._xet import abort_xet_session

    from hf_downloader.core.error_advisor import diagnose_exception, sanitize_secret_text
    from hf_downloader.core.i18n import set_language, t
    from hf_downloader.core.models import RepoFileEntry
    from hf_downloader.core.network_route import Route, should_switch_route
    from hf_downloader.core.platform_compat import normalize_display_path
    from hf_downloader.core.repo_parser import configure_hf_http_client, inspect_local_files

    set_language(str(job.get("language") or "en"))
    endpoint = str(job.get("endpoint") or "https://huggingface.co").strip().rstrip("/")
    proxy_mode = str(job.get("proxy_mode") or "system")
    proxy_url = str(job.get("proxy_url") or "").strip()
    configure_hf_http_client(proxy_mode=proxy_mode, proxy_url=proxy_url)
    # 当前生效线路（换线后整个进程共用新值）；fallback 只用一次
    route_box: dict[str, Any] = {
        "endpoint": endpoint,
        "kind": str(job.get("route_kind") or "custom"),
        "fallback": Route.from_dict(job.get("fallback_route")),
    }

    repo_id = str(job["repo_id"])
    repo_type = str(job.get("repo_type") or "model")
    revision = str(job.get("revision") or "main")
    commit_hash = str(job.get("commit_hash") or revision)
    local_dir = Path(job["local_dir"]).resolve()
    local_dir.mkdir(parents=True, exist_ok=True)
    max_workers = max(1, min(8, int(job.get("max_workers") or 3)))
    max_retries = max(0, min(10, int(job.get("max_retries") or 3)))
    xet_mode = str(job.get("xet_mode") or "auto")

    raw_files = list(job.get("files") or [])
    entries: list[RepoFileEntry] = []
    tree_entries: dict[str, TreeCacheEntry] = {}
    for item in raw_files:
        rel_path = str(item["path"]).replace("\\", "/").strip("/")
        size = int(item.get("size") or 0)
        blob_id = str(item.get("blob_id") or "")
        lfs_sha256 = item.get("lfs_sha256")
        xet_hash = item.get("xet_hash")
        entry = RepoFileEntry(
            path=rel_path,
            name=rel_path.rsplit("/", 1)[-1],
            parent_dir=rel_path.rsplit("/", 1)[0] if "/" in rel_path else "",
            size=size,
            blob_id=blob_id,
            lfs_sha256=lfs_sha256,
            xet_hash=xet_hash,
        )
        entries.append(entry)
        if blob_id:
            tree_entries[rel_path] = TreeCacheEntry(
                size=size,
                blob_id=blob_id,
                lfs_sha256=lfs_sha256,
                lfs_size=size if lfs_sha256 else None,
                xet_hash=xet_hash,
            )

    # 预填官方树缓存，下载 Xet 文件时可跳过多余 HEAD 请求
    if tree_entries and len(commit_hash) == 40:
        try:
            write_tree_cache(tree_cache_folder_for_local_dir(str(local_dir)), commit_hash, tree_entries)
        except Exception:
            pass

    inspect_local_files(entries, local_dir=local_dir, commit_hash=commit_hash)

    # Bucket 不是 git 仓库，hf_hub_download 不支持，改走专用下载器（同样支持 Xet 与 HTTP 断点续传）
    bucket_downloaders: dict[str, Any] = {}

    def _bucket_downloader(current_endpoint: str):
        if current_endpoint not in bucket_downloaders:
            from hf_downloader.core.bucket_download import BucketFileDownloader

            bucket_downloaders[current_endpoint] = BucketFileDownloader(
                repo_id, endpoint=current_endpoint, token=token, local_dir=local_dir
            )
        return bucket_downloaders[current_endpoint]

    emit_lock = threading.Lock()
    state_lock = threading.Lock()
    fallback_lock = threading.Lock()
    stop_event = threading.Event()
    stop_mode_box = {"mode": ""}  # "paused" | "cancelled"
    xet_fallback_box = {"active": False}

    def emit(payload: dict[str, Any]) -> None:
        line = json.dumps(payload, ensure_ascii=False)
        with emit_lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def _sanitize_param(val: Any) -> Any:
        if isinstance(val, str):
            return sanitize_secret_text(val)
        if isinstance(val, dict):
            return {k: _sanitize_param(v) for k, v in val.items()}
        return val

    def emit_log(level: str, message: str, *, key: str = "", params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {
            "event": "log",
            "level": level,
            "message": sanitize_secret_text(message),
        }
        if key:
            payload["i18n_key"] = key
            payload["i18n_params"] = {k: _sanitize_param(v) for k, v in (params or {}).items()}
        emit(payload)

    # 监听来自主界面的暂停/取消指令
    def _stdin_listener() -> None:
        while not stop_event.is_set():
            try:
                raw_line = sys.stdin.readline()
            except Exception:
                break
            if not raw_line:
                break
            cleaned = raw_line.strip()
            if not cleaned:
                continue
            try:
                cmd_obj = json.loads(cleaned)
            except Exception:
                continue
            cmd = str(cmd_obj.get("cmd") or "").lower()
            if cmd in {"pause", "cancel"}:
                stop_mode_box["mode"] = "paused" if cmd == "pause" else "cancelled"
                stop_event.set()
                try:
                    abort_xet_session()
                except Exception:
                    pass
                try:
                    from huggingface_hub.utils._http import close_session

                    close_session()
                except Exception:
                    pass
                break

    listener_thread = threading.Thread(target=_stdin_listener, name="hf-worker-stdin", daemon=True)
    listener_thread.start()

    total_files = len(entries)
    total_bytes = sum(max(0, e.size) for e in entries)
    started_at = time.monotonic()

    # 单文件实时进度状态表
    file_states: dict[str, dict[str, Any]] = {}
    for e in entries:
        init_done = e.size if e.local_status == "verified" else (e.downloaded_bytes if e.local_status == "resumable" else 0)
        file_states[e.path] = {
            "status": "pending",
            "done": init_done,
            "transfer": 0,
            "total": max(0, e.size),
        }

    net_bytes_counter = {"total": 0}
    failed_files: dict[str, str] = {}
    failed_meta: dict[str, dict[str, Any]] = {}
    completed_paths: set[str] = set()

    local_display = normalize_display_path(local_dir)
    cache_display = normalize_display_path(cache_root)
    emit(
        {
            "event": "started",
            "total_files": total_files,
            "total_bytes": total_bytes,
            "xet_cache_dir": normalize_display_path(xet_cache),
        }
    )
    emit_log(
        "info",
        t("worker.target_dir", path=local_display, cache=cache_display),
        key="worker.target_dir",
        params={"path": local_display, "cache": cache_display},
    )
    emit_log(
        "info",
        t("worker.engine", endpoint=endpoint, proxy=proxy_mode, xet=xet_mode, workers=max_workers),
        key="worker.engine",
        params={"endpoint": endpoint, "proxy": proxy_mode, "xet": xet_mode, "workers": max_workers},
    )

    # 预先跳过本地已完整且元数据校验通过的文件
    pending_entries: list[RepoFileEntry] = []
    for entry in entries:
        if entry.local_status == "verified":
            completed_paths.add(entry.path)
            with state_lock:
                file_states[entry.path]["status"] = "skipped"
                file_states[entry.path]["done"] = entry.size
            emit(
                {
                    "event": "file_state",
                    "path": entry.path,
                    "status": "skipped",
                    "downloaded_bytes": entry.size,
                    "total_bytes": entry.size,
                    "message": "",
                }
            )
            emit_log("info", t("worker.skip_complete", path=entry.path), key="worker.skip_complete", params={"path": entry.path})
        else:
            pending_entries.append(entry)

    # 独立进度聚合定时器线程：按 150ms 间隔平滑计算 EMA 网速与 ETA
    progress_stop = threading.Event()

    def _progress_reporter() -> None:
        ema_speed = 0.0
        last_time = time.monotonic()
        last_net_bytes = 0
        while not progress_stop.wait(0.15):
            now = time.monotonic()
            dt = max(0.05, now - last_time)
            with state_lock:
                cur_net = net_bytes_counter["total"]
                delta_net = max(0, cur_net - last_net_bytes)
                last_net_bytes = cur_net
                last_time = now

                inst_speed = delta_net / dt
                alpha = 1.0 - pow(2.718281828, -dt / 2.2)
                ema_speed = inst_speed if ema_speed <= 0 else (ema_speed * (1.0 - alpha) + inst_speed * alpha)

                agg_done = 0
                active_list: list[dict[str, Any]] = []
                for path_key, st in file_states.items():
                    file_done = st["done"]
                    if st["status"] == "downloading" and file_done < st["transfer"]:
                        # Xet 下载写盘前先显示已收到的网络缓冲字节，防止进度条长时间停在 0%
                        file_done = min(st["total"], st["transfer"])
                    agg_done += min(st["total"], max(0, file_done)) if st["total"] > 0 else max(0, file_done)
                    if st["status"] in {"downloading", "retrying"}:
                        active_list.append(
                            {
                                "path": path_key,
                                "done": file_done,
                                "total": st["total"],
                            }
                        )

                done_count = len(completed_paths)

            remaining_bytes = max(0, total_bytes - agg_done)
            eta_seconds = (remaining_bytes / ema_speed) if ema_speed > 1024 else None
            emit(
                {
                    "event": "progress",
                    "completed_files": done_count,
                    "total_files": total_files,
                    "downloaded_bytes": min(total_bytes, agg_done),
                    "total_bytes": total_bytes,
                    "speed_bps": ema_speed,
                    "eta_seconds": eta_seconds,
                    "active_files": active_list,
                }
            )

    reporter_thread = threading.Thread(target=_progress_reporter, name="hf-worker-progress", daemon=True)
    reporter_thread.start()

    def _make_tqdm_class(entry_path: str, entry_size: int):
        """为单个文件创建自定义 tqdm 代理类，绝不向 stdout 打印控制台字符。"""

        class _FileProgressTqdm:
            def __init__(self, *args, **kwargs):
                total = kwargs.get("total")
                initial = kwargs.get("initial") or 0
                self.total = int(total) if total is not None else entry_size
                self.n = int(initial)
                self._used_transfer = False
                with state_lock:
                    st = file_states[entry_path]
                    st["total"] = max(st["total"], self.total)
                    if self.n > st["done"]:
                        st["done"] = self.n

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_val, exc_tb):
                self.close()

            def update(self, n: int | float | None = 1) -> None:
                if stop_event.is_set():
                    raise _WorkerStoppedError("stopped by user")
                inc = int(n or 0)
                if inc == 0:
                    return
                self.n = max(0, self.n + inc)
                with state_lock:
                    st = file_states[entry_path]
                    st["done"] = self.n
                    if not self._used_transfer and inc > 0:
                        net_bytes_counter["total"] += inc

            def update_transfer(self, n: int | float | None = 1) -> None:
                if stop_event.is_set():
                    raise _WorkerStoppedError("stopped by user")
                self._used_transfer = True
                inc = int(n or 0)
                if inc == 0:
                    return
                with state_lock:
                    st = file_states[entry_path]
                    st["transfer"] = max(0, st["transfer"] + inc)
                    if inc > 0:
                        net_bytes_counter["total"] += inc

            def set_postfix_str(self, postfix: str = "", refresh: bool = False) -> None:
                pass

            def set_transfer_postfix_str(self, postfix: str = "", refresh: bool = False) -> None:
                pass

            def set_description(self, desc: str = "", refresh: bool = False) -> None:
                pass

            def refresh(self) -> None:
                pass

            def close(self) -> None:
                pass

        return _FileProgressTqdm

    def _switch_route_if_possible(advice_code: str, failed_endpoint: str) -> bool:
        """返回 True 表示已（由本线程或其它线程）换到备用线路，调用方应立即重试当前文件。"""
        with fallback_lock:
            if route_box["endpoint"] != failed_endpoint:
                return True  # 其它线程已经换过线
            fallback: Route | None = route_box["fallback"]
            if fallback is None or not should_switch_route(advice_code, route_box["kind"]):
                return False
            route_box.update(endpoint=fallback.endpoint, kind=fallback.kind, fallback=None)
            _apply_proxy_env(fallback.proxy_mode, fallback.proxy_url, job["_system_proxies"])
            configure_hf_http_client(proxy_mode=fallback.proxy_mode, proxy_url=fallback.proxy_url)
            if fallback.xet_mode == "disabled":
                hf_constants.HF_HUB_DISABLE_XET = True
                os.environ["HF_HUB_DISABLE_XET"] = "1"
        emit({"event": "route_switched", "kind": fallback.kind, "endpoint": fallback.endpoint})
        emit_log(
            "warn",
            t("worker.route_switched", route=t(f"route.name.{fallback.kind}"), endpoint=fallback.endpoint),
            key="worker.route_switched",
            params={"route_kind": fallback.kind, "endpoint": fallback.endpoint},
        )
        return True

    def _download_single(entry: RepoFileEntry) -> None:
        if stop_event.is_set():
            return

        with state_lock:
            file_states[entry.path]["status"] = "downloading"
        emit(
            {
                "event": "file_state",
                "path": entry.path,
                "status": "downloading",
                "downloaded_bytes": file_states[entry.path]["done"],
                "total_bytes": entry.size,
                "message": "",
            }
        )

        retry_attempt = 0
        last_advice_msg = ""
        while True:
            if stop_event.is_set():
                return
            used_http_now = bool(hf_constants.HF_HUB_DISABLE_XET)
            current_endpoint = route_box["endpoint"]
            try:
                tqdm_cls = _make_tqdm_class(entry.path, entry.size)
                if repo_type == "bucket":
                    _bucket_downloader(current_endpoint).download(
                        entry, tqdm_cls, use_xet=not hf_constants.HF_HUB_DISABLE_XET
                    )
                else:
                    hf_hub_download(
                        repo_id=repo_id,
                        filename=entry.path,
                        repo_type=repo_type,
                        revision=commit_hash,
                        endpoint=current_endpoint,
                        local_dir=str(local_dir),
                        cache_dir=str(hub_cache),
                        token=token or None,
                        tqdm_class=tqdm_cls,  # type: ignore[arg-type]
                    )
                with state_lock:
                    file_states[entry.path]["status"] = "completed"
                    file_states[entry.path]["done"] = entry.size
                    completed_paths.add(entry.path)
                emit(
                    {
                        "event": "file_state",
                        "path": entry.path,
                        "status": "completed",
                        "downloaded_bytes": entry.size,
                        "total_bytes": entry.size,
                        "message": "",
                    }
                )
                emit_log("success", t("worker.file_done", path=entry.path), key="worker.file_done", params={"path": entry.path})
                return
            except BaseException as exc:
                if stop_event.is_set() or isinstance(exc, (_WorkerStoppedError, KeyboardInterrupt)):
                    return

                advice = diagnose_exception(
                    exc, endpoint=current_endpoint, has_token=bool(token), xet_active=not used_http_now
                )
                last_advice_msg = t("common.title_hint", title=advice.short_title, hint=advice.friendly_hint)

                # 自动模式下遇 Xet 通道受阻（含中间件/连接异常），线程安全切回标准 HTTP 断点续传
                if xet_mode == "auto" and entry.is_xet and not used_http_now and _is_xet_channel_error(exc, advice.code):
                    switched_now = False
                    with fallback_lock:
                        if not xet_fallback_box["active"]:
                            xet_fallback_box["active"] = True
                            hf_constants.HF_HUB_DISABLE_XET = True
                            os.environ["HF_HUB_DISABLE_XET"] = "1"
                            switched_now = True
                    if switched_now:
                        emit_log("warn", t("worker.xet_fallback", path=entry.path), key="worker.xet_fallback", params={"path": entry.path})
                    continue

                # 「自动」线路：主线路网络类故障时整个进程换到备用线路，断点续传接着下
                if _switch_route_if_possible(advice.code, current_endpoint):
                    continue

                if "client has been closed" in str(exc).lower():
                    try:
                        from huggingface_hub.utils._http import close_session

                        close_session()
                    except Exception:
                        pass

                retry_attempt += 1
                if not advice.retryable or retry_attempt > max_retries:
                    with state_lock:
                        file_states[entry.path]["status"] = "failed"
                        failed_files[entry.path] = last_advice_msg
                        failed_meta[entry.path] = {
                            "title_key": advice.title_key,
                            "hint_key": advice.hint_key,
                            "fmt": dict(advice.fmt_kwargs),
                        }
                    emit(
                        {
                            "event": "file_state",
                            "path": entry.path,
                            "status": "failed",
                            "downloaded_bytes": file_states[entry.path]["done"],
                            "total_bytes": entry.size,
                            "message": advice.short_title,
                        }
                    )
                    emit_log(
                        "error",
                        t("worker.file_failed", path=entry.path, reason=last_advice_msg, detail=advice.raw_detail),
                        key="worker.file_failed",
                        params={
                            "path": entry.path,
                            "advice_title_key": advice.title_key,
                            "advice_hint_key": advice.hint_key,
                            "advice_fmt": dict(advice.fmt_kwargs),
                            "detail": advice.raw_detail,
                        },
                    )
                    return

                delay_s = min(10.0, 1.5 * (2 ** (retry_attempt - 1)))
                with state_lock:
                    file_states[entry.path]["status"] = "retrying"
                emit(
                    {
                        "event": "file_state",
                        "path": entry.path,
                        "status": "retrying",
                        "downloaded_bytes": file_states[entry.path]["done"],
                        "total_bytes": entry.size,
                        "message": t("worker.retrying_short", attempt=retry_attempt, max=max_retries),
                    }
                )
                emit_log(
                    "warn",
                    t("worker.retrying", path=entry.path, reason=advice.short_title, delay=f"{delay_s:.1f}", attempt=retry_attempt),
                    key="worker.retrying",
                    params={
                        "path": entry.path,
                        "advice_title_key": advice.title_key,
                        "advice_fmt": dict(advice.fmt_kwargs),
                        "delay": f"{delay_s:.1f}",
                        "attempt": retry_attempt,
                    },
                )
                if stop_event.wait(delay_s):
                    return

    if pending_entries and not stop_event.is_set():
        work_queue: queue.Queue[RepoFileEntry] = queue.Queue()
        for entry in pending_entries:
            work_queue.put(entry)

        def _worker_loop() -> None:
            while not stop_event.is_set():
                try:
                    item = work_queue.get_nowait()
                except queue.Empty:
                    return
                try:
                    _download_single(item)
                except Exception as exc:
                    if not stop_event.is_set():
                        emit_log(
                            "error",
                            t("worker.thread_error", error=exc),
                            key="worker.thread_error",
                            params={"error": str(exc)},
                        )
                finally:
                    work_queue.task_done()

        worker_count = min(max_workers, len(pending_entries))
        worker_threads: list[threading.Thread] = []
        for idx in range(worker_count):
            th = threading.Thread(target=_worker_loop, name=f"hf-dl-{idx}", daemon=True)
            th.start()
            worker_threads.append(th)

        while any(th.is_alive() for th in worker_threads):
            if stop_event.wait(0.1):
                join_deadline = time.monotonic() + 0.6
                for th in worker_threads:
                    remaining = max(0.0, join_deadline - time.monotonic())
                    th.join(timeout=remaining)
                break

    progress_stop.set()
    reporter_thread.join(timeout=0.5)

    with state_lock:
        final_done = sum(
            min(st["total"], max(0, st["done"])) if st["total"] > 0 else max(0, st["done"])
            for st in file_states.values()
        )
        done_count = len(completed_paths)

    if stop_event.is_set():
        outcome = stop_mode_box["mode"] or "paused"
    elif failed_files:
        outcome = "partial_failed"
    else:
        outcome = "completed"
        # 全部完成时清理临时 xet staging 文件夹，保留校验 metadata 供下次秒跳
        staging_dir = xet_cache / "staging"
        if staging_dir.is_dir():
            try:
                for p in sorted(staging_dir.rglob("*"), reverse=True):
                    if p.is_dir():
                        p.rmdir()
            except OSError:
                pass

    emit(
        {
            "event": "progress",
            "completed_files": done_count,
            "total_files": total_files,
            "downloaded_bytes": min(total_bytes, final_done),
            "total_bytes": total_bytes,
            "speed_bps": 0.0,
            "eta_seconds": 0.0 if outcome == "completed" else None,
            "active_files": [],
        }
    )
    emit(
        {
            "event": "finished",
            "outcome": outcome,
            "completed_files": done_count,
            "total_files": total_files,
            "failed_files": [{"path": k, "reason": v, **(failed_meta.get(k) or {})} for k, v in failed_files.items()],
            "elapsed_seconds": round(time.monotonic() - started_at, 2),
        }
    )
    sys.stdout.flush()
    sys.stderr.flush()
    if stop_event.is_set():
        # 用户暂停/取消时跳过阻塞的 FFI 线程清理，立即关闭管道退出子进程
        os._exit(0)
    return 0


def main(argv: list[str] | None = None) -> int:
    """子进程入口：强制 UTF-8 行缓冲输出并解析任务描述文件。"""
    if os.name != "nt" and hasattr(os, "setpgrp"):
        try:
            os.setpgrp()
        except OSError:
            pass
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)

    parser = argparse.ArgumentParser(description="HuggingFaceDownloader Worker")
    parser.add_argument("--worker-mode", action="store_true", help="marks the worker child process in the frozen EXE")
    parser.add_argument("--job-file", required=True, help="path of the JSON job file")
    args = parser.parse_args(argv)

    job_path = Path(args.job_file)
    job = json.loads(job_path.read_text(encoding="utf-8"))
    token = os.environ.pop("HF_DOWNLOADER_JOB_TOKEN", "")
    return run_job(job, token=token)


if __name__ == "__main__":
    raise SystemExit(main())
