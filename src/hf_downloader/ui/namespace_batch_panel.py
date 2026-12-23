"""作者 / 组织主页整号批量下载页：列举全部模型、数据集、Space、Bucket → 勾选 → 逐个排队下载。

设计要点：
- 这是主窗口里的一个页面（不再弹独立窗口），与单仓库页共用保存目录、线路设置和日志，
  新用户不会再分不清该在哪个窗口配置。落盘结构：<保存目录>/<作者>/<models|datasets|spaces|buckets>/<仓库名>。
- 页面自带一个 DownloadProcessController，队列里的仓库一个接一个交给独立下载子进程，
  沿用单仓库下载的全部能力（线路自动切换、Xet / HTTP 回退、缓存隔离、已完整文件秒跳、断点续传）。
- 列举接口不给模型/数据集体积，列举后以 4 并发在后台逐个解析文件树，体积逐行回填。
  大作者（近百个仓库）会触发 HF 的 429 限速：此时整体暂停统计，按接口给出的重置秒数等待后自动重试。
- 暂停 / 继续只作用于当前仓库，队列保留；取消则终止整个队列（已下完的文件保留）。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, QThreadPool, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hf_downloader.core.disk_guard import evaluate_disk_space
from hf_downloader.core.i18n import t
from hf_downloader.core.models import ErrorAdvice, NamespaceRepo, RepoFileEntry, RepoSnapshot
from hf_downloader.core.namespace_catalog import author_dir, batch_local_dir
from hf_downloader.core.network_route import Route
from hf_downloader.core.platform_compat import normalize_display_path
from hf_downloader.core.repo_parser import inspect_local_files
from hf_downloader.core.selection_rules import FILTER_PRESETS, format_bytes, matches_filter
from hf_downloader.core.settings_store import BATCH_TYPES
from hf_downloader.ui.app_context import AppContext
from hf_downloader.ui.theme import ask_styled_choice, load_ui_icon, show_styled_info
from hf_downloader.ui.widgets import ElidedLabel, EmptyState, open_folder, set_status_style
from hf_downloader.ui.worker_controller import DownloadProcessController, NamespaceListWorker, RepoFetchWorker

_SCAN_CONCURRENCY = 4
_SCAN_MAX_ATTEMPTS = 4
_COL_NAME, _COL_TYPE, _COL_FILES, _COL_SIZE, _COL_UPDATED, _COL_STATUS = range(6)
EXAMPLE_AUTHOR = "openai-community"


class _RepoItem(QTreeWidgetItem):
    """大小列按字节数排序，其余列按文本排序。"""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        column = tree.sortColumn() if tree is not None else 0
        if column == _COL_SIZE:
            return int(self.data(_COL_SIZE, Qt.UserRole) or -1) < int(other.data(_COL_SIZE, Qt.UserRole) or -1)
        return self.text(column).lower() < other.text(column).lower()


class NamespaceBatchPanel(QWidget):
    """某个作者/组织名下全部仓库的勾选与顺序批量下载页。``controls`` 是放在主窗口底部的下载控制卡片。"""

    example_requested = Signal(str)
    busy_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._settings = ctx.settings
        self._log = ctx.log
        self._pool = QThreadPool.globalInstance()

        self._namespace = ""
        self._list_request_id = 0
        self._repos: dict[str, NamespaceRepo] = {}
        self._items: dict[str, QTreeWidgetItem] = {}
        self._snapshots: dict[str, RepoSnapshot] = {}
        self._scan_queue: list[str] = []
        self._scan_inflight: dict[int, str] = {}
        self._scan_seq = 0
        self._scan_attempts: dict[str, int] = {}
        self._scan_resume_timer = QTimer(self)
        self._scan_resume_timer.setSingleShot(True)
        self._scan_resume_timer.timeout.connect(self._pump_scan)

        self._queue: list[str] = []
        self._queue_total = 0
        self._queue_done = 0
        self._current_key = ""
        self._waiting_snapshot_key = ""
        self._state = "idle"  # "idle" | "running" | "paused"
        self._stopping = False

        self._controller = DownloadProcessController(self)
        self._controller.progress_sig.connect(self._on_dl_progress)
        self._controller.log_sig.connect(self._log.append_log)
        self._controller.route_switched_sig.connect(self._on_route_switched)
        self._controller.finished_sig.connect(self._on_dl_finished)

        # 构造期间样式表会触发列宽 / 下拉框信号，恢复完成前不得把半成品控件状态写回设置
        self._restored = False
        self._build_ui()
        self._build_controls()
        self._restore_state()
        self._restored = True

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        filter_card = QFrame()
        filter_card.setObjectName("CardPanel")
        fvbox = QVBoxLayout(filter_card)
        fvbox.setContentsMargins(10, 8, 10, 8)
        fvbox.setSpacing(6)

        head = QHBoxLayout()
        self._summary_label = QLabel(t("batch.summary_none"))
        self._summary_label.setWordWrap(True)
        head.addWidget(self._summary_label, 1)
        self._reload_btn = QPushButton(t("batch.reload"))
        self._reload_btn.setIcon(load_ui_icon("btn_retry.svg"))
        self._reload_btn.setIconSize(QSize(15, 15))
        self._reload_btn.setToolTip(t("batch.reload_tip"))
        self._reload_btn.clicked.connect(lambda: self.load_namespace(self._namespace, force=True))
        head.addWidget(self._reload_btn)
        fvbox.addLayout(head)

        frow = QHBoxLayout()
        frow.setSpacing(8)
        self._type_checks: dict[str, QCheckBox] = {}
        for repo_type in BATCH_TYPES:
            chk = QCheckBox(t(f"type.{repo_type}"))
            chk.toggled.connect(self._on_filters_changed)
            self._type_checks[repo_type] = chk
            frow.addWidget(chk)
        self._keyword_edit = QLineEdit()
        self._keyword_edit.setClearButtonEnabled(True)
        self._keyword_edit.setPlaceholderText(t("batch.keyword_placeholder"))
        self._keyword_edit.textChanged.connect(self._on_filters_changed)
        frow.addWidget(self._keyword_edit, 1)
        fvbox.addLayout(frow)

        prow = QHBoxLayout()
        prow.setSpacing(8)
        self._per_repo_label = QLabel(t("batch.per_repo"))
        prow.addWidget(self._per_repo_label)
        self._preset_combo = QComboBox()
        for key in FILTER_PRESETS:
            self._preset_combo.addItem(t(f"preset.{key}"), key)
        self._preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        prow.addWidget(self._preset_combo)
        prow.addStretch(1)
        check_vis_btn = QPushButton(t("batch.check_visible"))
        check_vis_btn.clicked.connect(lambda: self._set_visible_checked(True))
        self._check_vis_btn = check_vis_btn
        prow.addWidget(check_vis_btn)
        uncheck_vis_btn = QPushButton(t("batch.uncheck_visible"))
        uncheck_vis_btn.clicked.connect(lambda: self._set_visible_checked(False))
        self._uncheck_vis_btn = uncheck_vis_btn
        prow.addWidget(uncheck_vis_btn)
        fvbox.addLayout(prow)
        root.addWidget(filter_card)

        self._tree = QTreeWidget()
        self._tree.setRootIsDecorated(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setSortingEnabled(True)
        self._tree.setHeaderLabels(
            [t("batch.col.repo"), t("batch.col.type"), t("batch.col.files"), t("batch.col.size"), t("batch.col.updated"), t("batch.col.status")]
        )
        self._tree.header().setSectionResizeMode(QHeaderView.Interactive)
        self._tree.header().setStretchLastSection(True)
        self._tree.header().sectionResized.connect(lambda *_: self._persist())
        self._tree.itemChanged.connect(self._on_item_changed)

        self._empty = EmptyState(
            title=t("batch.empty.title"),
            steps=[t("batch.empty.step1"), t("batch.empty.step2"), t("batch.empty.step3")],
            examples=[(EXAMPLE_AUTHOR, f"https://huggingface.co/{EXAMPLE_AUTHOR}")],
            example_caption=t("empty.try_example"),
            illustration_name="mascot_batch.png",
        )
        self._empty.example_clicked.connect(self.example_requested.emit)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._empty)
        self._stack.addWidget(self._tree)
        root.addWidget(self._stack, 1)

    def _build_controls(self) -> None:
        self.controls = QFrame()
        self.controls.setObjectName("CardPanel")
        dvbox = QVBoxLayout(self.controls)
        dvbox.setContentsMargins(10, 8, 10, 8)
        dvbox.setSpacing(6)

        self._layout_label = ElidedLabel()
        self._layout_label.setObjectName("MutedLabel")
        dvbox.addWidget(self._layout_label)
        # 磁盘提示单独一行并允许换行：它是要读完的警告，长译文也不能把窗口撑宽
        self._disk_label = QLabel("")
        self._disk_label.setWordWrap(True)
        dvbox.addWidget(self._disk_label)

        self._progress = QProgressBar()
        self._progress.setRange(0, 1000)
        self._progress.setValue(0)  # 未设值时为 -1，Qt 不显示进度文字
        self._progress.setFormat(t("dl.waiting"))
        dvbox.addWidget(self._progress)

        crow = QHBoxLayout()
        crow.setSpacing(8)
        self._metrics_label = QLabel(t("batch.current_none"))
        self._metrics_label.setObjectName("MutedLabel")
        crow.addWidget(self._metrics_label, 1)
        self._start_btn = QPushButton(t("batch.start"))
        self._start_btn.setObjectName("PrimaryButton")
        self._start_btn.setIcon(load_ui_icon("btn_download.svg"))
        self._start_btn.setIconSize(QSize(16, 16))
        self._start_btn.clicked.connect(self._on_start_clicked)
        crow.addWidget(self._start_btn)
        self._pause_btn = QPushButton(t("dl.pause"))
        self._pause_btn.setIcon(load_ui_icon("btn_pause.svg"))
        self._pause_btn.setIconSize(QSize(15, 15))
        self._pause_btn.clicked.connect(self._on_pause_clicked)
        crow.addWidget(self._pause_btn)
        self._resume_btn = QPushButton(t("dl.resume"))
        self._resume_btn.setObjectName("PrimaryButton")
        self._resume_btn.setIcon(load_ui_icon("btn_download.svg"))
        self._resume_btn.setIconSize(QSize(16, 16))
        self._resume_btn.clicked.connect(self._on_resume_clicked)
        crow.addWidget(self._resume_btn)
        self._cancel_btn = QPushButton(t("batch.cancel_queue"))
        self._cancel_btn.setObjectName("DangerButton")
        self._cancel_btn.setIcon(load_ui_icon("btn_cancel.svg"))
        self._cancel_btn.setIconSize(QSize(15, 15))
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        crow.addWidget(self._cancel_btn)
        open_btn = QPushButton(t("batch.open_folder"))
        open_btn.setIcon(load_ui_icon("btn_folder.png"))
        open_btn.setIconSize(QSize(17, 17))
        open_btn.clicked.connect(lambda: open_folder(self._author_dir()))
        self._open_btn = open_btn
        crow.addWidget(open_btn)
        dvbox.addLayout(crow)

    def _restore_state(self) -> None:
        s = self._settings
        for repo_type, chk in self._type_checks.items():
            chk.blockSignals(True)
            chk.setChecked(repo_type in s.batch_type_filters)
            chk.blockSignals(False)
        self._keyword_edit.blockSignals(True)
        self._keyword_edit.setText(s.batch_keyword)
        self._keyword_edit.blockSignals(False)
        self._preset_combo.blockSignals(True)
        self._preset_combo.setCurrentIndex(max(0, self._preset_combo.findData(s.batch_file_preset)))
        self._preset_combo.blockSignals(False)
        self._tree.header().blockSignals(True)
        for col, width in enumerate(s.batch_column_widths):
            self._tree.setColumnWidth(col, width)
        self._tree.header().blockSignals(False)
        self._refresh_paths()
        self._update_buttons()

    def _persist(self) -> None:
        if not self._restored:
            return
        s = self._settings
        s.batch_type_filters = [t_ for t_, chk in self._type_checks.items() if chk.isChecked()]
        s.batch_keyword = self._keyword_edit.text()
        s.batch_file_preset = self._preset()
        if self._namespace:  # 本次没打开过批量页时保留上次的作者，不要用空值覆盖
            s.batch_namespace = self._namespace
        s.batch_column_widths = [self._tree.columnWidth(c) for c in range(self._tree.columnCount())]
        self._ctx.schedule_save()

    # ------------------------------------------------------------------ 列举
    @property
    def namespace(self) -> str:
        return self._namespace

    @property
    def is_busy(self) -> bool:
        return self._state != "idle" or self._controller.is_running

    def load_namespace(self, namespace: str, force: bool = False) -> None:
        """列举作者名下全部仓库；同一作者重复打开时保留已解析结果，除非 force。"""
        if not namespace or self.is_busy or (namespace == self._namespace and self._repos and not force):
            return
        self._namespace = namespace
        self._repos.clear()
        self._items.clear()
        self._snapshots.clear()
        self._scan_queue.clear()
        self._scan_inflight.clear()
        self._scan_attempts.clear()
        self._scan_resume_timer.stop()
        self._tree.clear()
        self._stack.setCurrentWidget(self._tree)
        self._summary_label.setText(t("batch.listing", author=namespace))
        self._reload_btn.setEnabled(False)
        self._refresh_paths()
        self._persist()

        self._list_request_id += 1
        worker = NamespaceListWorker(
            self._list_request_id, namespace=namespace, routes=self._ctx.routes(), token=self._settings.get_token()
        )
        worker.signals.succeeded.connect(self._on_list_succeeded)
        worker.signals.failed.connect(self._on_list_failed)
        self._pool.start(worker)
        self._log.append_log("info", lambda a=namespace: t("batch.log.listing", author=a))

    def _on_list_succeeded(self, req_id: int, repos: list[NamespaceRepo], route: Route | None = None) -> None:
        if req_id != self._list_request_id:
            return
        if route is not None:
            self._ctx.note_route_used(route)
        self._reload_btn.setEnabled(True)
        if not repos:
            self._summary_label.setText(t("batch.no_repos", author=self._namespace))
            return
        unchecked = set(self._settings.batch_unchecked.get(self._namespace, []))
        self._tree.blockSignals(True)
        self._tree.setSortingEnabled(False)
        for repo in repos:
            self._repos[repo.key] = repo
            item = _RepoItem()
            marks = ("🔒" if repo.private else "") + ("🔑" if repo.gated else "")
            item.setText(_COL_NAME, f"{marks}{repo.repo_id.split('/', 1)[1]}")
            item.setToolTip(_COL_NAME, repo.repo_id + (" · " + t("batch.gated_tip") if repo.gated else ""))
            item.setData(_COL_NAME, Qt.UserRole, repo.key)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(_COL_NAME, Qt.Unchecked if repo.key in unchecked else Qt.Checked)
            item.setText(_COL_TYPE, t(f"type.{repo.repo_type}"))
            item.setText(_COL_UPDATED, repo.last_modified)
            item.setText(_COL_STATUS, t("batch.status.sizing"))
            self._tree.addTopLevelItem(item)
            self._items[repo.key] = item
            self._refresh_row_size(repo.key)
            self._scan_queue.append(repo.key)
        self._tree.setSortingEnabled(True)
        self._tree.blockSignals(False)
        # 已勾选的仓库优先统计体积，用户最关心的数字最先出来
        self._scan_queue.sort(key=lambda k: self._items[k].checkState(_COL_NAME) != Qt.Checked)

        counts = {t_: sum(1 for r in repos if r.repo_type == t_) for t_ in BATCH_TYPES}
        for repo_type, chk in self._type_checks.items():
            chk.setText(f"{t(f'type.{repo_type}')} ({counts[repo_type]})")
        self._log.append_log("success", lambda tot=len(repos), c=dict(counts): t("batch.log.listed", total=tot, **c))
        self._apply_row_filters()
        self._pump_scan()

    def _on_list_failed(self, req_id: int, advice: ErrorAdvice) -> None:
        if req_id != self._list_request_id:
            return
        self._reload_btn.setEnabled(True)
        self._summary_label.setText(t("batch.list_failed", reason=advice.short_title))
        self._log.show_advice_banner(advice.localized_title, advice.localized_hint)
        self._log.append_log(
            "error",
            lambda a=advice: t(
                "common.error_detail",
                title=a.localized_title(),
                hint=a.localized_hint(),
                detail=a.raw_detail,
            ),
        )

    # ------------------------------------------------------------------ 后台体积统计
    def _request_snapshot(self, key: str, priority: bool = False) -> None:
        if key in self._scan_inflight.values():
            return
        if key in self._scan_queue:
            self._scan_queue.remove(key)
        if priority:
            self._scan_queue.insert(0, key)
        else:
            self._scan_queue.append(key)
        self._pump_scan()

    def _pump_scan(self) -> None:
        if self._scan_resume_timer.isActive():
            return  # 限速冷却中
        while self._scan_queue and len(self._scan_inflight) < _SCAN_CONCURRENCY:
            key = self._scan_queue.pop(0)
            repo = self._repos.get(key)
            if repo is None:
                continue
            self._scan_seq += 1
            self._scan_inflight[self._scan_seq] = key
            target = batch_local_dir(self._ctx.save_root(), repo)
            worker = RepoFetchWorker(
                self._scan_seq,
                repo_id=repo.repo_id,
                repo_type=repo.repo_type,
                revision="main",
                routes=self._ctx.routes(),
                token=self._settings.get_token(),
                local_dir=target if target.exists() else None,
                include_refs=False,
            )
            worker.signals.succeeded.connect(self._on_snapshot_ok)
            worker.signals.failed.connect(self._on_snapshot_failed)
            self._pool.start(worker)

    def _on_snapshot_ok(self, req_id: int, snapshot: RepoSnapshot, route: Route | None = None) -> None:
        key = self._scan_inflight.pop(req_id, "")
        if key not in self._repos:
            return
        self._snapshots[key] = snapshot
        repo = self._repos[key]
        repo.size = snapshot.total_size
        repo.file_count = len(snapshot.files)
        self._refresh_row_size(key)
        if key != self._current_key:
            self._set_status(key, self._local_summary(key))
        self._pump_scan()
        self._refresh_summary()
        if key == self._waiting_snapshot_key:
            self._waiting_snapshot_key = ""
            self._launch_current()

    def _on_snapshot_failed(self, req_id: int, advice: ErrorAdvice) -> None:
        key = self._scan_inflight.pop(req_id, "")
        if key not in self._repos:
            return
        attempts = self._scan_attempts.get(key, 0) + 1
        self._scan_attempts[key] = attempts
        if advice.retryable and attempts < _SCAN_MAX_ATTEMPTS:
            self._retry_scan_later(key, advice, attempts)
            return
        self._set_status(key, "❌ " + t("batch.status.scan_failed", reason=advice.short_title))
        self._items[key].setToolTip(_COL_STATUS, advice.friendly_hint)
        self._pump_scan()
        self._refresh_summary()
        if key == self._waiting_snapshot_key:
            self._waiting_snapshot_key = ""
            repo_name = self._repos[key].repo_id
            self._log.append_log("error", lambda r=repo_name, a=advice: t("batch.log.scan_skipped", repo=r, hint=a.localized_hint()))
            self._finish_current("failed")

    def _retry_scan_later(self, key: str, advice: ErrorAdvice, attempts: int) -> None:
        """可重试的失败（429 限速 / 网络抖动）放回队列；限速时整体暂停，避免越请求越被限。"""
        self._scan_queue.insert(0 if key == self._waiting_snapshot_key else len(self._scan_queue), key)
        if advice.code == "HTTP_429_RATELIMIT":
            delay = min(300, advice.retry_after_seconds or 30 * attempts)
            if not self._scan_resume_timer.isActive():
                self._scan_resume_timer.start(delay * 1000)
                self._log.append_log("warn", lambda s=delay: t("batch.log.rate_limited", seconds=s))
            self._set_status(key, "⏳ " + t("batch.status.rate_limited", seconds=delay))
        else:
            self._set_status(key, "⏳ " + t("batch.status.retry_later", reason=advice.short_title))
            if not self._scan_resume_timer.isActive():
                self._scan_resume_timer.start(3000 * attempts)

    def _filtered_files(self, key: str) -> list[RepoFileEntry]:
        snapshot = self._snapshots.get(key)
        if snapshot is None:
            return []
        preset = self._preset()
        return [f for f in snapshot.files if matches_filter(f, preset, "")]

    def _refresh_row_size(self, key: str) -> None:
        repo = self._repos[key]
        item = self._items[key]
        if key in self._snapshots:
            files = self._filtered_files(key)
            size_bytes = sum(f.size for f in files)
            item.setText(_COL_FILES, str(len(files)))
            item.setText(_COL_SIZE, format_bytes(size_bytes))
            item.setData(_COL_SIZE, Qt.UserRole, size_bytes)
            item.setToolTip(_COL_SIZE, t("batch.size_tip", count=repo.file_count, size=format_bytes(repo.size or 0)))
        elif repo.size is not None:
            item.setText(_COL_FILES, str(repo.file_count or 0))
            item.setText(_COL_SIZE, format_bytes(repo.size))
            item.setData(_COL_SIZE, Qt.UserRole, repo.size)
        else:
            item.setText(_COL_SIZE, t("batch.sizing_short"))

    def _local_summary(self, key: str) -> str:
        files = self._filtered_files(key)
        if not files:
            return "⏭ " + t("batch.status.no_files")
        ready = sum(1 for f in files if f.local_status == "verified")
        if ready == len(files):
            return "✅ " + t("batch.status.complete")
        if ready or any(f.local_status in {"resumable", "size_matched"} for f in files):
            return t("batch.status.partial", ready=ready, total=len(files))
        return t("batch.status.not_started")

    # ------------------------------------------------------------------ 筛选与汇总
    def _preset(self) -> str:
        return str(self._preset_combo.currentData() or "all")

    def _on_filters_changed(self) -> None:
        self._apply_row_filters()
        self._persist()

    def _on_preset_changed(self) -> None:
        for key in self._repos:
            self._refresh_row_size(key)
            if key in self._snapshots and key != self._current_key:
                self._set_status(key, self._local_summary(key))
        self._refresh_summary()
        self._persist()

    def _apply_row_filters(self) -> None:
        allowed = {t_ for t_, chk in self._type_checks.items() if chk.isChecked()}
        terms = [term for term in self._keyword_edit.text().lower().split() if term]
        for key, item in self._items.items():
            repo = self._repos[key]
            name = repo.repo_id.lower()
            item.setHidden(repo.repo_type not in allowed or not all(term in name for term in terms))
        self._refresh_summary()

    def _set_visible_checked(self, checked: bool) -> None:
        self._tree.blockSignals(True)
        for item in self._items.values():
            if not item.isHidden():
                item.setCheckState(_COL_NAME, Qt.Checked if checked else Qt.Unchecked)
        self._tree.blockSignals(False)
        self._remember_unchecked()

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column == _COL_NAME:
            self._remember_unchecked()

    def _remember_unchecked(self) -> None:
        unchecked = [k for k, it in self._items.items() if it.checkState(_COL_NAME) != Qt.Checked]
        if unchecked:
            self._settings.batch_unchecked[self._namespace] = unchecked
        else:
            self._settings.batch_unchecked.pop(self._namespace, None)
        self._refresh_summary()
        self._ctx.schedule_save()

    def _selected_keys(self) -> list[str]:
        """勾选且未被筛选隐藏的仓库，按表格当前排序顺序。"""
        keys: list[str] = []
        for idx in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(idx)
            if item.checkState(_COL_NAME) == Qt.Checked and not item.isHidden():
                keys.append(str(item.data(_COL_NAME, Qt.UserRole)))
        return keys

    def _selected_entries(self, keys: list[str]) -> list[RepoFileEntry]:
        entries: list[RepoFileEntry] = []
        for key in keys:
            entries.extend(self._filtered_files(key))
        return entries

    def _refresh_summary(self) -> None:
        if self._repos:
            keys = self._selected_keys()
            known = [k for k in keys if k in self._snapshots]
            known_size = sum(f.size for f in self._selected_entries(known))
            pending = len(keys) - len(known)
            summary = t("batch.summary", author=self._namespace, total=len(self._repos), selected=len(keys), size=format_bytes(known_size))
            if pending:
                summary += " " + t("batch.summary_pending", count=pending)
            self._summary_label.setText(summary)
            report = evaluate_disk_space(self._author_dir(), self._selected_entries(known), safety_ratio=1.05)
            set_status_style(self._disk_label, report.level)
            self._disk_label.setText(report.message)
        self._update_buttons()

    def _author_dir(self) -> Path:
        return author_dir(self._ctx.save_root(), self._namespace or "author")

    def _refresh_paths(self) -> None:
        base = normalize_display_path(self._author_dir())
        sep = "\\" if os.name == "nt" else "/"
        layout_path = f"{base.rstrip(chr(92) + '/')}{sep}<models|datasets|spaces|buckets>{sep}<repo>"
        self._layout_label.set_full_text(t("batch.layout", path=layout_path))
        self._refresh_summary()

    def on_save_root_changed(self) -> None:
        """主窗口的保存目录改了：重算落盘结构与空间。"""
        self._refresh_paths()

    # ------------------------------------------------------------------ 队列执行
    def _on_start_clicked(self) -> None:
        keys = self._selected_keys()
        if not keys:
            show_styled_info(self, t("batch.none_checked.title"), t("batch.none_checked.body"))
            return
        known = [k for k in keys if k in self._snapshots]
        entries = self._selected_entries(known)
        report = evaluate_disk_space(self._author_dir(), entries, safety_ratio=1.05)
        pending = len(keys) - len(known)
        detail = [t("batch.confirm.location", path=normalize_display_path(self._author_dir())), report.message]
        if pending:
            detail.append(t("batch.confirm.pending", count=pending))
        buttons = [("start", t("batch.confirm.start", count=len(keys)), True), ("cancel", t("common.back"), False)]
        if report.level == "blocked_insufficient":
            buttons = [("cancel", t("dl.space.change_folder"), True), ("start", t("dl.space.force"), False)]
        choice = ask_styled_choice(
            self,
            t("batch.confirm.title"),
            t("batch.confirm.body", count=len(keys), size=format_bytes(report.remaining_need_bytes)),
            buttons=buttons,
            detail="\n".join(detail),
        )
        if choice != "start":
            return
        self._queue = list(keys)
        self._queue_total = len(keys)
        self._queue_done = 0
        self._state = "running"
        self._log.hide_advice_banner()
        for key in keys:
            self._set_status(key, "⏳ " + t("tree.status.queued"))
        self.busy_changed.emit()
        self._advance_queue()

    def _advance_queue(self) -> None:
        if self._state != "running":
            return
        if not self._queue:
            self._state = "idle"
            self._current_key = ""
            self._progress.setValue(1000)
            self._progress.setFormat(t("batch.progress_done", count=self._queue_total))
            self._metrics_label.setText(t("batch.current_none"))
            done_path = normalize_display_path(self._author_dir())
            self._log.append_log("success", lambda p=done_path: t("batch.log.queue_done", path=p))
            self._update_buttons()
            self.busy_changed.emit()
            return
        self._current_key = self._queue.pop(0)
        self._launch_current()

    def _launch_current(self) -> None:
        key = self._current_key
        repo = self._repos[key]
        if key not in self._snapshots:
            # 未统计完或统计失败的仓库，排到时优先（重新）解析一次
            self._waiting_snapshot_key = key
            self._scan_attempts.pop(key, None)
            self._set_status(key, t("batch.status.listing_files"))
            self._request_snapshot(key, priority=True)
            return
        files = self._filtered_files(key)
        target = batch_local_dir(self._ctx.save_root(), repo)
        inspect_local_files(files, local_dir=target if target.exists() else None, commit_hash=self._snapshots[key].commit_hash)
        if not files:
            self._finish_current("skipped_empty")
            return
        if all(f.local_status == "verified" for f in files):
            self._finish_current("already_done")
            return

        snapshot = self._snapshots[key]
        self._set_status(key, "⬇ " + t("batch.status.starting"))
        self._metrics_label.setText(t("batch.current", repo=repo.repo_id))
        target_str = normalize_display_path(target)
        self._log.append_log(
            "info",
            lambda idx=self._queue_done + 1, tot=self._queue_total, r=repo.repo_id, p=target_str: t(
                "batch.log.repo_start", index=idx, total=tot, repo=r, path=p
            ),
        )
        self._controller.start_download(
            repo_id=repo.repo_id,
            repo_type=repo.repo_type,
            revision=snapshot.revision,
            commit_hash=snapshot.commit_hash,
            local_dir=target,
            routes=self._ctx.routes(),
            token=self._settings.get_token(),
            max_workers=self._settings.max_workers,
            max_retries=self._settings.max_retries,
            files=files,
        )
        self._update_buttons()

    def _finish_current(self, outcome: str, failed_count: int = 0) -> None:
        key = self._current_key
        labels = {
            "completed": "✅ " + t("batch.status.done"),
            "already_done": "✅ " + t("batch.status.already_done"),
            "skipped_empty": "⏭ " + t("batch.status.skipped_empty"),
            "partial_failed": "⚠ " + t("batch.status.partial_failed", count=failed_count),
            "failed": "❌ " + t("batch.status.failed"),
        }
        self._set_status(key, labels.get(outcome, "❌ " + t("batch.status.crashed")))
        self._queue_done += 1
        self._update_overall(0.0)
        self._current_key = ""
        self._advance_queue()

    def _on_route_switched(self, kind: str) -> None:
        primary, fallback = self._ctx.routes()
        for route in (primary, fallback):
            if route is not None and route.kind == kind:
                self._ctx.note_route_used(route)

    def _on_dl_progress(self, evt: dict[str, Any]) -> None:
        if not self._current_key:
            return
        done = int(evt.get("downloaded_bytes") or 0)
        total = int(evt.get("total_bytes") or 0)
        speed = float(evt.get("speed_bps") or 0.0)
        frac = done / total if total > 0 else 0.0
        speed_text = f"{format_bytes(speed)}/s" if speed > 1 else "--"
        self._set_status(
            self._current_key, f"⬇ {frac * 100:.1f}%  {format_bytes(done)} / {format_bytes(total)}  {speed_text}"
        )
        if not self._stopping:
            self._metrics_label.setText(
                t("batch.current_speed", repo=self._repos[self._current_key].repo_id, speed=speed_text)
            )
        self._update_overall(frac)

    def _update_overall(self, current_fraction: float) -> None:
        if self._queue_total <= 0:
            return
        pct = (self._queue_done + current_fraction) / self._queue_total
        self._progress.setValue(int(pct * 1000))
        self._progress.setFormat(t("batch.progress", pct=f"{pct * 100:.1f}", done=self._queue_done, total=self._queue_total))

    def _on_dl_finished(self, evt: dict[str, Any]) -> None:
        self._stopping = False
        outcome = str(evt.get("outcome") or "crashed")
        if outcome == "paused":
            self._state = "paused"
            self._set_status(self._current_key, "⏸ " + t("batch.status.paused"))
            self._metrics_label.setText(t("batch.paused_hint"))
        elif outcome == "cancelled":
            self._set_status(self._current_key, "⏹ " + t("batch.status.cancelled"))
            for key in self._queue:
                self._set_status(key, self._local_summary(key) if key in self._snapshots else t("batch.status.cancelled"))
            self._queue.clear()
            self._state = "idle"
            self._current_key = ""
            self._metrics_label.setText(t("batch.cancelled_hint"))
            self.busy_changed.emit()
        else:
            failed = list(evt.get("failed_files") or [])
            if outcome == "partial_failed" and failed:
                first_item = dict(failed[0])
                first_reason = str(first_item.get("reason") or "")
                t_key = str(first_item.get("title_key") or "")
                h_key = str(first_item.get("hint_key") or "")
                adv_fmt = dict(first_item.get("fmt") or {}) if isinstance(first_item.get("fmt"), dict) else {}
                repo_id_cur = self._repos[self._current_key].repo_id
                if t_key and h_key:
                    self._log.show_advice_banner(
                        lambda r=repo_id_cur: t("batch.partial_failed_title", repo=r),
                        lambda tk=t_key, hk=h_key, f=adv_fmt: t("common.title_hint", title=t(tk, **f), hint=t(hk, **f)),
                    )
                else:
                    self._log.show_advice_banner(
                        lambda r=repo_id_cur: t("batch.partial_failed_title", repo=r),
                        first_reason,
                    )
            self._finish_current(outcome, failed_count=len(failed))
            return
        self._update_buttons()

    def _on_pause_clicked(self) -> None:
        if not self._controller.is_running or self._stopping:
            return
        self._stopping = True
        self._metrics_label.setText(t("dl.pausing"))
        self._controller.pause()
        self._update_buttons()

    def _on_resume_clicked(self) -> None:
        if self._state != "paused" or not self._current_key:
            return
        self._state = "running"
        self._launch_current()

    def _on_cancel_clicked(self) -> None:
        if self._state == "idle":
            return
        choice = ask_styled_choice(
            self,
            t("batch.cancel.title"),
            t("batch.cancel.body"),
            buttons=[("yes", t("dl.cancel.confirm"), True), ("no", t("dl.cancel.keep"), False)],
        )
        if choice != "yes":
            return
        if self._controller.is_running:
            self._stopping = True
            self._controller.cancel()
        else:
            self._on_dl_finished({"outcome": "cancelled"})
        self._update_buttons()

    def _set_status(self, key: str, text: str) -> None:
        item = self._items.get(key)
        if item is not None:
            item.setText(_COL_STATUS, text)

    def _update_buttons(self) -> None:
        running = self._controller.is_running
        self._start_btn.setEnabled(self._state == "idle" and not running and bool(self._repos))
        self._pause_btn.setEnabled(running and not self._stopping)
        self._resume_btn.setEnabled(self._state == "paused" and not running)
        self._cancel_btn.setEnabled(self._state != "idle" and not self._stopping)
        self._reload_btn.setEnabled(self._state == "idle" and bool(self._namespace))

    def shutdown(self) -> None:
        """保存布局并同步结束下载子进程（主窗口关闭或退出时调用）。"""
        self._scan_resume_timer.stop()
        self._persist()
        self._controller.shutdown_synchronously()
        self._queue.clear()
        self._state = "idle"
        self._current_key = ""
        self._update_buttons()

    def retranslate_ui(self) -> None:
        """原地切换作者批量页全部文案，保持列表、勾选与队列进度不变。"""
        self._reload_btn.setText(t("batch.reload"))
        self._reload_btn.setToolTip(t("batch.reload_tip"))
        self._keyword_edit.setPlaceholderText(t("batch.keyword_placeholder"))
        self._per_repo_label.setText(t("batch.per_repo"))
        self._check_vis_btn.setText(t("batch.check_visible"))
        self._uncheck_vis_btn.setText(t("batch.uncheck_visible"))
        self._open_btn.setText(t("batch.open_folder"))
        self._start_btn.setText(t("batch.start"))
        self._pause_btn.setText(t("dl.pause"))
        self._resume_btn.setText(t("dl.resume"))
        self._cancel_btn.setText(t("batch.cancel_queue"))
        self._empty.retranslate(
            title=t("batch.empty.title"),
            steps=[t("batch.empty.step1"), t("batch.empty.step2"), t("batch.empty.step3")],
            example_caption=t("empty.try_example"),
        )

        counts = {t_: sum(1 for r in self._repos.values() if r.repo_type == t_) for t_ in BATCH_TYPES}
        for repo_type, chk in self._type_checks.items():
            chk.setText(f"{t(f'type.{repo_type}')} ({counts[repo_type]})" if self._repos else t(f"type.{repo_type}"))

        self._preset_combo.blockSignals(True)
        for idx in range(self._preset_combo.count()):
            key = str(self._preset_combo.itemData(idx) or "")
            if key:
                self._preset_combo.setItemText(idx, t(f"preset.{key}"))
        self._preset_combo.blockSignals(False)

        widths = [self._tree.columnWidth(c) for c in range(self._tree.columnCount())]
        self._tree.header().blockSignals(True)
        self._tree.setHeaderLabels(
            [t("batch.col.repo"), t("batch.col.type"), t("batch.col.files"), t("batch.col.size"), t("batch.col.updated"), t("batch.col.status")]
        )
        for col, width in enumerate(widths):
            self._tree.setColumnWidth(col, width)
        self._tree.header().blockSignals(False)

        self._tree.blockSignals(True)
        for key, item in self._items.items():
            repo = self._repos[key]
            item.setText(_COL_TYPE, t(f"type.{repo.repo_type}"))
            item.setToolTip(_COL_NAME, repo.repo_id + (" · " + t("batch.gated_tip") if repo.gated else ""))
            self._refresh_row_size(key)
            if self._state == "idle":
                item.setText(_COL_STATUS, self._local_summary(key) if key in self._snapshots else t("batch.status.sizing"))
        self._tree.blockSignals(False)

        self._refresh_paths()
        if not self._repos:
            self._summary_label.setText(t("batch.summary_none"))
        if self._state == "idle" and self._queue_total == 0:
            self._progress.setFormat(t("dl.waiting"))
            self._metrics_label.setText(t("batch.current_none"))
        elif self._state == "paused":
            self._metrics_label.setText(t("batch.paused_hint"))
