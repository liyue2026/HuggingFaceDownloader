"""桌面界面二次元暖心工坊主题样式表、素材加载与统一样式弹窗工具。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

from hf_downloader.core.i18n import language_font_family, t
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

# 浅色：「樱花奶茶」暖粉白系
LIGHT_PALETTE = {
    "bg": "#fff7f9",
    "surface": "#ffffff",
    "surface_alt": "#fef0f4",
    "border": "#f2d5df",
    "text": "#2d2233",
    "text_muted": "#7c677f",
    "accent": "#e85d8a",
    "accent_hover": "#d64878",
    "accent_text": "#ffffff",
    "success": "#16a374",
    "success_bg": "#e6f9f2",
    "warn": "#d97706",
    "warn_bg": "#fff6e5",
    "danger": "#e11d48",
    "danger_bg": "#ffe8ee",
    "input_bg": "#fffdfd",
    "tree_alt": "#fff9fb",
    "selection": "#ffdce9",
    "scrollbar_thumb": "#e2b8c8",
    "scrollbar_thumb_hover": "#e85d8a",
}

# 深色：「星空莓果夜」柔和暮紫粉系
DARK_PALETTE = {
    "bg": "#16121f",
    "surface": "#1f192b",
    "surface_alt": "#2a223a",
    "border": "#3d3154",
    "text": "#f8f1f7",
    "text_muted": "#b2a1c4",
    "accent": "#ec5b8c",
    "accent_hover": "#f472a1",
    "accent_text": "#ffffff",
    "success": "#34d399",
    "success_bg": "#132c26",
    "warn": "#fbbf24",
    "warn_bg": "#2e2416",
    "danger": "#fb7185",
    "danger_bg": "#341825",
    "input_bg": "#14101d",
    "tree_alt": "#1b1626",
    "selection": "#3f264f",
    "scrollbar_thumb": "#4c3d66",
    "scrollbar_thumb_hover": "#ec5b8c",
}


def get_palette(theme: str) -> dict[str, str]:
    """根据主题名称返回对应颜色字典。"""
    return LIGHT_PALETTE if theme == "light" else DARK_PALETTE


_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
# 勾选框图标随包分发（PyInstaller spec 已把 ui/assets 打入）；QSS 的 url() 需要正斜杠绝对路径
_ASSET_URL = _ASSETS_DIR.as_posix()


def asset_path(name: str) -> Path:
    """返回随界面分发的图标或插画素材路径。"""
    return _ASSETS_DIR / name


def load_ui_icon(name: str) -> QIcon:
    """安全加载界面按钮图标；文件缺失时返回空 QIcon 避免启动崩溃。"""
    path = asset_path(name)
    return QIcon(str(path)) if path.is_file() else QIcon()


def load_ui_pixmap(name: str, max_size: int) -> QPixmap:
    """按目标尺寸高清等比缩放界面图片素材。"""
    path = asset_path(name)
    if not path.is_file():
        return QPixmap()
    pix = QPixmap(str(path))
    if pix.isNull():
        return QPixmap()
    return pix.scaled(max_size, max_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def build_stylesheet(theme: str, font_family: str | None = None) -> str:
    """生成全局一致的 Qt6 QSS 样式表；字体按界面语言选择（见 i18n.language_font_family）。"""
    p = get_palette(theme)
    family = font_family or language_font_family()
    return f"""
    QMainWindow, QDialog, QWidget {{
        background-color: {p["bg"]};
        color: {p["text"]};
        font-family: {family};
        font-size: 13px;
    }}
    QToolTip {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
        padding: 4px 8px;
    }}
    QFrame#CardPanel {{
        background-color: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 12px;
    }}
    QFrame#EmptyStateCard {{
        background-color: {p["surface_alt"]};
        border: 1px solid {p["border"]};
        border-radius: 14px;
    }}
    QFrame#BannerInfo {{
        background-color: {p["surface_alt"]};
        border: 1px solid {p["border"]};
        border-radius: 10px;
    }}
    QFrame#BannerWarn {{
        background-color: {p["warn_bg"]};
        border: 1px solid {p["warn"]};
        border-radius: 10px;
    }}
    QFrame#BannerDanger {{
        background-color: {p["danger_bg"]};
        border: 1px solid {p["danger"]};
        border-radius: 10px;
    }}
    QLabel {{
        background: transparent;
        color: {p["text"]};
    }}
    QLabel#MutedLabel {{
        color: {p["text_muted"]};
        font-size: 12px;
    }}
    QLabel#TitleLabel {{
        font-size: 15px;
        font-weight: 700;
    }}
    QLabel#MascotCredit {{
        font-size: 11.5px;
        font-weight: 600;
        color: {p["text_muted"]};
        background-color: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 10px;
        padding: 2px 10px;
    }}
    QLabel#PillBadge {{
        background-color: {p["surface_alt"]};
        border: 1px solid {p["border"]};
        border-radius: 11px;
        padding: 3px 10px;
        font-size: 12px;
        color: {p["text"]};
    }}
    QLabel#StatusOk {{
        color: {p["success"]};
        font-weight: 600;
    }}
    QLabel#StatusWarn {{
        color: {p["warn"]};
        font-weight: 600;
    }}
    QLabel#StatusDanger {{
        color: {p["danger"]};
        font-weight: 600;
    }}
    QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 9px;
        padding: 5px 10px;
        selection-background-color: {p["accent"]};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
        border: 1px solid {p["accent"]};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
        selection-background-color: {p["selection"]};
    }}
    QPushButton {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 9px;
        padding: 5px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        border-color: {p["accent"]};
        background-color: {p["selection"]};
    }}
    QPushButton:disabled {{
        color: {p["text_muted"]};
        background-color: {p["surface"]};
        border-color: {p["border"]};
    }}
    QPushButton#PrimaryButton {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ec5b8c, stop:1 #f472b6);
        color: {p["accent_text"]};
        border: 1px solid {p["accent"]};
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #d64878, stop:1 #e85d9f);
        border-color: {p["accent_hover"]};
    }}
    QPushButton#PrimaryButton:disabled {{
        background: {p["surface_alt"]};
        color: {p["text_muted"]};
        border-color: {p["border"]};
    }}
    QPushButton#DangerButton {{
        background-color: {p["danger_bg"]};
        color: {p["danger"]};
        border: 1px solid {p["danger"]};
    }}
    QPushButton#DangerButton:hover {{
        background-color: {p["danger"]};
        color: #ffffff;
    }}
    QPushButton#AuthorBadge {{
        background-color: {p["surface_alt"]};
        color: {p["accent"]};
        border: 1px solid {p["border"]};
        border-radius: 12px;
        padding: 3px 10px;
        font-size: 12px;
        font-weight: 700;
    }}
    QPushButton#AuthorBadge:hover {{
        border-color: {p["accent"]};
        background-color: {p["selection"]};
    }}
    QPushButton#PageTab {{
        background-color: transparent;
        color: {p["text_muted"]};
        border: none;
        border-bottom: 2px solid transparent;
        border-radius: 0;
        padding: 6px 14px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#PageTab:hover {{
        color: {p["text"]};
    }}
    QPushButton#PageTab:checked {{
        color: {p["accent"]};
        border-bottom: 2px solid {p["accent"]};
    }}
    QPushButton#ExampleChip {{
        background-color: {p["surface"]};
        color: {p["accent"]};
        border: 1px solid {p["border"]};
        border-radius: 13px;
        padding: 5px 12px;
        font-family: "SF Mono", "Menlo", "Cascadia Mono", "Consolas", monospace;
        font-size: 12px;
    }}
    QPushButton#ExampleChip:hover {{
        border-color: {p["accent"]};
        background-color: {p["selection"]};
    }}
    QPushButton#TokenPill {{
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 12px;
    }}
    QPushButton#TokenPill[configured="true"] {{
        color: {p["success"]};
        border-color: {p["success"]};
    }}
    QComboBox#RouteCombo {{
        border-radius: 13px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
    }}
    QWidget#EmptyState {{
        background-color: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 14px;
    }}
    QWidget#EmptyStateBody, QWidget#EmptyState QLabel {{
        background-color: transparent;
    }}
    QWidget#EmptyState QLabel#MascotCredit {{
        background-color: {p["surface"]};
    }}
    QLabel#EmptyTitle {{
        font-size: 17px;
        font-weight: 700;
    }}
    QLabel#StepLabel {{
        color: {p["text_muted"]};
        font-size: 13px;
    }}
    QComboBox#HeroInput {{
        font-size: 14px;
        padding: 7px 12px;
        border-radius: 10px;
    }}
    QPushButton#FilterPill {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 12px;
    }}
    QPushButton#FilterPill:checked {{
        background-color: {p["accent"]};
        color: {p["accent_text"]};
        border-color: {p["accent"]};
        font-weight: 600;
    }}
    QCheckBox, QRadioButton {{
        background: transparent;
        spacing: 6px;
    }}
    QCheckBox::indicator, QTreeView::indicator {{
        width: 14px;
        height: 14px;
        border: 1px solid {p["text_muted"]};
        border-radius: 4px;
        background-color: {p["input_bg"]};
    }}
    QCheckBox::indicator:hover, QTreeView::indicator:hover {{
        border-color: {p["accent"]};
    }}
    QCheckBox::indicator:checked, QTreeView::indicator:checked {{
        background-color: {p["accent"]};
        border-color: {p["accent"]};
        image: url({_ASSET_URL}/check.svg);
    }}
    QCheckBox::indicator:indeterminate, QTreeView::indicator:indeterminate {{
        background-color: {p["accent"]};
        border-color: {p["accent"]};
        image: url({_ASSET_URL}/partial.svg);
    }}
    QTreeView {{
        background-color: {p["surface"]};
        alternate-background-color: {p["tree_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border"]};
        border-radius: 10px;
        outline: none;
    }}
    QTreeView::item {{
        padding: 4px 4px;
    }}
    QTreeView::item:selected {{
        background-color: {p["selection"]};
        color: {p["text"]};
    }}
    QHeaderView::section {{
        background-color: {p["surface_alt"]};
        color: {p["text_muted"]};
        border: none;
        border-bottom: 1px solid {p["border"]};
        border-right: 1px solid {p["border"]};
        padding: 5px 8px;
        font-weight: 600;
        font-size: 12px;
    }}
    QProgressBar {{
        background-color: {p["input_bg"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
        text-align: center;
        color: {p["text"]};
        min-height: 19px;
        font-size: 12px;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ec5b8c, stop:1 #fb923c);
        border-radius: 7px;
    }}
    QSplitter::handle {{
        background-color: {p["border"]};
        height: 3px;
    }}
    QGroupBox {{
        border: 1px solid {p["border"]};
        border-radius: 10px;
        margin-top: 10px;
        padding-top: 12px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 6px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        border: none;
        width: 10px;
        margin: 0px;
        padding: 2px 2px 2px 2px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {p["scrollbar_thumb"]};
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{
        background-color: {p["scrollbar_thumb_hover"]};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        border: none;
        background: none;
        height: 0px;
        subcontrol-origin: margin;
    }}
    QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        border: none;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        border: none;
        height: 10px;
        margin: 0px;
        padding: 2px 2px 2px 2px;
    }}
    QScrollBar::handle:horizontal {{
        background-color: {p["scrollbar_thumb"]};
        border-radius: 3px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed {{
        background-color: {p["scrollbar_thumb_hover"]};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        border: none;
        background: none;
        width: 0px;
        subcontrol-origin: margin;
    }}
    QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        border: none;
    }}
    QAbstractScrollArea::corner {{
        background: transparent;
        border: none;
    }}
    """


class StyledChoiceDialog(QDialog):
    """与当前深浅主题保持一致的自定义提示/确认弹窗（替代生硬的系统原生弹窗）。"""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        buttons: list[tuple[str, str, bool]],
        detail: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setMaximumWidth(620)
        self.chosen_key: str = buttons[-1][0] if buttons else "cancel"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        msg_label = QLabel(message)
        msg_label.setWordWrap(True)
        msg_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(msg_label)

        if detail.strip():
            detail_label = QLabel(detail.strip())
            detail_label.setObjectName("MutedLabel")
            detail_label.setWordWrap(True)
            detail_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(detail_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        for key, text, is_primary in buttons:
            btn = QPushButton(text)
            if is_primary:
                btn.setObjectName("PrimaryButton")
                btn.setDefault(True)
            btn.clicked.connect(lambda _checked=False, k=key: self._select(k))
            btn_row.addWidget(btn)
        layout.addLayout(btn_row)

    def _select(self, key: str) -> None:
        self.chosen_key = key
        self.accept()


def ask_styled_choice(
    parent: QWidget | None,
    title: str,
    message: str,
    buttons: list[tuple[str, str, bool]],
    detail: str = "",
) -> str:
    """弹出统一样式选择框并返回选中按钮的 key。"""
    dlg = StyledChoiceDialog(parent, title=title, message=message, buttons=buttons, detail=detail)
    dlg.exec()
    return dlg.chosen_key


def show_styled_info(parent: QWidget | None, title: str, message: str, detail: str = "") -> None:
    """弹出统一样式的单确认提示框。"""
    ask_styled_choice(parent, title=title, message=message, buttons=[("ok", t("common.ok"), True)], detail=detail)
