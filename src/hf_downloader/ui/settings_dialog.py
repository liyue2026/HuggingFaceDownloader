"""设置对话框：下载线路、Access Token、代理与下载引擎参数。

主窗口顶栏已经有线路下拉框，这里保留同样的四个选项，额外放自定义地址、代理和高级参数，
让「常用的在外面一眼可见，少用的收在设置里」。
"""

from __future__ import annotations

from PySide6.QtCore import QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hf_downloader.core.i18n import t
from hf_downloader.core.network_route import build_routes
from hf_downloader.core.repo_parser import detect_system_proxies
from hf_downloader.core.settings_store import AppSettings
from hf_downloader.ui.widgets import set_status_style
from hf_downloader.ui.worker_controller import ConnectionTestWorker

TOKEN_PAGE_URL = "https://huggingface.co/settings/tokens"
_ROUTE_IDS = ("auto", "official", "mirror", "custom")
_PROXY_IDS = ("system", "none", "manual")


class SettingsDialog(QDialog):
    """下载线路、Token、代理与引擎参数设置。保存时直接写回传入的 ``AppSettings``。"""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("settings.title"))
        self.setModal(True)
        self.setMinimumWidth(620)
        self._settings = settings
        self._pool = QThreadPool.globalInstance()
        self._build_ui()
        self._load_from_settings()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # 1. 下载线路
        route_group = QGroupBox(t("settings.route.group"))
        route_layout = QVBoxLayout(route_group)
        route_layout.setSpacing(6)
        self._route_group = QButtonGroup(self)
        self._route_radios: dict[str, QRadioButton] = {}
        for idx, key in enumerate(_ROUTE_IDS):
            rb = QRadioButton(t(f"route.option.{key}"))
            rb.setToolTip(t(f"route.option.{key}.tip"))
            self._route_group.addButton(rb, idx)
            self._route_radios[key] = rb
            if key == "custom":
                row = QHBoxLayout()
                row.addWidget(rb)
                self._custom_ep_edit = QLineEdit()
                self._custom_ep_edit.setPlaceholderText("https://your-mirror.example.com")
                row.addWidget(self._custom_ep_edit, 1)
                route_layout.addLayout(row)
            else:
                route_layout.addWidget(rb)
        route_tip = QLabel(t("settings.route.tip"))
        route_tip.setObjectName("MutedLabel")
        route_tip.setWordWrap(True)
        route_layout.addWidget(route_tip)
        root.addWidget(route_group)

        # 2. Access Token
        tk_group = QGroupBox(t("settings.token.group"))
        tk_layout = QVBoxLayout(tk_group)
        tk_layout.setSpacing(6)
        tk_row = QHBoxLayout()
        self._token_edit = QLineEdit()
        self._token_edit.setEchoMode(QLineEdit.Password)
        self._token_edit.setPlaceholderText(t("settings.token.placeholder"))
        tk_row.addWidget(self._token_edit, 1)
        self._toggle_tk_btn = QPushButton(t("settings.token.show"))
        self._toggle_tk_btn.setCheckable(True)
        self._toggle_tk_btn.toggled.connect(self._on_toggle_token_vis)
        tk_row.addWidget(self._toggle_tk_btn)
        clear_tk_btn = QPushButton(t("settings.token.clear"))
        clear_tk_btn.clicked.connect(self._token_edit.clear)
        tk_row.addWidget(clear_tk_btn)
        get_tk_btn = QPushButton(t("settings.token.get"))
        get_tk_btn.setToolTip(TOKEN_PAGE_URL)
        get_tk_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(TOKEN_PAGE_URL)))
        tk_row.addWidget(get_tk_btn)
        tk_layout.addLayout(tk_row)
        tk_tip = QLabel(t("settings.token.tip"))
        tk_tip.setObjectName("MutedLabel")
        tk_tip.setWordWrap(True)
        tk_layout.addWidget(tk_tip)
        root.addWidget(tk_group)

        # 3. 代理（中国大陆镜像固定直连，不受这里影响）
        px_group = QGroupBox(t("settings.proxy.group"))
        px_layout = QVBoxLayout(px_group)
        px_layout.setSpacing(6)
        sys_proxies = detect_system_proxies()
        sys_desc = ", ".join(f"{k}={v}" for k, v in sys_proxies.items()) if sys_proxies else t("settings.proxy.none_detected")
        self._proxy_group = QButtonGroup(self)
        self._proxy_radios: dict[str, QRadioButton] = {}
        for idx, key in enumerate(_PROXY_IDS):
            rb = QRadioButton(t(f"settings.proxy.{key}", detected=sys_desc))
            self._proxy_group.addButton(rb, idx)
            self._proxy_radios[key] = rb
            if key == "manual":
                row = QHBoxLayout()
                row.addWidget(rb)
                self._proxy_edit = QLineEdit()
                self._proxy_edit.setPlaceholderText("http://127.0.0.1:7890  /  socks5://127.0.0.1:1080")
                row.addWidget(self._proxy_edit, 1)
                px_layout.addLayout(row)
            else:
                px_layout.addWidget(rb)
        px_tip = QLabel(t("settings.proxy.tip"))
        px_tip.setObjectName("MutedLabel")
        px_tip.setWordWrap(True)
        px_layout.addWidget(px_tip)
        root.addWidget(px_group)

        # 4. 下载引擎
        eng_group = QGroupBox(t("settings.engine.group"))
        eng_form = QFormLayout(eng_group)
        eng_form.setSpacing(8)
        self._workers_spin = QSpinBox()
        self._workers_spin.setRange(1, 8)
        self._workers_spin.setToolTip(t("settings.engine.workers_tip"))
        eng_form.addRow(t("settings.engine.workers"), self._workers_spin)
        self._retries_spin = QSpinBox()
        self._retries_spin.setRange(0, 10)
        self._retries_spin.setToolTip(t("settings.engine.retries_tip"))
        eng_form.addRow(t("settings.engine.retries"), self._retries_spin)
        self._xet_combo = QComboBox()
        for key in ("auto", "enabled", "disabled"):
            self._xet_combo.addItem(t(f"settings.xet.{key}"), key)
        eng_form.addRow(t("settings.engine.xet"), self._xet_combo)
        xet_tip = QLabel(t("settings.xet.tip"))
        xet_tip.setObjectName("MutedLabel")
        xet_tip.setWordWrap(True)
        eng_form.addRow("", xet_tip)
        root.addWidget(eng_group)

        # 连通性测试
        test_row = QHBoxLayout()
        self._test_btn = QPushButton(t("settings.test"))
        self._test_btn.clicked.connect(self._on_test_connection)
        test_row.addWidget(self._test_btn)
        self._test_result_label = QLabel(t("settings.test_hint"))
        self._test_result_label.setObjectName("MutedLabel")
        self._test_result_label.setWordWrap(True)
        test_row.addWidget(self._test_result_label, 1)
        root.addLayout(test_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton(t("common.cancel"))
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(t("settings.save"))
        save_btn.setObjectName("PrimaryButton")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        self._route_group.idToggled.connect(self._sync_input_enablement)
        self._proxy_group.idToggled.connect(self._sync_input_enablement)

    def _load_from_settings(self) -> None:
        s = self._settings
        self._route_radios.get(s.route_mode, self._route_radios["auto"]).setChecked(True)
        self._custom_ep_edit.setText(s.custom_endpoint)
        self._token_edit.setText(s.get_token())
        self._proxy_radios.get(s.proxy_mode, self._proxy_radios["system"]).setChecked(True)
        self._proxy_edit.setText(s.proxy_url)
        self._workers_spin.setValue(s.max_workers)
        self._retries_spin.setValue(s.max_retries)
        self._xet_combo.setCurrentIndex(max(0, self._xet_combo.findData(s.xet_mode)))
        self._sync_input_enablement()

    def _sync_input_enablement(self, *_: object) -> None:
        self._custom_ep_edit.setEnabled(self._route_radios["custom"].isChecked())
        self._proxy_edit.setEnabled(self._proxy_radios["manual"].isChecked())

    def _on_toggle_token_vis(self, checked: bool) -> None:
        self._token_edit.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
        self._toggle_tk_btn.setText(t("settings.token.hide") if checked else t("settings.token.show"))

    def _form_route_mode(self) -> str:
        return _ROUTE_IDS[max(0, self._route_group.checkedId())]

    def _form_proxy_mode(self) -> str:
        return _PROXY_IDS[max(0, self._proxy_group.checkedId())]

    def _on_test_connection(self) -> None:
        routes = build_routes(
            self._form_route_mode(),
            auto_choice=self._settings.auto_route_choice,
            custom_endpoint=self._custom_ep_edit.text(),
            proxy_mode=self._form_proxy_mode(),
            proxy_url=self._proxy_edit.text().strip(),
            xet_mode=str(self._xet_combo.currentData() or "auto"),
        )
        self._test_btn.setEnabled(False)
        self._test_result_label.setText(t("settings.testing"))
        set_status_style(self._test_result_label, "muted")
        worker = ConnectionTestWorker(routes, token=self._token_edit.text().strip())
        worker.signals.done.connect(self._on_test_done)
        self._pool.start(worker)

    def _on_test_done(self, ok: bool, message: str) -> None:
        self._test_btn.setEnabled(True)
        set_status_style(self._test_result_label, "ok" if ok else "blocked_insufficient")
        self._test_result_label.setText(message)

    def _on_save(self) -> None:
        s = self._settings
        s.route_mode = self._form_route_mode()
        custom_ep = self._custom_ep_edit.text().strip().rstrip("/")
        if custom_ep:
            s.custom_endpoint = custom_ep
        elif s.route_mode == "custom":
            s.route_mode = "auto"  # 选了自定义却没填地址，退回自动线路，避免静默连到官方源
        s.set_token(self._token_edit.text().strip())
        s.proxy_mode = self._form_proxy_mode()
        s.proxy_url = self._proxy_edit.text().strip()
        s.max_workers = int(self._workers_spin.value())
        s.max_retries = int(self._retries_spin.value())
        s.xet_mode = str(self._xet_combo.currentData() or "auto")
        self.accept()
