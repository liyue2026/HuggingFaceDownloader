"""异步仓库解析线程与 QProcess 下载子进程控制器。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Callable

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QRunnable, QTimer, Signal

from hf_downloader.core.disk_guard import get_project_root
from hf_downloader.core.error_advisor import diagnose_exception
from hf_downloader.core.i18n import current_language, t
from hf_downloader.core.models import RepoFileEntry, RepoSnapshot
from hf_downloader.core.namespace_catalog import list_namespace_repos
from hf_downloader.core.network_route import Route, call_with_fallback, probe_routes
from hf_downloader.core.platform_compat import get_runtime_dir, terminate_process_tree
from hf_downloader.core.repo_parser import fetch_repo_snapshot, test_hub_connection


def _safe_emit(signal_obj: Any, *args: Any) -> None:
    """安全发射 Qt 信号：窗口先于后台任务退出时不抛 Signal source deleted 异常。"""
    try:
        signal_obj.emit(*args)
    except RuntimeError:
        pass


def _diagnose_code(token: str) -> Callable[[BaseException, Route], str]:
    def _diagnose(exc: BaseException, route: Route) -> str:
        return diagnose_exception(exc, endpoint=route.endpoint, has_token=bool(token)).code

    return _diagnose


class RepoFetchSignals(QObject):
    """仓库解析结果信号。"""

    succeeded = Signal(int, object, object)  # request_id, RepoSnapshot, 实际成功的 Route
    failed = Signal(int, object)  # request_id, ErrorAdvice


class RepoFetchWorker(QRunnable):
    """后台线程拉取分支列表与递归目录树（主线路失败时按规则换备用线路），绝不阻塞 UI 主线程。"""

    def __init__(
        self,
        request_id: int,
        *,
        repo_id: str,
        repo_type: str,
        revision: str,
        routes: tuple[Route, Route | None],
        token: str,
        local_dir: Path | None,
        include_refs: bool = True,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.repo_id = repo_id
        self.repo_type = repo_type
        self.revision = revision
        self.routes = routes
        self.token = token
        self.local_dir = local_dir
        self.include_refs = include_refs
        self.signals = RepoFetchSignals()

    def _fetch(self, route: Route) -> RepoSnapshot:
        return fetch_repo_snapshot(
            repo_id=self.repo_id,
            repo_type=self.repo_type,
            revision=self.revision,
            endpoint=route.endpoint,
            token=self.token,
            proxy_mode=route.proxy_mode,
            proxy_url=route.proxy_url,
            local_dir=self.local_dir,
            include_refs=self.include_refs,
        )

    def run(self) -> None:
        primary, fallback = self.routes
        try:
            snap, used = call_with_fallback(self._fetch, primary, fallback, _diagnose_code(self.token))
            _safe_emit(self.signals.succeeded, self.request_id, snap, used)
        except BaseException as exc:
            advice = diagnose_exception(exc, endpoint=primary.endpoint, has_token=bool(self.token))
            _safe_emit(self.signals.failed, self.request_id, advice)


class NamespaceListSignals(QObject):
    """作者/组织整号列举结果信号。"""

    succeeded = Signal(int, object, object)  # request_id, list[NamespaceRepo], 实际成功的 Route
    failed = Signal(int, object)  # request_id, ErrorAdvice


class NamespaceListWorker(QRunnable):
    """后台列举某作者名下全部模型、数据集、Space 与 Bucket。"""

    def __init__(self, request_id: int, *, namespace: str, routes: tuple[Route, Route | None], token: str) -> None:
        super().__init__()
        self.request_id = request_id
        self.namespace = namespace
        self.routes = routes
        self.token = token
        self.signals = NamespaceListSignals()

    def _list(self, route: Route) -> list:
        return list_namespace_repos(
            self.namespace,
            endpoint=route.endpoint,
            token=self.token,
            proxy_mode=route.proxy_mode,
            proxy_url=route.proxy_url,
        )

    def run(self) -> None:
        primary, fallback = self.routes
        try:
            repos, used = call_with_fallback(self._list, primary, fallback, _diagnose_code(self.token))
            _safe_emit(self.signals.succeeded, self.request_id, repos, used)
        except BaseException as exc:
            advice = diagnose_exception(exc, endpoint=primary.endpoint, has_token=bool(self.token))
            _safe_emit(self.signals.failed, self.request_id, advice)


class ConnectionTestSignals(QObject):
    """网络与 Token 校验信号。"""

    done = Signal(bool, str)


class ConnectionTestWorker(QRunnable):
    """设置窗口的后台连通性探测任务（测试主线路，自动模式下主线路不通再试备用线路）。"""

    def __init__(self, routes: tuple[Route, Route | None], token: str) -> None:
        super().__init__()
        self.routes = routes
        self.token = token
        self.signals = ConnectionTestSignals()

    def _test(self, route: Route) -> str:
        _, message = test_hub_connection(
            endpoint=route.endpoint, token=self.token, proxy_mode=route.proxy_mode, proxy_url=route.proxy_url
        )
        return message

    def run(self) -> None:
        primary, fallback = self.routes
        try:
            message, used = call_with_fallback(self._test, primary, fallback, _diagnose_code(self.token))
            _safe_emit(self.signals.done, True, f"{t('route.name.' + used.kind)} · {message}")
        except BaseException as exc:
            advice = diagnose_exception(exc, endpoint=primary.endpoint, has_token=bool(self.token))
            _safe_emit(self.signals.done, False, t("common.title_hint", title=advice.short_title, hint=advice.friendly_hint))


class RouteProbeSignals(QObject):
    """自动线路探测信号。"""

    done = Signal(int, object)  # probe_id, RouteProbeResult


class RouteProbeWorker(QRunnable):
    """后台并行探测官方源（按代理设置）与中国大陆镜像（直连）的可用性。"""

    def __init__(self, probe_id: int, proxy_mode: str, proxy_url: str, token: str = "") -> None:
        super().__init__()
        self.probe_id = probe_id
        self.proxy_mode = proxy_mode
        self.proxy_url = proxy_url
        self.token = token
        self.signals = RouteProbeSignals()

    def run(self) -> None:
        result = probe_routes(self.proxy_mode, self.proxy_url, token=self.token)
        _safe_emit(self.signals.done, self.probe_id, result)


def _build_worker_log_message(evt: dict[str, Any]) -> str | Callable[[], str]:
    """根据子进程带出的结构化 i18n 键构造可随界面语言热切换的日志渲染函数。"""
    key = str(evt.get("i18n_key") or "")
    raw_msg = str(evt.get("message") or "")
    raw_params = evt.get("i18n_params")
    if not key or not isinstance(raw_params, dict):
        return raw_msg
    params = dict(raw_params)

    def _render(k: str = key, p: dict[str, Any] = params, fallback: str = raw_msg) -> str:
        fmt = dict(p)
        if "route_kind" in fmt:
            fmt["route"] = t(f"route.name.{fmt.pop('route_kind')}")
        if "advice_title_key" in fmt:
            title_key = str(fmt.pop("advice_title_key") or "")
            hint_key = str(fmt.pop("advice_hint_key", "") or "")
            advice_fmt = fmt.pop("advice_fmt", None)
            adv_kwargs = dict(advice_fmt) if isinstance(advice_fmt, dict) else {}
            short_title = t(title_key, **adv_kwargs) if title_key else ""
            if hint_key:
                friendly_hint = t(hint_key, **adv_kwargs)
                fmt["reason"] = t("common.title_hint", title=short_title, hint=friendly_hint)
            else:
                fmt["reason"] = short_title
        try:
            return t(k, **fmt)
        except Exception:
            return fallback

    return _render


class DownloadProcessController(QObject):
    """通过 QProcess 启停独立下载子进程，实现秒级暂停/取消与 JSONL 进度接收。"""

    started_sig = Signal(dict)
    file_state_sig = Signal(dict)
    progress_sig = Signal(dict)
    log_sig = Signal(str, object)  # level, str | Callable[[], str]
    route_switched_sig = Signal(str)  # 子进程换到的备用线路类型
    finished_sig = Signal(dict)  # {"outcome": ..., "failed_files": ..., ...}

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._stdout_buffer = bytearray()
        self._stderr_lines: list[str] = []
        self._stop_intent = ""  # "" | "paused" | "cancelled"
        self._job_file_path: Path | None = None
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._force_kill_tree)
        self._finished_emitted = False
        self._pending_finished_evt: dict[str, Any] | None = None

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.NotRunning

    def start_download(
        self,
        *,
        repo_id: str,
        repo_type: str,
        revision: str,
        commit_hash: str,
        local_dir: Path,
        routes: tuple[Route, Route | None],
        token: str,
        max_workers: int,
        max_retries: int,
        files: list[RepoFileEntry],
    ) -> None:
        """写入非敏感任务清单并拉起独立下载子进程（Token 仅通过进程环境传入，不写盘）。"""
        if self.is_running:
            return

        self._stdout_buffer.clear()
        self._stderr_lines.clear()
        self._stop_intent = ""
        self._finished_emitted = False
        self._pending_finished_evt = None
        primary, fallback = routes

        job_payload: dict[str, Any] = {
            "repo_id": repo_id,
            "repo_type": repo_type,
            "revision": revision,
            "commit_hash": commit_hash,
            "local_dir": str(local_dir),
            "language": current_language(),
            "route_kind": primary.kind,
            "endpoint": primary.endpoint,
            "proxy_mode": primary.proxy_mode,
            "proxy_url": primary.proxy_url,
            "xet_mode": primary.xet_mode,
            "fallback_route": fallback.to_dict() if fallback is not None else None,
            "max_workers": max_workers,
            "max_retries": max_retries,
            "files": [
                {
                    "path": f.path,
                    "size": f.size,
                    "blob_id": f.blob_id,
                    "lfs_sha256": f.lfs_sha256,
                    "xet_hash": f.xet_hash,
                }
                for f in files
            ],
        }

        runtime_dir = get_runtime_dir()
        runtime_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(runtime_dir),
            prefix="runtime_job_",
            suffix=".json",
            delete=False,
        ) as handle:
            json.dump(job_payload, handle, ensure_ascii=False, indent=2)
            self._job_file_path = Path(handle.name)

        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        if token.strip():
            env.insert("HF_DOWNLOADER_JOB_TOKEN", token.strip())
        else:
            env.remove("HF_DOWNLOADER_JOB_TOKEN")

        if getattr(sys, "frozen", False):
            program = sys.executable
            args = ["--worker-mode", "--job-file", str(self._job_file_path)]
        else:
            src_dir = str(get_project_root() / "src")
            existing_pp = env.value("PYTHONPATH", "")
            env.insert("PYTHONPATH", f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else src_dir)
            program = sys.executable
            args = ["-m", "hf_downloader.core.download_worker", "--job-file", str(self._job_file_path)]

        proc.setProcessEnvironment(env)
        proc.readyReadStandardOutput.connect(self._on_stdout_ready)
        proc.readyReadStandardError.connect(self._on_stderr_ready)
        proc.finished.connect(self._on_process_finished)
        proc.errorOccurred.connect(self._on_process_error)

        self._process = proc
        proc.start(program, args)

    def pause(self) -> None:
        self._send_stop_command("paused")

    def cancel(self) -> None:
        self._send_stop_command("cancelled")

    def _send_stop_command(self, intent: str) -> None:
        if not self.is_running or self._process is None:
            return
        self._stop_intent = intent
        cmd = "pause" if intent == "paused" else "cancel"
        if self._process.state() == QProcess.Starting:
            self._process.waitForStarted(500)
        if self._process is not None and self._process.state() == QProcess.Running:
            try:
                payload = (json.dumps({"cmd": cmd}) + "\n").encode("utf-8")
                self._process.write(payload)
                self._process.waitForBytesWritten(200)
                self._process.closeWriteChannel()
            except Exception:
                pass
        self._kill_timer.start(1800)

    def _force_kill_tree(self) -> None:
        if not self.is_running or self._process is None:
            return
        pid = int(self._process.processId() or 0)
        if pid > 0:
            terminate_process_tree(pid)
        if self.is_running and self._process is not None:
            self._process.kill()

    def _on_stdout_ready(self) -> None:
        if self._process is None:
            return
        self._stdout_buffer.extend(bytes(self._process.readAllStandardOutput()))
        while b"\n" in self._stdout_buffer:
            idx = self._stdout_buffer.index(b"\n")
            raw_line = bytes(self._stdout_buffer[:idx])
            del self._stdout_buffer[: idx + 1]
            text = raw_line.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            try:
                evt = json.loads(text)
            except ValueError:
                self.log_sig.emit("info", text)
                continue
            self._dispatch_event(evt)

    def _on_stderr_ready(self) -> None:
        if self._process is None:
            return
        text = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if text:
            for line in text.splitlines():
                cleaned = line.strip()
                if cleaned:
                    self._stderr_lines.append(cleaned)
                    if len(self._stderr_lines) > 30:
                        self._stderr_lines.pop(0)

    def _dispatch_event(self, evt: dict[str, Any]) -> None:
        kind = evt.get("event")
        if kind == "started":
            self.started_sig.emit(evt)
        elif kind == "file_state":
            self.file_state_sig.emit(evt)
        elif kind == "progress":
            self.progress_sig.emit(evt)
        elif kind == "route_switched":
            self.route_switched_sig.emit(str(evt.get("kind") or ""))
        elif kind == "log":
            self.log_sig.emit(str(evt.get("level") or "info"), _build_worker_log_message(evt))
        elif kind == "finished":
            # 延后到 _on_process_finished 将 self._process 置空后再通知界面，避免界面误判 is_running 仍为 True
            self._pending_finished_evt = evt
            if not self._kill_timer.isActive():
                self._kill_timer.start(2500)

    def _on_process_error(self, err: QProcess.ProcessError) -> None:
        self.log_sig.emit("error", lambda e=err: t("dl.process_error", error=e))
        if not self._finished_emitted and (
            err == QProcess.FailedToStart or self._process is None or self._process.state() == QProcess.NotRunning
        ):
            self._kill_timer.stop()
            self._cleanup_job_file()
            self._pending_finished_evt = None
            self._finished_emitted = True
            self._process = None
            self.finished_sig.emit(
                {
                    "outcome": "crashed",
                    "failed_files": [],
                    "detail": str(err),
                }
            )

    def _on_process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._kill_timer.stop()
        self._on_stdout_ready()
        self._cleanup_job_file()

        pending = self._pending_finished_evt
        self._pending_finished_evt = None
        stop_intent = self._stop_intent
        stderr_tail = " | ".join(self._stderr_lines[-3:]) if self._stderr_lines else f"exit code {exit_code}"
        self._process = None

        if self._finished_emitted:
            return
        self._finished_emitted = True

        if pending is not None:
            self.finished_sig.emit(pending)
        elif stop_intent in {"paused", "cancelled"}:
            self.finished_sig.emit({"outcome": stop_intent, "failed_files": []})
        else:
            self.log_sig.emit("error", lambda d=stderr_tail: t("dl.process_crashed", detail=d))
            self.finished_sig.emit({"outcome": "crashed", "failed_files": [], "detail": stderr_tail})

    def _cleanup_job_file(self) -> None:
        if self._job_file_path is not None:
            try:
                self._job_file_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._job_file_path = None

    def shutdown_synchronously(self) -> None:
        """程序退出时确保下载子进程被干净关闭，避免残留孤儿进程锁定磁盘文件。"""
        if not self.is_running or self._process is None:
            self._cleanup_job_file()
            return
        self._stop_intent = "paused"
        try:
            self._process.write(b'{"cmd":"pause"}\n')
            self._process.closeWriteChannel()
        except Exception:
            pass
        if not self._process.waitForFinished(1500):
            self._force_kill_tree()
            self._process.waitForFinished(1000)
        self._cleanup_job_file()
