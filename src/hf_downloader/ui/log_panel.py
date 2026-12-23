"""底部可折叠实时日志面板与错误排障横幅。"""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hf_downloader.core.error_advisor import sanitize_secret_text
from hf_downloader.core.i18n import t
from hf_downloader.ui.theme import get_palette
from hf_downloader.ui.widgets import ElidedLabel

LogMessage = str | Callable[[], str]


class CollapsibleLogPanel(QWidget):
    """支持展开/收起、仅看警告错误过滤与最新状态预览的日志面板。"""

    toggled = Signal(bool)
    filter_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._expanded = True
        self._only_errors = False
        self._empty_state_key = "log.waiting"
        self._entries: list[tuple[str, str, LogMessage]] = []  # (time_str, level, str | render_fn)
        self._advice_content: tuple[LogMessage, LogMessage] | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # 标题栏
        header = QFrame()
        header.setObjectName("CardPanel")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 5, 10, 5)
        header_layout.setSpacing(8)

        self._toggle_btn = QPushButton()
        self._toggle_btn.clicked.connect(self._on_toggle_clicked)
        header_layout.addWidget(self._toggle_btn)

        self._latest_label = ElidedLabel(t("log.waiting"), elide=Qt.ElideRight)
        self._latest_label.setObjectName("MutedLabel")
        header_layout.addWidget(self._latest_label, 1)

        self._only_err_chk = QCheckBox(t("log.only_errors"))
        self._only_err_chk.toggled.connect(self._on_only_errors_toggled)
        header_layout.addWidget(self._only_err_chk)

        copy_btn = QPushButton(t("log.copy"))
        copy_btn.clicked.connect(self._copy_logs)
        self._copy_btn = copy_btn
        header_layout.addWidget(copy_btn)

        clear_btn = QPushButton(t("log.clear"))
        clear_btn.clicked.connect(self.clear_logs)
        self._clear_btn = clear_btn
        header_layout.addWidget(clear_btn)

        layout.addWidget(header)

        # 错误排障横幅（有错误时显示）
        self._advice_banner = QFrame()
        self._advice_banner.setObjectName("BannerDanger")
        self._advice_banner.setVisible(False)
        adv_layout = QHBoxLayout(self._advice_banner)
        adv_layout.setContentsMargins(10, 6, 10, 6)
        adv_layout.setSpacing(8)
        self._advice_label = QLabel("")
        self._advice_label.setWordWrap(True)
        adv_layout.addWidget(self._advice_label, 1)
        close_adv_btn = QPushButton(t("common.dismiss"))
        close_adv_btn.clicked.connect(lambda: self._advice_banner.setVisible(False))
        self._close_adv_btn = close_adv_btn
        adv_layout.addWidget(close_adv_btn)
        layout.addWidget(self._advice_banner)

        # 文本日志框
        self._text_edit = QPlainTextEdit()
        self._text_edit.setReadOnly(True)
        self._text_edit.setMaximumBlockCount(2000)
        self._text_edit.setPlaceholderText(t("log.placeholder"))
        layout.addWidget(self._text_edit, 1)
        self._refresh_toggle_text()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._rerender_all()

    def set_state(self, expanded: bool, only_errors: bool) -> None:
        self._expanded = expanded
        self._only_errors = only_errors
        self._only_err_chk.blockSignals(True)
        self._only_err_chk.setChecked(only_errors)
        self._only_err_chk.blockSignals(False)
        self._apply_expand_state()
        self._rerender_all()

    def _on_toggle_clicked(self) -> None:
        self._expanded = not self._expanded
        self._apply_expand_state()
        self.toggled.emit(self._expanded)

    def _apply_expand_state(self) -> None:
        self._text_edit.setVisible(self._expanded)
        self._refresh_toggle_text()
        if self._expanded:
            self.setMinimumHeight(130)
            self.setMaximumHeight(16777215)
        else:
            self.setMinimumHeight(40)
            self.setMaximumHeight(96 if self._advice_banner.isVisible() else 44)

    def _on_only_errors_toggled(self, checked: bool) -> None:
        self._only_errors = checked
        self._rerender_all()
        self.filter_changed.emit(checked)

    @staticmethod
    def _render_message(message: LogMessage) -> str:
        text = message() if callable(message) else str(message)
        return sanitize_secret_text(text)

    def _refresh_latest_label(self) -> None:
        if not self._entries:
            self._latest_label.set_full_text(t(self._empty_state_key))
            return
        ts, _level, msg_src = self._entries[-1]
        preview = self._render_message(msg_src).replace("\n", " ")
        self._latest_label.set_full_text(f"[{ts}] {preview}")

    def _refresh_advice_banner(self) -> None:
        if self._advice_content is None:
            return
        title_src, hint_src = self._advice_content
        title_text = self._render_message(title_src)
        hint_text = self._render_message(hint_src)
        self._advice_label.setText("⚠️ " + t("common.title_hint", title=title_text, hint=hint_text))

    def show_advice_banner(self, title: LogMessage, hint: LogMessage) -> None:
        self._advice_content = (title, hint)
        self._refresh_advice_banner()
        self._advice_banner.setVisible(True)
        self._apply_expand_state()

    def hide_advice_banner(self) -> None:
        self._advice_content = None
        self._advice_banner.setVisible(False)
        self._apply_expand_state()

    def append_log(self, level: str, message: LogMessage) -> None:
        stored: LogMessage = message if callable(message) else sanitize_secret_text(str(message))
        rendered = self._render_message(stored)
        ts = datetime.now().strftime("%H:%M:%S")
        self._entries.append((ts, level, stored))
        if len(self._entries) > 2000:
            self._entries.pop(0)

        preview = rendered.replace("\n", " ")
        self._latest_label.set_full_text(f"[{ts}] {preview}")

        self._refresh_toggle_text()

        if self._only_errors and level not in {"warn", "error"}:
            return
        self._append_formatted_line(ts, level, rendered)

    def _append_formatted_line(self, ts: str, level: str, message: str) -> None:
        palette = get_palette(self._theme)
        colors = {"success": palette["success"], "warn": palette["warn"], "error": palette["danger"]}
        tag = t(f"log.level.{level}") if level in {"info", "success", "warn", "error"} else t("log.level.info")
        color_hex = colors.get(level, palette["text"])

        cursor = self._text_edit.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color_hex))
        cursor.setCharFormat(fmt)
        cursor.insertText(f"{ts} [{tag}] {message}\n")
        self._text_edit.setTextCursor(cursor)
        self._text_edit.ensureCursorVisible()

    def _rerender_all(self) -> None:
        self._text_edit.clear()
        for ts, level, msg_src in self._entries:
            if self._only_errors and level not in {"warn", "error"}:
                continue
            self._append_formatted_line(ts, level, self._render_message(msg_src))

    def _copy_logs(self) -> None:
        lines: list[str] = []
        for ts, lvl, msg_src in self._entries:
            tag = t(f"log.level.{lvl}") if lvl in {"info", "success", "warn", "error"} else t("log.level.info")
            lines.append(f"{ts} [{tag}] {self._render_message(msg_src)}")
        QApplication.clipboard().setText("\n".join(lines))

    def clear_logs(self) -> None:
        self._entries.clear()
        self._text_edit.clear()
        self._empty_state_key = "log.cleared"
        self.hide_advice_banner()
        self._refresh_latest_label()
        self._refresh_toggle_text()

    def retranslate_ui(self) -> None:
        """原地刷新日志面板中的所有界面文案（含最新预览栏、历史日志条目与排障横幅）。"""
        self._only_err_chk.setText(t("log.only_errors"))
        self._copy_btn.setText(t("log.copy"))
        self._clear_btn.setText(t("log.clear"))
        self._close_adv_btn.setText(t("common.dismiss"))
        self._text_edit.setPlaceholderText(t("log.placeholder"))
        self._refresh_latest_label()
        self._refresh_advice_banner()
        self._refresh_toggle_text()
        self._rerender_all()

    def _refresh_toggle_text(self) -> None:
        key = "log.collapse" if self._expanded else "log.expand"
        self._toggle_btn.setText(t(key, count=len(self._entries)))

    @property
    def expanded(self) -> bool:
        return self._expanded

    @property
    def only_errors(self) -> bool:
        return self._only_errors
