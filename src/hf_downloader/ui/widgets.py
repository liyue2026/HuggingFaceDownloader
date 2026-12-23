"""两个下载页共用的小部件：二次元萌系引导卡（空状态）、路径省略标签、状态文字配色、打开本地文件夹。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from hf_downloader.core.disk_guard import find_existing_anchor
from hf_downloader.ui.theme import load_ui_pixmap

_LEVEL_OBJECT_NAMES = {
    "blocked_insufficient": "StatusDanger",
    "warn_tight": "StatusWarn",
    "warn_c_drive": "StatusWarn",
    "muted": "MutedLabel",
}


def set_status_style(label: QLabel, level: str) -> None:
    """按磁盘评估等级给状态文字换颜色（文字本身也说明了状态，不只靠颜色）。"""
    label.setObjectName(_LEVEL_OBJECT_NAMES.get(level, "StatusOk"))
    label.style().unpolish(label)
    label.style().polish(label)


class ElidedLabel(QLabel):
    """单行长文字放不下时省略成「…」（路径默认省略中间，两头最有用），完整内容放进悬停提示。

    普通 QLabel 的最小宽度等于整行文字宽度，俄语等长译文加长路径会把整个窗口撑宽；
    这里把水平尺寸策略设成 Ignored，宽度只由布局分配，文字按实际宽度重新省略。
    """

    def __init__(self, text: str = "", *, elide: Qt.TextElideMode = Qt.ElideMiddle, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self._elide = elide
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text: str, hint: str = "") -> None:
        self._full_text = text
        self.setToolTip(f"{text}\n{hint}" if hint else text)
        self._apply_elision()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_elision()

    def _apply_elision(self) -> None:
        elided = self.fontMetrics().elidedText(self._full_text, self._elide, max(self.width(), 0))
        if elided != self.text():
            super().setText(elided)


def open_folder(path: Path) -> Path:
    """在系统文件管理器里打开目录；目录还没建时打开最近的已存在上级目录。返回实际打开的路径。"""
    target = path if path.exists() else find_existing_anchor(path)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
    return target


class EmptyState(QWidget):
    """教用户怎么开始的空状态：看板娘插画、标题、编号步骤、可点击的示例（点了等于粘贴该示例）。"""

    example_clicked = Signal(str)

    def __init__(
        self,
        *,
        title: str,
        steps: list[str],
        examples: list[tuple[str, str]],
        example_caption: str,
        illustration_name: str = "",
        author_badge: str = "by @liyue2026",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("EmptyState")
        self.setAttribute(Qt.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.addStretch(2)

        column = QVBoxLayout()
        # 不留内边距：标签实际宽度必须等于 _pin_wrapped_heights 计算高度用的宽度，否则贴边换行的句子会少算一行被裁掉
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        title_lbl = QLabel(title)
        title_lbl.setObjectName("EmptyTitle")
        title_lbl.setWordWrap(True)
        column.addWidget(title_lbl)
        self._title_lbl = title_lbl
        self._wrapped: list[QLabel] = [title_lbl]
        self._step_labels: list[QLabel] = []
        for index, text in enumerate(steps, start=1):
            step = QLabel(f"{index}.  {text}")
            step.setObjectName("StepLabel")
            step.setWordWrap(True)
            column.addWidget(step)
            self._wrapped.append(step)
            self._step_labels.append(step)

        column.addSpacing(6)
        caption = QLabel(example_caption)
        caption.setObjectName("MutedLabel")
        self._caption_lbl = caption
        column.addWidget(caption)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        for label, value in examples:
            chip = QPushButton(label)
            chip.setObjectName("ExampleChip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.setToolTip(value)
            chip.clicked.connect(lambda _checked=False, v=value: self.example_clicked.emit(v))
            chips.addWidget(chip)
        chips.addStretch(1)
        column.addLayout(chips)

        pix = load_ui_pixmap(illustration_name, 192) if illustration_name else None
        has_art = pix is not None and not pix.isNull()

        card = QFrame()
        card.setObjectName("EmptyStateCard")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(26, 22, 26, 22)
        card_layout.setSpacing(26)

        if has_art and pix is not None:
            art_col = QVBoxLayout()
            art_col.setContentsMargins(0, 0, 0, 0)
            art_col.setSpacing(6)
            art_col.addStretch(1)
            art_lbl = QLabel()
            art_lbl.setPixmap(pix)
            art_lbl.setFixedSize(198, 198)
            art_lbl.setAlignment(Qt.AlignCenter)
            art_col.addWidget(art_lbl, 0, Qt.AlignCenter)
            if author_badge:
                credit_lbl = QLabel(author_badge)
                credit_lbl.setObjectName("MascotCredit")
                credit_lbl.setAlignment(Qt.AlignCenter)
                art_col.addWidget(credit_lbl, 0, Qt.AlignCenter)
            art_col.addStretch(1)
            card_layout.addLayout(art_col)

        holder = QWidget()
        self._holder = holder
        holder.setObjectName("EmptyStateBody")
        holder.setLayout(column)
        # 固定宽度让换行文字能算出正确高度（只设最大宽度时长句会被纵向裁切）；主窗口最小宽度远大于它
        holder.setFixedWidth(480 if has_art else 600)
        card_layout.addWidget(holder)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(3)

    def retranslate(self, *, title: str, steps: list[str], example_caption: str) -> None:
        """原地刷新引导文案与换行高度。"""
        self._title_lbl.setText(title)
        for index, (label, text) in enumerate(zip(self._step_labels, steps), start=1):
            label.setText(f"{index}.  {text}")
        self._caption_lbl.setText(example_caption)
        self._pin_wrapped_heights()

    def _pin_wrapped_heights(self) -> None:
        # 嵌套布局不会把「按宽度算高度」传到换行 QLabel，长句会被纵向裁掉；按最终宽度和字体手动钉住最小高度
        width = self._holder.width()
        for label in self._wrapped:
            label.setMinimumHeight(label.heightForWidth(width))

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._pin_wrapped_heights()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.StyleChange, QEvent.FontChange):
            self._pin_wrapped_heights()
