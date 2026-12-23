"""单个仓库下载页：文件树勾选、大模型筛选、分卷联动、空间校验与断点续传下载。

``controls`` 是放在主窗口底部的下载控制卡片（主窗口把两个页面的控制卡片叠在同一位置，随页面切换）。
仓库链接的解析入口在主窗口输入栏，本页只负责拿到解析结果之后的一切。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, QThreadPool, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hf_downloader.core.disk_guard import evaluate_disk_space, resolve_target_local_dir
from hf_downloader.core.i18n import t
from hf_downloader.core.models import ErrorAdvice, ParsedRepoInput, RepoFileEntry, RepoSnapshot
from hf_downloader.core.network_route import Route
from hf_downloader.core.platform_compat import normalize_display_path
from hf_downloader.core.repo_parser import inspect_local_files
from hf_downloader.core.selection_rules import FILTER_PRESETS, format_bytes, validate_selected_shards
from hf_downloader.ui.app_context import AppContext
from hf_downloader.ui.file_tree_view import RepoFileTreeView
from hf_downloader.ui.theme import ask_styled_choice, load_ui_icon, show_styled_info
from hf_downloader.ui.widgets import ElidedLabel, EmptyState, open_folder, set_status_style
from hf_downloader.ui.worker_controller import DownloadProcessController, RepoFetchWorker

EXAMPLE_REPO = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"


def format_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "--"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return t("time.hms", h=hours, m=f"{minutes:02d}", s=f"{secs:02d}")
    if minutes > 0:
        return t("time.ms", m=minutes, s=f"{secs:02d}")
    return t("time.s", s=secs)


class RepoPanel(QWidget):
    """单仓库浏览与下载页。"""

    example_requested = Signal(str)
    fetch_busy_changed = Signal(bool)
    busy_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._settings = ctx.settings
        self._log = ctx.log
        self._pool = QThreadPool.globalInstance()

        self._snapshot: RepoSnapshot | None = None
        self._fetch_request_id = 0
        self._pending_subpath: str | None = None
        self._pending_repo_id = ""

        self._dl_state = "idle"  # "idle" | "downloading" | "paused" | "completed" | "partial_failed"
        self._dl_stopping = False
        self._active_download_entries: list[RepoFileEntry] = []
        self._failed_paths: list[str] = []

        self._dl_controller = DownloadProcessController(self)
        self._dl_controller.started_sig.connect(self._on_dl_started)
        self._dl_controller.file_state_sig.connect(self._on_dl_file_state)
        self._dl_controller.progress_sig.connect(self._on_dl_progress)
        self._dl_controller.log_sig.connect(self._log.append_log)
        self._dl_controller.route_switched_sig.connect(self._on_route_switched)
        self._dl_controller.finished_sig.connect(self._on_dl_finished)

        self._build_ui()
        self._build_controls()
        self._restore_state()

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        filter_card = QFrame()
        filter_card.setObjectName("CardPanel")
        filter_vbox = QVBoxLayout(filter_card)
        filter_vbox.setContentsMargins(10, 8, 10, 8)
        filter_vbox.setSpacing(6)

        row_meta = QHBoxLayout()
        row_meta.setSpacing(8)
        self._summary_label = QLabel(t("repo.summary_none"))
        self._summary_label.setWordWrap(True)
        row_meta.addWidget(self._summary_label, 1)
        self._branch_label = QLabel(t("repo.branch"))
        self._branch_label.setObjectName("MutedLabel")
        row_meta.addWidget(self._branch_label)
        self._revision_combo = QComboBox()
        self._revision_combo.setEditable(True)
        self._revision_combo.setMinimumWidth(120)
        self._revision_combo.setToolTip(t("repo.branch_tip"))
        self._revision_combo.addItem("main")
        self._revision_combo.activated.connect(self._on_revision_chosen)
        line_edit = self._revision_combo.lineEdit()
        if line_edit is not None:
            line_edit.returnPressed.connect(self._on_revision_chosen)
        row_meta.addWidget(self._revision_combo)
        filter_vbox.addLayout(row_meta)

        row_tools = QHBoxLayout()
        row_tools.setSpacing(6)
        self._search_edit = QLineEdit()
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setPlaceholderText(t("repo.search_placeholder"))
        self._search_edit.textChanged.connect(self._on_filter_inputs_changed)
        row_tools.addWidget(self._search_edit, 1)

        self._filter_btn_group = QButtonGroup(self)
        self._filter_btn_group.setExclusive(True)
        self._filter_pills: dict[str, QPushButton] = {}
        for key in FILTER_PRESETS:
            btn = QPushButton(t(f"preset.{key}"))
            btn.setObjectName("FilterPill")
            btn.setCheckable(True)
            btn.setToolTip(t(f"preset.{key}.tip"))
            btn.clicked.connect(lambda _checked=False, k=key: self._on_preset_clicked(k))
            self._filter_btn_group.addButton(btn)
            self._filter_pills[key] = btn
            row_tools.addWidget(btn)
        filter_vbox.addLayout(row_tools)

        row_select = QHBoxLayout()
        row_select.setSpacing(6)
        self._auto_shard_chk = QCheckBox(t("repo.auto_shards"))
        self._auto_shard_chk.setToolTip(t("repo.auto_shards_tip"))
        self._auto_shard_chk.toggled.connect(self._on_auto_shard_toggled)
        row_select.addWidget(self._auto_shard_chk)
        row_select.addStretch(1)
        self._select_vis_btn = QPushButton(t("repo.select_visible"))
        self._select_vis_btn.clicked.connect(lambda: self._tree_view.select_all_visible())
        row_select.addWidget(self._select_vis_btn)
        self._select_all_btn = QPushButton(t("repo.select_all"))
        self._select_all_btn.clicked.connect(lambda: self._tree_view.select_all_repo())
        row_select.addWidget(self._select_all_btn)
        self._clear_sel_btn = QPushButton(t("repo.clear_selection"))
        self._clear_sel_btn.clicked.connect(self._on_clear_selection)
        row_select.addWidget(self._clear_sel_btn)
        filter_vbox.addLayout(row_select)
        root.addWidget(filter_card)

        tree_page = QWidget()
        tree_vbox = QVBoxLayout(tree_page)
        tree_vbox.setContentsMargins(0, 0, 0, 0)
        tree_vbox.setSpacing(6)
        self._tree_view = RepoFileTreeView()
        self._tree_view.selection_changed.connect(self._on_tree_selection_changed)
        self._tree_view.shard_notice.connect(self._on_shard_notice)
        self._tree_view.header().sectionResized.connect(lambda *_: self._ctx.schedule_save())
        tree_vbox.addWidget(self._tree_view, 1)

        self._shard_banner = QFrame()
        self._shard_banner.setObjectName("BannerWarn")
        self._shard_banner.setVisible(False)
        sb_layout = QHBoxLayout(self._shard_banner)
        sb_layout.setContentsMargins(10, 5, 10, 5)
        sb_layout.setSpacing(8)
        self._shard_banner_label = QLabel("")
        self._shard_banner_label.setWordWrap(True)
        sb_layout.addWidget(self._shard_banner_label, 1)
        self._fix_shards_btn = QPushButton(t("repo.fix_shards"))
        self._fix_shards_btn.setVisible(False)
        self._fix_shards_btn.clicked.connect(self._on_fix_missing_shards)
        sb_layout.addWidget(self._fix_shards_btn)
        close_sb_btn = QPushButton(t("common.ok"))
        close_sb_btn.clicked.connect(lambda: self._shard_banner.setVisible(False))
        self._close_sb_btn = close_sb_btn
        sb_layout.addWidget(close_sb_btn)
        tree_vbox.addWidget(self._shard_banner)

        self._empty = EmptyState(
            title=t("repo.empty.title"),
            steps=[t("repo.empty.step1"), t("repo.empty.step2"), t("repo.empty.step3")],
            examples=[(EXAMPLE_REPO, EXAMPLE_REPO)],
            example_caption=t("empty.try_example"),
            illustration_name="mascot_home.png",
        )
        self._empty.example_clicked.connect(self.example_requested.emit)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._empty)
        self._stack.addWidget(tree_page)
        root.addWidget(self._stack, 1)

    def _build_controls(self) -> None:
        self.controls = QFrame()
        self.controls.setObjectName("CardPanel")
        dl_vbox = QVBoxLayout(self.controls)
        dl_vbox.setContentsMargins(10, 8, 10, 8)
        dl_vbox.setSpacing(6)

        info_row = QHBoxLayout()
        info_row.setSpacing(12)
        self._auto_subdir_chk = QCheckBox(t("repo.auto_subdir"))
        self._auto_subdir_chk.setToolTip(t("repo.auto_subdir_tip"))
        self._auto_subdir_chk.toggled.connect(self.on_save_root_changed)
        info_row.addWidget(self._auto_subdir_chk)
        self._resolved_dir_label = ElidedLabel()
        self._resolved_dir_label.setObjectName("MutedLabel")
        info_row.addWidget(self._resolved_dir_label, 1)
        dl_vbox.addLayout(info_row)
        # 磁盘提示单独一行并允许换行：它是要读完的警告，长译文也不能把窗口撑宽
        self._disk_status_label = QLabel("")
        self._disk_status_label.setWordWrap(True)
        dl_vbox.addWidget(self._disk_status_label)

        prog_row = QHBoxLayout()
        prog_row.setSpacing(10)
        self._total_progress_bar = QProgressBar()
        self._total_progress_bar.setRange(0, 1000)
        self._total_progress_bar.setValue(0)
        self._total_progress_bar.setFormat(t("dl.waiting"))
        prog_row.addWidget(self._total_progress_bar, 1)
        self._file_count_label = QLabel(t("dl.files_done", done=0, total=0))
        prog_row.addWidget(self._file_count_label)
        dl_vbox.addLayout(prog_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)
        self._dl_metrics_label = QLabel(t("dl.metrics_idle"))
        self._dl_metrics_label.setObjectName("MutedLabel")
        ctrl_row.addWidget(self._dl_metrics_label, 1)

        self._start_btn = QPushButton(t("dl.start"))
        self._start_btn.setObjectName("PrimaryButton")
        self._start_btn.setIcon(load_ui_icon("btn_download.svg"))
        self._start_btn.setIconSize(QSize(16, 16))
        self._start_btn.clicked.connect(self._on_start_clicked)
        ctrl_row.addWidget(self._start_btn)
        self._pause_btn = QPushButton(t("dl.pause"))
        self._pause_btn.setIcon(load_ui_icon("btn_pause.svg"))
        self._pause_btn.setIconSize(QSize(15, 15))
        self._pause_btn.clicked.connect(self._on_pause_clicked)
        ctrl_row.addWidget(self._pause_btn)
        self._resume_btn = QPushButton(t("dl.resume"))
        self._resume_btn.setObjectName("PrimaryButton")
        self._resume_btn.setIcon(load_ui_icon("btn_download.svg"))
        self._resume_btn.setIconSize(QSize(16, 16))
        self._resume_btn.clicked.connect(self._on_resume_clicked)
        ctrl_row.addWidget(self._resume_btn)
        self._cancel_btn = QPushButton(t("dl.cancel"))
        self._cancel_btn.setObjectName("DangerButton")
        self._cancel_btn.setIcon(load_ui_icon("btn_cancel.svg"))
        self._cancel_btn.setIconSize(QSize(15, 15))
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        ctrl_row.addWidget(self._cancel_btn)
        self._retry_failed_btn = QPushButton(t("dl.retry_failed"))
        self._retry_failed_btn.setIcon(load_ui_icon("btn_retry.svg"))
        self._retry_failed_btn.setIconSize(QSize(15, 15))
        self._retry_failed_btn.clicked.connect(self._on_retry_failed_clicked)
        ctrl_row.addWidget(self._retry_failed_btn)
        self._open_dir_btn = QPushButton(t("dl.open_folder"))
        self._open_dir_btn.setIcon(load_ui_icon("btn_folder.png"))
        self._open_dir_btn.setIconSize(QSize(17, 17))
        self._open_dir_btn.clicked.connect(self._on_open_target_folder)
        ctrl_row.addWidget(self._open_dir_btn)
        dl_vbox.addLayout(ctrl_row)

    def _restore_state(self) -> None:
        s = self._settings
        self._auto_shard_chk.setChecked(s.auto_link_shards)
        self._tree_view.set_auto_link_shards(s.auto_link_shards)
        self._search_edit.blockSignals(True)
        self._search_edit.setText(s.search_keyword)
        self._search_edit.blockSignals(False)
        (self._filter_pills.get(s.filter_preset) or self._filter_pills["all"]).setChecked(True)
        self._tree_view.apply_filter(s.filter_preset, s.search_keyword)
        self._auto_subdir_chk.blockSignals(True)
        self._auto_subdir_chk.setChecked(s.auto_repo_subdir)
        self._auto_subdir_chk.blockSignals(False)
        self._revision_combo.setEditText(s.last_revision or "main")
        self._tree_view.set_column_widths(s.tree_column_widths)
        self._update_action_buttons()

    def collect_settings(self) -> None:
        """把本页控件状态写回设置对象（由主窗口在保存前调用）。"""
        s = self._settings
        s.auto_repo_subdir = self._auto_subdir_chk.isChecked()
        s.filter_preset = self._current_preset()
        s.search_keyword = self._search_edit.text()
        s.auto_link_shards = self._auto_shard_chk.isChecked()
        s.last_revision = self._revision_combo.currentText().strip() or "main"
        s.tree_column_widths = self._tree_view.get_column_widths()

    def set_theme(self, theme: str) -> None:
        self._tree_view.set_theme(theme)
        self.refresh_disk_and_summary()

    def retranslate_ui(self) -> None:
        """原地切换单仓库页全部文案，保留已加载文件树、勾选状态与下载状态。"""
        self._branch_label.setText(t("repo.branch"))
        self._revision_combo.setToolTip(t("repo.branch_tip"))
        self._search_edit.setPlaceholderText(t("repo.search_placeholder"))
        for key, btn in self._filter_pills.items():
            btn.setText(t(f"preset.{key}"))
            btn.setToolTip(t(f"preset.{key}.tip"))
        self._auto_shard_chk.setText(t("repo.auto_shards"))
        self._auto_shard_chk.setToolTip(t("repo.auto_shards_tip"))
        self._select_vis_btn.setText(t("repo.select_visible"))
        self._select_all_btn.setText(t("repo.select_all"))
        self._clear_sel_btn.setText(t("repo.clear_selection"))
        self._fix_shards_btn.setText(t("repo.fix_shards"))
        self._close_sb_btn.setText(t("common.ok"))
        self._empty.retranslate(
            title=t("repo.empty.title"),
            steps=[t("repo.empty.step1"), t("repo.empty.step2"), t("repo.empty.step3")],
            example_caption=t("empty.try_example"),
        )
        self._auto_subdir_chk.setText(t("repo.auto_subdir"))
        self._auto_subdir_chk.setToolTip(t("repo.auto_subdir_tip"))
        self._start_btn.setText(t("dl.start"))
        self._pause_btn.setText(t("dl.pause"))
        self._resume_btn.setText(t("dl.resume"))
        self._cancel_btn.setText(t("dl.cancel"))
        self._retry_failed_btn.setText(t("dl.retry_failed"))
        self._open_dir_btn.setText(t("dl.open_folder"))

        self._tree_view.retranslate_ui()
        self.refresh_disk_and_summary()
        if self._snapshot is None:
            self._summary_label.setText(t("repo.summary_none"))
        if self._dl_state == "idle" and not self._dl_controller.is_running:
            self._total_progress_bar.setFormat(t("dl.waiting"))
            self._file_count_label.setText(t("dl.files_done", done=0, total=0))
            self._dl_metrics_label.setText(t("dl.metrics_idle"))
        elif self._dl_state == "paused":
            self._dl_metrics_label.setText(t("dl.status.paused"))
        elif self._dl_state == "completed":
            self._dl_metrics_label.setText(t("dl.status.completed"))
        elif self._dl_state == "partial_failed":
            self._dl_metrics_label.setText(t("dl.status.partial_failed", count=len(self._failed_paths)))
        if self._shard_banner.isVisible():
            self._check_partial_shard_banner()

    # ------------------------------------------------------------------ 解析
    @property
    def is_busy(self) -> bool:
        return self._dl_controller.is_running

    def fetch(self, parsed: ParsedRepoInput) -> None:
        """后台解析仓库文件树；结果回来前保持旧内容，避免闪烁。"""
        is_bucket = parsed.repo_type == "bucket"
        self._revision_combo.setEnabled(not is_bucket)
        self._branch_label.setEnabled(not is_bucket)
        if parsed.revision:
            self._revision_combo.setEditText(parsed.revision)
        revision = "" if is_bucket else (self._revision_combo.currentText().strip() or "main")
        if not is_bucket and self._snapshot is not None and self._snapshot.repo_id != parsed.repo_id and not parsed.revision:
            revision = "main"  # 换了仓库就回到默认分支，不沿用上一个仓库的分支名
            self._revision_combo.setEditText("main")

        self._pending_subpath = parsed.subpath
        self._pending_repo_id = parsed.repo_id
        self._fetch_request_id += 1
        self.fetch_busy_changed.emit(True)
        self._log.hide_advice_banner()
        self._summary_label.setText(t("repo.fetching", repo=parsed.repo_id))
        rev_display = revision or "—"
        self._log.append_log(
            "info",
            lambda r=parsed.repo_id, rev=rev_display, tp=parsed.repo_type: t(
                "repo.log.fetching", repo=r, revision=rev, type=t(f"type.{tp}")
            ),
        )

        target_dir = resolve_target_local_dir(
            self._ctx.save_root(), repo_id=parsed.repo_id, auto_repo_subdir=self._auto_subdir_chk.isChecked()
        )
        worker = RepoFetchWorker(
            self._fetch_request_id,
            repo_id=parsed.repo_id,
            repo_type=parsed.repo_type,
            revision=revision,
            routes=self._ctx.routes(),
            token=self._settings.get_token(),
            local_dir=target_dir if target_dir.exists() else None,
        )
        worker.signals.succeeded.connect(self._on_repo_fetch_succeeded)
        worker.signals.failed.connect(self._on_repo_fetch_failed)
        self._pool.start(worker)

    def _on_revision_chosen(self, *_: Any) -> None:
        if self._snapshot is None or self._dl_controller.is_running or self._snapshot.repo_type == "bucket":
            return
        revision = self._revision_combo.currentText().strip() or "main"
        if revision != self._snapshot.revision:
            self.fetch(ParsedRepoInput(repo_id=self._snapshot.repo_id, repo_type=self._snapshot.repo_type, revision=revision))

    def _on_repo_fetch_succeeded(self, req_id: int, snapshot: RepoSnapshot, route: Route | None = None) -> None:
        if req_id != self._fetch_request_id:
            return
        self.fetch_busy_changed.emit(False)
        if route is not None:
            self._ctx.note_route_used(route)
        self._snapshot = snapshot
        self._dl_state = "idle"
        self._failed_paths.clear()
        self._active_download_entries.clear()
        self._stack.setCurrentIndex(1)

        self._revision_combo.blockSignals(True)
        self._revision_combo.clear()
        for br in snapshot.branches:
            self._revision_combo.addItem(br)
        for tg in snapshot.tags[:15]:
            if tg not in snapshot.branches:
                self._revision_combo.addItem(tg)
        self._revision_combo.setEditText(snapshot.revision or "main")
        self._revision_combo.setEnabled(snapshot.repo_type != "bucket")
        self._revision_combo.blockSignals(False)

        self._tree_view.set_snapshot(snapshot, preselect_all=False)
        if self._pending_subpath:
            self._search_edit.setText(self._pending_subpath)
            self._pending_subpath = None
        self._tree_view.apply_filter(self._current_preset(), self._search_edit.text())
        self._total_progress_bar.setValue(0)
        self._total_progress_bar.setFormat(t("dl.waiting"))
        self._file_count_label.setText(t("dl.files_done", done=0, total=0))
        self._dl_metrics_label.setText(t("dl.metrics_idle"))
        self.refresh_disk_and_summary()
        self._update_action_buttons()

        xet_cnt = sum(1 for f in snapshot.files if f.is_xet)
        size_text = format_bytes(snapshot.total_size)
        self._log.append_log(
            "success",
            lambda r=snapshot.repo_id, c=len(snapshot.files), s=size_text, x=xet_cnt: t(
                "repo.log.fetched", repo=r, count=c, size=s, xet=x
            ),
        )

    def _on_repo_fetch_failed(self, req_id: int, advice: ErrorAdvice) -> None:
        if req_id != self._fetch_request_id:
            return
        self.fetch_busy_changed.emit(False)
        self._summary_label.setText(t("repo.fetch_failed", reason=advice.short_title))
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

    # ------------------------------------------------------------------ 筛选与勾选
    def _current_preset(self) -> str:
        for key, btn in self._filter_pills.items():
            if btn.isChecked():
                return key
        return "all"

    def _on_preset_clicked(self, key: str) -> None:
        self._settings.filter_preset = key
        self._tree_view.apply_filter(key, self._search_edit.text())
        self.refresh_disk_and_summary()
        self._ctx.schedule_save()

    def _on_filter_inputs_changed(self) -> None:
        self._tree_view.apply_filter(self._current_preset(), self._search_edit.text())
        self.refresh_disk_and_summary()
        self._ctx.schedule_save()

    def _on_auto_shard_toggled(self, checked: bool) -> None:
        self._tree_view.set_auto_link_shards(checked)
        self._ctx.schedule_save()

    def _on_clear_selection(self) -> None:
        self._shard_banner.setVisible(False)
        self._tree_view.clear_selection()

    def _show_shard_banner(self, object_name: str, text: str, can_fix: bool) -> None:
        self._shard_banner.setObjectName(object_name)
        self._shard_banner.style().unpolish(self._shard_banner)
        self._shard_banner.style().polish(self._shard_banner)
        self._shard_banner_label.setText(text)
        self._fix_shards_btn.setVisible(can_fix)
        self._shard_banner.setVisible(True)

    def _on_shard_notice(self, message: str) -> None:
        self._show_shard_banner("BannerInfo", f"💡 {message}", False)

    def _on_tree_selection_changed(self) -> None:
        self._check_partial_shard_banner()
        self.refresh_disk_and_summary()
        self._update_action_buttons()

    def _check_partial_shard_banner(self) -> None:
        if not self._snapshot:
            return
        selected_paths = {e.path for e in self._tree_view.get_selected_entries()}
        warnings = validate_selected_shards(self._snapshot.files, selected_paths)
        if warnings:
            first = warnings[0]
            text = t(
                "repo.shard_incomplete",
                name=first.display_name,
                total=first.expected_total,
                selected=first.selected_count,
                groups=len(warnings),
            )
            self._show_shard_banner("BannerWarn", f"⚠️ {text}", len(first.missing_selected_paths) > 0)

    def _missing_shard_paths(self) -> list[str]:
        if not self._snapshot:
            return []
        selected_paths = {e.path for e in self._tree_view.get_selected_entries()}
        missing: list[str] = []
        for w in validate_selected_shards(self._snapshot.files, selected_paths):
            missing.extend(w.missing_selected_paths)
        return missing

    def _on_fix_missing_shards(self) -> None:
        to_check = self._missing_shard_paths()
        if to_check:
            self._tree_view.check_paths(to_check, checked=True)
            self._shard_banner.setVisible(False)
            self._log.append_log("info", lambda n=len(to_check): t("repo.log.shards_fixed", count=n))

    # ------------------------------------------------------------------ 路径与空间
    def target_dir(self) -> Path:
        repo_id = self._snapshot.repo_id if self._snapshot else self._pending_repo_id
        return resolve_target_local_dir(
            self._ctx.save_root(), repo_id=repo_id, auto_repo_subdir=self._auto_subdir_chk.isChecked()
        )

    def on_save_root_changed(self) -> None:
        """保存目录或「自动建子目录」变化：重新只读检测本地已有文件并刷新空间评估。"""
        if self._snapshot:
            target = self.target_dir()
            inspect_local_files(self._snapshot.files, local_dir=target if target.exists() else None, commit_hash=self._snapshot.commit_hash)
            self._tree_view.refresh_local_statuses()
        self.refresh_disk_and_summary()
        self._ctx.schedule_save()

    def refresh_disk_and_summary(self) -> None:
        target_dir = self.target_dir()
        target_str = normalize_display_path(target_dir)
        self._resolved_dir_label.set_full_text(t("repo.target_path", path=target_str), t("repo.target_path_tip"))
        selected = self._tree_view.get_selected_entries()
        report = evaluate_disk_space(target_dir, selected, safety_ratio=1.05)
        set_status_style(self._disk_status_label, report.level)
        self._disk_status_label.setText(report.message)

        if self._snapshot is not None:
            self._summary_label.setText(
                t(
                    "repo.summary",
                    repo=self._snapshot.repo_id,
                    total=len(self._snapshot.files),
                    total_size=format_bytes(self._snapshot.total_size),
                    visible=self._tree_view.get_visible_file_count(),
                    selected=len(selected),
                    selected_size=format_bytes(sum(f.size for f in selected)),
                )
            )

    # ------------------------------------------------------------------ 下载
    def _validate_before_download(self, entries: list[RepoFileEntry]) -> list[RepoFileEntry] | None:
        if not self._snapshot:
            show_styled_info(self, t("dl.need_repo.title"), t("dl.need_repo.body"))
            return None
        if not entries:
            show_styled_info(self, t("dl.need_files.title"), t("dl.need_files.body"))
            return None

        shard_warnings = validate_selected_shards(self._snapshot.files, {e.path for e in entries})
        if shard_warnings:
            missing_paths = self._missing_shard_paths()
            summary_lines = [
                "• " + t("dl.shards.line", name=w.display_name, total=w.expected_total, selected=w.selected_count)
                for w in shard_warnings[:5]
            ]
            buttons: list[tuple[str, str, bool]] = []
            if missing_paths:
                buttons.append(("fix", t("dl.shards.fix", count=len(missing_paths)), True))
                buttons.append(("continue", t("dl.shards.only_checked"), False))
            else:
                buttons.append(("continue", t("dl.shards.start_anyway"), True))
            buttons.append(("cancel", t("common.back"), False))
            choice = ask_styled_choice(
                self, t("dl.shards.title"), t("dl.shards.body"), buttons=buttons, detail="\n".join(summary_lines)
            )
            if choice == "cancel":
                return None
            if choice == "fix":
                self._tree_view.check_paths(missing_paths, checked=True)
                self._shard_banner.setVisible(False)
                entries = self._tree_view.get_selected_entries()

        target_dir = self.target_dir()
        report = evaluate_disk_space(target_dir, entries, safety_ratio=1.05)
        detail = t("dl.space.target", path=normalize_display_path(target_dir))
        if report.level == "blocked_insufficient":
            choice = ask_styled_choice(
                self,
                t("dl.space.insufficient_title"),
                report.message,
                buttons=[("cancel", t("dl.space.change_folder"), True), ("force", t("dl.space.force"), False)],
                detail=detail,
            )
            if choice != "force":
                return None
        elif report.level in {"warn_tight", "warn_c_drive"}:
            title = t("dl.space.tight_title") if report.level == "warn_tight" else t("dl.space.system_drive_title")
            choice = ask_styled_choice(
                self,
                title,
                report.message,
                buttons=[("continue", t("dl.space.continue"), True), ("cancel", t("dl.space.change_folder"), False)],
                detail=detail,
            )
            if choice != "continue":
                return None
        return entries

    def _on_start_clicked(self) -> None:
        checked = self._validate_before_download(self._tree_view.get_selected_entries())
        if checked is not None:
            self._launch_download(checked)

    def _on_resume_clicked(self) -> None:
        if self._snapshot is None:
            return
        entries = self._active_download_entries or self._tree_view.get_selected_entries()
        if entries:
            self._launch_download(entries)

    def _on_retry_failed_clicked(self) -> None:
        if not self._snapshot or not self._failed_paths:
            return
        failed_set = set(self._failed_paths)
        entries = [f for f in self._snapshot.files if f.path in failed_set]
        if entries:
            self._launch_download(entries)

    def _launch_download(self, entries: list[RepoFileEntry]) -> None:
        if not self._snapshot or self._dl_controller.is_running:
            return
        target_dir = self.target_dir()
        inspect_local_files(self._snapshot.files, local_dir=target_dir if target_dir.exists() else None, commit_hash=self._snapshot.commit_hash)

        self._active_download_entries = list(entries)
        self._failed_paths.clear()
        self._dl_state = "downloading"
        self._dl_stopping = False
        self._log.hide_advice_banner()
        for e in entries:
            self._tree_view.update_file_runtime_state(e.path, "pending", e.downloaded_bytes, e.size, t("tree.status.queued"))

        self._total_progress_bar.setValue(0)
        self._total_progress_bar.setFormat(t("dl.starting"))
        self._file_count_label.setText(t("dl.files_done", done=0, total=len(entries)))
        self._dl_metrics_label.setText(t("dl.metrics_starting"))

        self._dl_controller.start_download(
            repo_id=self._snapshot.repo_id,
            repo_type=self._snapshot.repo_type,
            revision=self._snapshot.revision,
            commit_hash=self._snapshot.commit_hash,
            local_dir=target_dir,
            routes=self._ctx.routes(),
            token=self._settings.get_token(),
            max_workers=self._settings.max_workers,
            max_retries=self._settings.max_retries,
            files=entries,
        )
        # 必须在 start_download 之后刷新，否则 QProcess 还没启动，暂停/取消按钮会整程禁用
        self._update_action_buttons()
        self.busy_changed.emit()

    def _on_pause_clicked(self) -> None:
        if not self._dl_controller.is_running or self._dl_stopping:
            return
        self._dl_stopping = True
        self._update_action_buttons()
        self._dl_metrics_label.setText(t("dl.pausing"))
        self._log.append_log("info", lambda: t("dl.pausing"))
        self._dl_controller.pause()

    def _on_cancel_clicked(self) -> None:
        if not self._dl_controller.is_running or self._dl_stopping:
            return
        choice = ask_styled_choice(
            self,
            t("dl.cancel.title"),
            t("dl.cancel.body"),
            buttons=[("yes", t("dl.cancel.confirm"), True), ("no", t("dl.cancel.keep"), False)],
        )
        if choice != "yes" or not self._dl_controller.is_running or self._dl_stopping:
            return
        self._dl_stopping = True
        self._update_action_buttons()
        self._dl_metrics_label.setText(t("dl.cancelling"))
        self._log.append_log("warn", lambda: t("dl.cancelling"))
        self._dl_controller.cancel()

    def _on_route_switched(self, kind: str) -> None:
        primary, fallback = self._ctx.routes()
        for route in (primary, fallback):
            if route is not None and route.kind == kind:
                self._ctx.note_route_used(route)

    def _on_dl_started(self, evt: dict[str, Any]) -> None:
        total_files = int(evt.get("total_files") or 0)
        total_bytes = int(evt.get("total_bytes") or 0)
        self._file_count_label.setText(t("dl.files_done", done=0, total=total_files))
        self._total_progress_bar.setFormat(f"0.0%  (0 B / {format_bytes(total_bytes)})")
        self._update_action_buttons()

    def _on_dl_file_state(self, evt: dict[str, Any]) -> None:
        self._tree_view.update_file_runtime_state(
            str(evt.get("path") or ""),
            str(evt.get("status") or "pending"),
            int(evt.get("downloaded_bytes") or 0),
            int(evt.get("total_bytes") or 0),
            str(evt.get("message") or ""),
        )

    def _on_dl_progress(self, evt: dict[str, Any]) -> None:
        done_files = int(evt.get("completed_files") or 0)
        total_files = int(evt.get("total_files") or 0)
        done_bytes = int(evt.get("downloaded_bytes") or 0)
        total_bytes = int(evt.get("total_bytes") or 0)
        speed_bps = float(evt.get("speed_bps") or 0.0)
        active = list(evt.get("active_files") or [])

        if total_bytes > 0:
            pct = done_bytes / total_bytes * 100.0
        else:
            pct = 100.0 if done_files == total_files and total_files > 0 else 0.0
        self._total_progress_bar.setValue(min(1000, max(0, int(pct * 10))))
        self._total_progress_bar.setFormat(f"{pct:.1f}%  ({format_bytes(done_bytes)} / {format_bytes(total_bytes)})")
        self._file_count_label.setText(t("dl.files_done", done=done_files, total=total_files))

        for item in active:
            self._tree_view.update_file_runtime_state(
                str(item.get("path") or ""), "downloading", int(item.get("done") or 0), int(item.get("total") or 0), ""
            )

        if active:
            first_name = Path(str(active[0]["path"])).name
            if len(first_name) > 28:
                first_name = first_name[:25] + "…"
            active_text = t("dl.active_many", name=first_name, count=len(active)) if len(active) > 1 else first_name
        else:
            active_text = "—"
        speed_text = f"{format_bytes(speed_bps)}/s" if speed_bps > 1 else "--"
        if not self._dl_stopping:
            self._dl_metrics_label.setText(
                t("dl.metrics", speed=speed_text, eta=format_eta(evt.get("eta_seconds")), active=active_text)
            )

    def _on_dl_finished(self, evt: dict[str, Any]) -> None:
        self._dl_stopping = False
        outcome = str(evt.get("outcome") or "completed")
        failed_list = list(evt.get("failed_files") or [])
        self._failed_paths = [str(item.get("path") or "") for item in failed_list if item.get("path")]

        if outcome == "completed":
            self._dl_state = "completed"
            self._total_progress_bar.setValue(1000)
            self._dl_metrics_label.setText(t("dl.status.completed"))
            elapsed = evt.get("elapsed_seconds", 0)
            done_path = normalize_display_path(self.target_dir())
            self._log.append_log("success", lambda sec=elapsed, p=done_path: t("dl.log.completed", seconds=sec, path=p))
        elif outcome == "paused":
            self._dl_state = "paused"
            self._dl_metrics_label.setText(t("dl.status.paused"))
            self._log.append_log("warn", lambda: t("dl.status.paused"))
        elif outcome == "cancelled":
            self._dl_state = "idle"
            self._dl_metrics_label.setText(t("dl.status.cancelled"))
            self._log.append_log("warn", lambda: t("dl.status.cancelled"))
        elif outcome == "partial_failed":
            self._dl_state = "partial_failed"
            self._dl_metrics_label.setText(t("dl.status.partial_failed", count=len(self._failed_paths)))
            if failed_list:
                first_item = dict(failed_list[0])
                first_reason = str(first_item.get("reason") or "")
                t_key = str(first_item.get("title_key") or "")
                h_key = str(first_item.get("hint_key") or "")
                adv_fmt = dict(first_item.get("fmt") or {}) if isinstance(first_item.get("fmt"), dict) else {}
                if t_key and h_key:
                    self._log.show_advice_banner(
                        lambda: t("dl.partial_failed_title"),
                        lambda tk=t_key, hk=h_key, f=adv_fmt: t("common.title_hint", title=t(tk, **f), hint=t(hk, **f)),
                    )
                elif first_reason:
                    self._log.show_advice_banner(lambda: t("dl.partial_failed_title"), first_reason)
        else:
            self._dl_state = "partial_failed"
            self._dl_metrics_label.setText(t("dl.status.crashed"))

        if self._snapshot:
            target = self.target_dir()
            inspect_local_files(self._snapshot.files, local_dir=target if target.exists() else None, commit_hash=self._snapshot.commit_hash)
            self._tree_view.clear_runtime_states()
            self._tree_view.refresh_local_statuses()
            if outcome == "partial_failed":
                for item in failed_list:
                    fpath = str(item.get("path") or "")
                    if fpath:
                        self._tree_view.update_file_runtime_state(fpath, "failed", 0, 0, str(item.get("reason") or ""))

        self.refresh_disk_and_summary()
        self._update_action_buttons()
        self.busy_changed.emit()

    def _update_action_buttons(self) -> None:
        running = self._dl_controller.is_running
        has_snapshot = self._snapshot is not None
        has_selected = bool(self._tree_view.get_selected_entries()) if has_snapshot else False
        self._start_btn.setEnabled((not running) and has_snapshot and has_selected)
        self._pause_btn.setEnabled(running and not self._dl_stopping)
        self._cancel_btn.setEnabled(running and not self._dl_stopping)
        self._resume_btn.setEnabled((not running) and self._dl_state == "paused" and bool(self._active_download_entries))
        self._retry_failed_btn.setEnabled((not running) and bool(self._failed_paths))
        self._revision_combo.setEnabled((not running) and (self._snapshot is None or self._snapshot.repo_type != "bucket"))

    def _on_open_target_folder(self) -> None:
        target = self.target_dir()
        opened = open_folder(target)
        if opened != target:
            opened_str = normalize_display_path(opened)
            self._log.append_log("info", lambda p=opened_str: t("dl.log.opened_parent", path=p))

    def shutdown(self) -> None:
        self._dl_controller.shutdown_synchronously()
