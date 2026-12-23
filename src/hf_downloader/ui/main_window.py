"""主窗口外壳：顶栏（线路 / Token / 设置 / 语言 / 主题）、统一输入框、两个下载页与共享的保存目录和日志。

页面布局（从上到下，新用户顺着看就能完成一次下载）：
1. 顶栏：下载线路下拉（自动 / 官方源 / 中国大陆镜像 / 自定义）、Token 状态、设置、语言、主题。
2. 输入框：粘贴仓库链接或作者主页链接。仓库链接进入「单个仓库」页，作者主页自动进入「作者主页批量」页，
   用户不需要先想清楚该去哪个窗口。
3. 页签 + 当前页内容（文件树 / 仓库列表）与可折叠日志。
4. 底部：两个页面共用的「保存到」目录，以及当前页的下载控制卡片。

切换语言采用原地热刷新（``retranslate_ui``），不关窗、不中断正在运行的下载任务。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLocale, QPoint, QRect, QSize, QThreadPool, QTimer, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hf_downloader.core.i18n import SUPPORTED_LANGUAGES, detect_system_language, set_language, t
from hf_downloader.core.models import ParsedNamespaceInput
from hf_downloader.core.network_route import Route, RouteProbeResult
from hf_downloader.core.platform_compat import normalize_display_path
from hf_downloader.core.repo_parser import RepoInputError, parse_hub_input
from hf_downloader.core.settings_store import AppSettings, load_settings, save_settings
from hf_downloader.ui.app_context import AppContext
from hf_downloader.ui.log_panel import CollapsibleLogPanel
from hf_downloader.ui.namespace_batch_panel import NamespaceBatchPanel
from hf_downloader.ui.repo_panel import RepoPanel
from hf_downloader.ui.settings_dialog import SettingsDialog
from hf_downloader.ui.theme import build_stylesheet, load_ui_icon, load_ui_pixmap, show_styled_info
from hf_downloader.ui.worker_controller import RouteProbeWorker

GITHUB_USERNAME = "liyue2026"
GITHUB_REPO_URL = "https://github.com/liyue2026/HuggingFaceDownloader"
_PAGE_REPO, _PAGE_BATCH = 0, 1
_PAGE_KEYS = ("repo", "batch")
REPO_TYPES = ("model", "dataset", "space", "bucket")


class MainWindow(QMainWindow):
    """应用外壳：组装两个下载页，负责线路、语言、主题与界面状态持久化。"""

    def __init__(
        self,
        settings_path: Path | None = None,
        settings: AppSettings | None = None,
        load_warning: str | None = None,
    ) -> None:
        super().__init__()
        self._settings_path = settings_path
        load_warn = load_warning
        if settings is None:
            settings, load_warn = load_settings(settings_path)
        self._settings = settings
        self._is_closing = False
        self._fetch_busy = False
        self._probe_id = 0
        self._pool = QThreadPool.globalInstance()

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._persist_settings_now)
        self._save_root_timer = QTimer(self)
        self._save_root_timer.setSingleShot(True)
        self._save_root_timer.timeout.connect(self._on_save_root_settled)
        self._disk_timer = QTimer(self)
        self._disk_timer.setInterval(5000)
        self._disk_timer.timeout.connect(self._refresh_current_page_disk)

        self._log_panel = CollapsibleLogPanel()
        self._ctx = AppContext(
            settings=self._settings,
            log=self._log_panel,
            schedule_save=self._schedule_save,
            save_root=lambda: normalize_display_path(self._save_root_edit.text()),
            note_route_used=self._note_route_used,
        )
        self._build_ui()
        self._restore_state_before_show()
        self._apply_theme(self._settings.theme)

        self._log_panel.append_log("warn" if load_warn else "info", load_warn or (lambda: t("main.ready")))
        self._disk_timer.start()
        if self._settings.route_mode in {"auto", "mirror"}:
            QTimer.singleShot(400, self._start_route_probe)

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        self.setWindowTitle(f"{t('app.title')} · by {GITHUB_USERNAME}")
        app_icon = load_ui_icon("app_icon.png")
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(8)

        main_layout.addLayout(self._build_top_bar())
        main_layout.addWidget(self._build_input_card())

        # 保存目录卡片要先于两个页面创建：页面初始化时就会通过 ctx.save_root() 读它
        save_card = self._build_save_card()
        self._repo_panel = RepoPanel(self._ctx)
        self._batch_panel = NamespaceBatchPanel(self._ctx)
        for panel in (self._repo_panel, self._batch_panel):
            panel.example_requested.connect(self._on_example_requested)
            panel.busy_changed.connect(self._refresh_page_tabs)
        self._repo_panel.fetch_busy_changed.connect(self._on_fetch_busy_changed)

        main_layout.addLayout(self._build_page_tabs())

        self._pages = QStackedWidget()
        self._pages.addWidget(self._repo_panel)
        self._pages.addWidget(self._batch_panel)

        self._splitter = QSplitter(Qt.Vertical)
        self._splitter.addWidget(self._pages)
        self._splitter.addWidget(self._log_panel)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.splitterMoved.connect(lambda *_: self._schedule_save())
        self._log_panel.toggled.connect(self._on_log_toggled)
        self._log_panel.filter_changed.connect(lambda *_: self._schedule_save())
        main_layout.addWidget(self._splitter, 1)

        main_layout.addWidget(save_card)
        self._controls = QStackedWidget()
        self._controls.addWidget(self._repo_panel.controls)
        self._controls.addWidget(self._batch_panel.controls)
        main_layout.addWidget(self._controls)

    def _build_top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(8)
        brand_pix = load_ui_pixmap("app_icon.png", 28)
        if not brand_pix.isNull():
            brand_lbl = QLabel()
            brand_lbl.setPixmap(brand_pix)
            brand_lbl.setFixedSize(28, 28)
            bar.addWidget(brand_lbl)
        title = QLabel(t("app.title"))
        title.setObjectName("TitleLabel")
        self._title_lbl = title
        bar.addWidget(title)

        author_btn = QPushButton(f"@{GITHUB_USERNAME}")
        author_btn.setObjectName("AuthorBadge")
        author_btn.setIcon(load_ui_icon("btn_github.svg"))
        author_btn.setIconSize(QSize(14, 14))
        author_btn.setCursor(Qt.PointingHandCursor)
        author_btn.setToolTip(t("main.author_tip"))
        author_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_REPO_URL)))
        self._author_btn = author_btn
        bar.addWidget(author_btn)
        bar.addStretch(1)

        route_lbl = QLabel(t("route.label"))
        route_lbl.setObjectName("MutedLabel")
        self._route_lbl = route_lbl
        bar.addWidget(route_lbl)
        self._route_combo = QComboBox()
        self._route_combo.setObjectName("RouteCombo")
        self._route_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self._route_combo.activated.connect(self._on_route_combo_activated)
        bar.addWidget(self._route_combo)

        self._token_btn = QPushButton()
        self._token_btn.setObjectName("TokenPill")
        self._token_btn.setIcon(load_ui_icon("btn_token.svg"))
        self._token_btn.setIconSize(QSize(16, 16))
        self._token_btn.clicked.connect(self._open_settings_dialog)
        bar.addWidget(self._token_btn)

        settings_btn = QPushButton(t("main.settings"))
        settings_btn.setIcon(load_ui_icon("btn_settings.svg"))
        settings_btn.setIconSize(QSize(16, 16))
        settings_btn.clicked.connect(self._open_settings_dialog)
        self._settings_btn = settings_btn
        bar.addWidget(settings_btn)

        self._lang_combo = QComboBox()
        self._lang_combo.setToolTip(t("main.language_tip"))
        self._lang_combo.addItem(t("main.language_system"), "")
        for code, native in SUPPORTED_LANGUAGES:
            self._lang_combo.addItem(native, code)
        self._lang_combo.activated.connect(self._on_language_activated)
        bar.addWidget(self._lang_combo)

        self._theme_btn = QPushButton()
        self._theme_btn.setIconSize(QSize(15, 15))
        self._theme_btn.clicked.connect(self._toggle_theme)
        bar.addWidget(self._theme_btn)
        return bar

    def _build_input_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("CardPanel")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)

        self._repo_type_combo = QComboBox()
        self._repo_type_combo.setToolTip(t("input.type_tip"))
        for repo_type in REPO_TYPES:
            self._repo_type_combo.addItem(t(f"type.{repo_type}"), repo_type)
        self._repo_type_combo.currentIndexChanged.connect(self._schedule_save)
        row.addWidget(self._repo_type_combo)

        self._input_combo = QComboBox()
        self._input_combo.setObjectName("HeroInput")
        self._input_combo.setEditable(True)
        self._input_combo.setInsertPolicy(QComboBox.NoInsert)
        self._input_combo.setMinimumWidth(320)
        line_edit = self._input_combo.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText(t("input.placeholder"))
            line_edit.setClearButtonEnabled(True)
            line_edit.returnPressed.connect(self._on_fetch_clicked)
        self._input_combo.activated.connect(lambda *_: self._on_fetch_clicked())
        self._input_combo.currentTextChanged.connect(self._schedule_save)
        row.addWidget(self._input_combo, 1)

        paste_btn = QPushButton(t("input.paste"))
        paste_btn.setToolTip(t("input.paste_tip"))
        paste_btn.clicked.connect(self._on_paste_clicked)
        self._paste_btn = paste_btn
        row.addWidget(paste_btn)

        self._fetch_btn = QPushButton(t("input.fetch"))
        self._fetch_btn.setObjectName("PrimaryButton")
        self._fetch_btn.setIcon(load_ui_icon("btn_open.svg"))
        self._fetch_btn.setIconSize(QSize(16, 16))
        self._fetch_btn.clicked.connect(self._on_fetch_clicked)
        row.addWidget(self._fetch_btn)
        return card

    def _build_page_tabs(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)
        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_buttons: list[QPushButton] = []
        for index, key in enumerate(_PAGE_KEYS):
            btn = QPushButton(t(f"page.{key}"))
            btn.setObjectName("PageTab")
            btn.setCheckable(True)
            btn.setToolTip(t(f"page.{key}.tip"))
            btn.clicked.connect(lambda _checked=False, i=index: self._switch_page(i))
            self._tab_group.addButton(btn, index)
            self._tab_buttons.append(btn)
            row.addWidget(btn)
        row.addStretch(1)
        return row

    def _build_save_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("CardPanel")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        self._save_label = QLabel(t("save.label"))
        row.addWidget(self._save_label)
        self._save_root_edit = QLineEdit(normalize_display_path(self._settings.save_root))
        self._save_root_edit.setPlaceholderText(t("save.placeholder"))
        self._save_root_edit.setToolTip(t("save.tip"))
        self._save_root_edit.textChanged.connect(lambda *_: self._save_root_timer.start(300))
        self._save_root_edit.editingFinished.connect(self._normalize_save_root_input)
        row.addWidget(self._save_root_edit, 1)
        browse_btn = QPushButton(t("save.browse"))
        browse_btn.setIcon(load_ui_icon("btn_folder.png"))
        browse_btn.setIconSize(QSize(17, 17))
        browse_btn.clicked.connect(self._on_browse_save_root)
        self._browse_btn = browse_btn
        row.addWidget(browse_btn)
        return card

    def _restore_state_before_show(self) -> None:
        s = self._settings
        self.resize(s.window_width, s.window_height)
        if s.window_x is not None and s.window_y is not None:
            pos = QPoint(int(s.window_x), int(s.window_y))
            if any(screen.availableGeometry().intersects(QRect(pos, self.size())) for screen in QApplication.screens()):
                self.move(pos)
        if s.window_maximized:
            self.setWindowState(self.windowState() | Qt.WindowMaximized)

        self._repo_type_combo.blockSignals(True)
        self._repo_type_combo.setCurrentIndex(max(0, self._repo_type_combo.findData(s.repo_type)))
        self._repo_type_combo.blockSignals(False)
        self._reload_input_history(s.last_repo_input)

        self._save_root_edit.blockSignals(True)
        self._save_root_edit.setText(normalize_display_path(s.save_root))
        self._save_root_edit.blockSignals(False)
        self._repo_panel.on_save_root_changed()
        self._batch_panel.on_save_root_changed()

        self._lang_combo.setCurrentIndex(max(0, self._lang_combo.findData(s.language)))
        self._refresh_route_combo()
        self._refresh_token_pill()

        self._log_panel.set_state(s.log_expanded, s.log_only_errors)
        if len(s.main_splitter_sizes) == 2:
            self._splitter.setSizes(s.main_splitter_sizes)
        self._switch_page(_PAGE_KEYS.index(s.active_page) if s.active_page in _PAGE_KEYS else _PAGE_REPO)

    def _reload_input_history(self, text: str) -> None:
        self._input_combo.blockSignals(True)
        self._input_combo.clear()
        for item in self._settings.recent_repos:
            self._input_combo.addItem(item)
        self._input_combo.setEditText(text)
        self._input_combo.blockSignals(False)

    # ------------------------------------------------------------------ 页面
    def _switch_page(self, index: int) -> None:
        self._pages.setCurrentIndex(index)
        self._controls.setCurrentIndex(index)
        self._tab_buttons[index].setChecked(True)
        self._settings.active_page = _PAGE_KEYS[index]
        # 作者批量页懒加载：第一次切过去时重新列举上次打开的作者
        if index == _PAGE_BATCH and not self._batch_panel.namespace and self._settings.batch_namespace:
            self._batch_panel.load_namespace(self._settings.batch_namespace)
        self._refresh_page_tabs()
        self._schedule_save()

    def _refresh_page_tabs(self) -> None:
        for index, (btn, panel) in enumerate(zip(self._tab_buttons, (self._repo_panel, self._batch_panel))):
            text = t(f"page.{_PAGE_KEYS[index]}")
            btn.setText(t("page.busy_suffix", page=text) if panel.is_busy else text)

    def _refresh_current_page_disk(self) -> None:
        if self._pages.currentIndex() == _PAGE_REPO:
            self._repo_panel.refresh_disk_and_summary()
        else:
            self._batch_panel.on_save_root_changed()

    # ------------------------------------------------------------------ 输入
    def _on_example_requested(self, value: str) -> None:
        self._input_combo.setEditText(value)
        self._on_fetch_clicked()

    def _on_paste_clicked(self) -> None:
        clip_text = QApplication.clipboard().text().strip()
        if clip_text:
            self._input_combo.setEditText(clip_text)
            self._on_fetch_clicked()

    def _on_fetch_busy_changed(self, busy: bool) -> None:
        self._fetch_busy = busy
        self._fetch_btn.setEnabled(not busy)
        self._fetch_btn.setText(t("input.fetching") if busy else t("input.fetch"))

    def _on_fetch_clicked(self) -> None:
        raw_text = self._input_combo.currentText()
        default_type = str(self._repo_type_combo.currentData() or "model")
        try:
            parsed = parse_hub_input(raw_text, default_repo_type=default_type)
        except RepoInputError as exc:
            show_styled_info(self, t("input.error_title"), str(exc))
            return

        if isinstance(parsed, ParsedNamespaceInput):
            self._open_namespace(parsed.namespace)
            return

        if self._repo_panel.is_busy:
            show_styled_info(self, t("main.repo_busy.title"), t("main.repo_busy.body"))
            self._switch_page(_PAGE_REPO)
            return
        self._repo_type_combo.setCurrentIndex(max(0, self._repo_type_combo.findData(parsed.repo_type)))
        self._remember_input(parsed.repo_id)
        self._switch_page(_PAGE_REPO)
        self._repo_panel.fetch(parsed)

    def _open_namespace(self, namespace: str) -> None:
        panel = self._batch_panel
        if panel.is_busy and panel.namespace != namespace:
            show_styled_info(
                self, t("main.batch_busy.title"), t("main.batch_busy.body", current=panel.namespace, new=namespace)
            )
            self._switch_page(_PAGE_BATCH)
            return
        self._remember_input(namespace)
        self._log_panel.append_log("info", lambda a=namespace: t("main.log.author_detected", author=a))
        self._switch_page(_PAGE_BATCH)
        panel.load_namespace(namespace)

    def _remember_input(self, text: str) -> None:
        self._settings.record_recent_repo(text)
        self._reload_input_history(text)
        self._schedule_save()

    # ------------------------------------------------------------------ 保存目录
    def _normalize_save_root_input(self) -> None:
        raw = self._save_root_edit.text()
        normalized = normalize_display_path(raw)
        if normalized and normalized != raw:
            self._save_root_edit.blockSignals(True)
            self._save_root_edit.setText(normalized)
            self._save_root_edit.blockSignals(False)

    def _on_browse_save_root(self) -> None:
        current = normalize_display_path(self._save_root_edit.text()) or normalize_display_path(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, t("save.dialog_title"), current)
        if chosen:
            normalized = normalize_display_path(chosen)
            self._save_root_edit.blockSignals(True)
            self._save_root_edit.setText(normalized)
            self._save_root_edit.blockSignals(False)
            self._save_root_timer.stop()
            self._on_save_root_settled()

    def _on_save_root_settled(self) -> None:
        if not self._save_root_edit.hasFocus():
            self._normalize_save_root_input()
        self._repo_panel.on_save_root_changed()
        self._batch_panel.on_save_root_changed()
        self._schedule_save()

    # ------------------------------------------------------------------ 线路
    def _route_name(self, kind: str) -> str:
        if kind == "custom":
            return t("route.name.custom_with", endpoint=self._settings.custom_endpoint or "—")
        return t(f"route.name.{kind}")

    def _refresh_route_combo(self) -> None:
        s = self._settings
        combo = self._route_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(t("route.combo.auto", current=t(f"route.short.{s.auto_route_choice}")), "auto")
        combo.addItem(t("route.option.official"), "official")
        combo.addItem(t("route.option.mirror"), "mirror")
        custom_text = (
            t("route.name.custom_with", endpoint=s.custom_endpoint) if s.custom_endpoint else t("route.combo.custom_setup")
        )
        combo.addItem(custom_text, "custom")
        for index, key in enumerate(("auto", "official", "mirror", "custom")):
            combo.setItemData(index, t(f"route.option.{key}.tip"), Qt.ToolTipRole)
        combo.setCurrentIndex(max(0, combo.findData(s.route_mode)))
        combo.setToolTip(t(f"route.option.{s.route_mode}.tip"))
        combo.blockSignals(False)

    def _on_route_combo_activated(self, index: int) -> None:
        mode = str(self._route_combo.itemData(index) or "auto")
        if mode == "custom" and not self._settings.custom_endpoint:
            self._refresh_route_combo()
            self._open_settings_dialog()
            return
        if mode == self._settings.route_mode:
            return
        self._settings.route_mode = mode
        self._after_network_settings_changed()

    def _after_network_settings_changed(self) -> None:
        self._refresh_route_combo()
        self._refresh_token_pill()
        self._persist_settings_now()
        self._log_panel.hide_advice_banner()
        mode = self._settings.route_mode
        custom_ep = self._settings.custom_endpoint

        def _route_changed_msg(m: str = mode, ep: str = custom_ep) -> str:
            if m == "auto":
                name = t("route.name.auto")
            elif m == "custom":
                name = t("route.name.custom_with", endpoint=ep or "—")
            else:
                name = t(f"route.name.{m}")
            return t("route.log.changed", name=name)

        self._log_panel.append_log("info", _route_changed_msg)
        if self._repo_panel.is_busy or self._batch_panel.is_busy:
            self._log_panel.append_log("warn", lambda: t("route.log.next_download"))
        if self._settings.route_mode in {"auto", "mirror"}:
            self._start_route_probe()

    def _note_route_used(self, route: Route) -> None:
        """请求实际在哪条线路上成功：自动模式下记住它，下次直接先走这条。"""
        s = self._settings
        if s.route_mode != "auto" or route.kind not in {"official", "mirror"} or route.kind == s.auto_route_choice:
            return
        s.auto_route_choice = route.kind
        self._refresh_route_combo()
        self._log_panel.append_log("info", lambda k=route.kind: t("route.log.learned", name=t(f"route.name.{k}")))
        self._schedule_save()

    def _start_route_probe(self) -> None:
        if self._is_closing:
            return
        self._probe_id += 1
        worker = RouteProbeWorker(
            self._probe_id, self._settings.proxy_mode, self._settings.proxy_url, token=self._settings.get_token()
        )
        worker.signals.done.connect(self._on_route_probe_done)
        self._pool.start(worker)
        self._log_panel.append_log("info", lambda: t("route.log.probing"))

    def _on_route_probe_done(self, probe_id: int, result: RouteProbeResult) -> None:
        if self._is_closing or probe_id != self._probe_id:
            return
        s = self._settings

        def _probe_detail(res: RouteProbeResult = result) -> str:
            official = (
                t("route.probe.official_ok", ms=res.official_ms) if res.official_ok else t("route.probe.official_fail")
            )
            mirror = t(f"route.probe.mirror.{res.mirror_status}", host=res.cdn_host or "CDN")
            return t("route.probe.detail", official=official, mirror=mirror)

        if s.route_mode == "auto":
            s.auto_route_choice = result.choice
            self._refresh_route_combo()
            self._schedule_save()
            self._log_panel.append_log(
                "success",
                lambda r=result: t("route.log.auto_chosen", name=t(f"route.name.{r.choice}"), detail=_probe_detail(r)),
            )
        elif s.route_mode == "mirror":
            # 手动选了镜像：只提醒，不擅自改线路
            if result.mirror_status == "direct_ok":
                self._log_panel.append_log("success", _probe_detail)
            else:
                key = f"route.warn.{result.mirror_status}"
                host = result.cdn_host or "CDN"
                self._log_panel.show_advice_banner(
                    lambda k=key: t(f"{k}.title"),
                    lambda k=key, h=host: t(f"{k}.hint", host=h),
                )
                self._log_panel.append_log("warn", _probe_detail)

    # ------------------------------------------------------------------ 设置 / Token / 语言 / 主题
    def _refresh_token_pill(self) -> None:
        has_token = bool(self._settings.get_token())
        self._token_btn.setText(t("token.pill.set") if has_token else t("token.pill.unset"))
        self._token_btn.setToolTip(t("token.pill.tip"))
        self._token_btn.setProperty("configured", "true" if has_token else "false")
        self._token_btn.style().unpolish(self._token_btn)
        self._token_btn.style().polish(self._token_btn)

    def _open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self._settings, self)
        if dlg.exec() == SettingsDialog.Accepted:
            self._after_network_settings_changed()

    def _on_language_activated(self, index: int) -> None:
        code = str(self._lang_combo.itemData(index) or "")
        if code == self._settings.language:
            return
        self._settings.language = code
        effective = code or detect_system_language(QLocale.system().uiLanguages())
        set_language(effective)
        self.retranslate_ui()
        self._apply_theme(self._settings.theme)
        self._persist_settings_now()

    def retranslate_ui(self) -> None:
        """原地刷新主窗口与所有子页面的界面文案，不关窗、不打断下载。"""
        self.setWindowTitle(f"{t('app.title')} · by {GITHUB_USERNAME}")
        self._title_lbl.setText(t("app.title"))
        self._author_btn.setToolTip(t("main.author_tip"))
        self._route_lbl.setText(t("route.label"))
        self._settings_btn.setText(t("main.settings"))
        self._lang_combo.setToolTip(t("main.language_tip"))
        self._lang_combo.blockSignals(True)
        self._lang_combo.setItemText(0, t("main.language_system"))
        self._lang_combo.blockSignals(False)
        self._refresh_route_combo()
        self._refresh_token_pill()
        self._theme_btn.setText(t("theme.to_light") if self._settings.theme == "dark" else t("theme.to_dark"))

        self._repo_type_combo.setToolTip(t("input.type_tip"))
        self._repo_type_combo.blockSignals(True)
        for idx, repo_type in enumerate(REPO_TYPES):
            self._repo_type_combo.setItemText(idx, t(f"type.{repo_type}"))
        self._repo_type_combo.blockSignals(False)
        line_edit = self._input_combo.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText(t("input.placeholder"))
        self._paste_btn.setText(t("input.paste"))
        self._paste_btn.setToolTip(t("input.paste_tip"))
        self._fetch_btn.setText(t("input.fetching") if self._fetch_busy else t("input.fetch"))

        for key, btn in zip(_PAGE_KEYS, self._tab_buttons):
            btn.setToolTip(t(f"page.{key}.tip"))
        self._refresh_page_tabs()

        self._save_label.setText(t("save.label"))
        self._save_root_edit.setPlaceholderText(t("save.placeholder"))
        self._save_root_edit.setToolTip(t("save.tip"))
        self._browse_btn.setText(t("save.browse"))

        self._log_panel.retranslate_ui()
        self._repo_panel.retranslate_ui()
        self._batch_panel.retranslate_ui()

    def _apply_theme(self, theme: str) -> None:
        self._settings.theme = theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_stylesheet(theme))
        self._repo_panel.set_theme(theme)
        self._log_panel.set_theme(theme)
        self._theme_btn.setText(t("theme.to_light") if theme == "dark" else t("theme.to_dark"))
        self._theme_btn.setIcon(load_ui_icon("btn_sun.svg" if theme == "dark" else "btn_moon.svg"))

    def _toggle_theme(self) -> None:
        self._apply_theme("light" if self._settings.theme == "dark" else "dark")
        self._schedule_save()

    # ------------------------------------------------------------------ 日志与持久化
    def _on_log_toggled(self, expanded: bool) -> None:
        self._settings.log_expanded = expanded
        if not expanded:
            total = max(300, self._splitter.height())
            self._splitter.setSizes([max(200, total - 44), 44])
        else:
            sizes = self._settings.main_splitter_sizes
            self._splitter.setSizes(sizes if len(sizes) == 2 and sizes[1] >= 120 else [420, 170])
        self._schedule_save()

    def _schedule_save(self) -> None:
        self._save_timer.start(350)

    def _collect_settings_from_ui(self) -> None:
        s = self._settings
        s.repo_type = str(self._repo_type_combo.currentData() or "model")
        s.last_repo_input = self._input_combo.currentText().strip()
        s.save_root = normalize_display_path(self._save_root_edit.text()) or normalize_display_path(s.save_root)
        s.log_expanded = self._log_panel.expanded
        s.log_only_errors = self._log_panel.only_errors
        if s.log_expanded:
            sizes = self._splitter.sizes()
            if len(sizes) == 2 and sum(sizes) > 0:
                s.main_splitter_sizes = sizes
        self._repo_panel.collect_settings()
        s.window_maximized = bool(self.isMaximized())
        if not s.window_maximized:
            s.window_width = max(860, self.width())
            s.window_height = max(620, self.height())
            s.window_x = self.x()
            s.window_y = self.y()

    def _persist_settings_now(self) -> None:
        self._collect_settings_from_ui()
        try:
            save_settings(self._settings, path=self._settings_path)
        except Exception as exc:
            self._log_panel.append_log("warn", lambda e=str(exc): t("main.save_failed", error=e))

    def closeEvent(self, event: QCloseEvent) -> None:
        self._is_closing = True
        self._disk_timer.stop()
        self._save_timer.stop()
        self._save_root_timer.stop()
        self._batch_panel.shutdown()
        self._persist_settings_now()
        self._repo_panel.shutdown()
        super().closeEvent(event)
