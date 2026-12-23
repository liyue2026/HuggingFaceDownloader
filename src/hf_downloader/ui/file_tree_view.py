"""多层递归文件树视图：三态父子联动勾选、实时过滤、分卷配对与 O(1) 单文件状态更新。"""

from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QTreeView, QWidget

from hf_downloader.core.i18n import t
from hf_downloader.core.models import RepoFileEntry, RepoSnapshot
from hf_downloader.core.selection_rules import (
    format_bytes,
    get_linked_shard_paths,
    is_config_or_doc_entry,
    is_raw_weight_entry,
    matches_filter,
)
from hf_downloader.ui.theme import get_palette

_ROLE_PATH = Qt.UserRole + 1
_ROLE_IS_DIR = Qt.UserRole + 2
_ROLE_SIZE = Qt.UserRole + 3
_ROLE_ENTRY = Qt.UserRole + 4
_ROLE_STATUS = Qt.UserRole + 5


class _FileFilterProxyModel(QSortFilterProxyModel):
    """支持递归父目录保留与按真实字节数排序的文件树过滤代理模型。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.preset = "all"
        self.keyword = ""
        self.setRecursiveFilteringEnabled(True)

    def set_filter_params(self, preset: str, keyword: str) -> None:
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            self.preset = preset
            self.keyword = keyword
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:
            self.preset = preset
            self.keyword = keyword
            self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return True
        idx = model.index(source_row, 0, source_parent)
        if not idx.isValid():
            return False
        is_dir = bool(idx.data(_ROLE_IS_DIR))
        if is_dir:
            # 启用了 recursiveFilteringEnabled 后，目录只要有任一子孙通过即可保留
            return False
        entry = idx.data(_ROLE_ENTRY)
        if not isinstance(entry, RepoFileEntry):
            return True
        return matches_filter(entry, self.preset, self.keyword)

    def lessThan(self, source_left: QModelIndex, source_right: QModelIndex) -> bool:
        left_dir = bool(source_left.siblingAtColumn(0).data(_ROLE_IS_DIR))
        right_dir = bool(source_right.siblingAtColumn(0).data(_ROLE_IS_DIR))
        if left_dir != right_dir:
            # 目录始终排在文件前面
            return left_dir
        if source_left.column() == 2:
            ls = int(source_left.data(_ROLE_SIZE) or 0)
            rs = int(source_right.data(_ROLE_SIZE) or 0)
            return ls < rs
        return str(source_left.data(Qt.DisplayRole) or "").lower() < str(
            source_right.data(Qt.DisplayRole) or ""
        ).lower()


class RepoFileTreeView(QTreeView):
    """支持仓库级海量文件浏览、三态文件夹勾选与分卷联动的树控件。"""

    selection_changed = Signal()
    shard_notice = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = QStandardItemModel(self)
        self._model.setHorizontalHeaderLabels([t("tree.col.name"), t("tree.col.tags"), t("tree.col.size"), t("tree.col.status")])

        self._proxy = _FileFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self.setModel(self._proxy)

        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(True)
        self.sortByColumn(0, Qt.AscendingOrder)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.header().setStretchLastSection(True)

        self._theme = "dark"
        self._auto_link_shards = True
        self._updating_checks = False
        self._snapshot: RepoSnapshot | None = None
        self._file_rows: dict[str, tuple[QStandardItem, QStandardItem, QStandardItem, QStandardItem]] = {}
        self._dir_rows: dict[str, tuple[QStandardItem, QStandardItem, QStandardItem, QStandardItem]] = {}
        self._runtime_states: dict[str, tuple[str, int, int, str]] = {}

        self._model.itemChanged.connect(self._on_item_changed)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        # 刷新已有行颜色
        for path in self._file_rows:
            rt = self._runtime_states.get(path)
            if rt:
                self._apply_file_row_visual(path, *rt)
            else:
                self._apply_default_local_visual(path)

    def set_auto_link_shards(self, enabled: bool) -> None:
        self._auto_link_shards = enabled

    def set_snapshot(self, snapshot: RepoSnapshot | None, preselect_all: bool = False) -> None:
        """加载仓库快照并重建多层目录树。"""
        self._updating_checks = True
        try:
            self._snapshot = snapshot
            self._model.removeRows(0, self._model.rowCount())
            self._file_rows.clear()
            self._dir_rows.clear()
            self._runtime_states.clear()

            if snapshot is None:
                return

            root_item = self._model.invisibleRootItem()
            dir_nodes: dict[str, QStandardItem] = {"": root_item}

            def _ensure_dir(dir_path: str) -> QStandardItem:
                if dir_path in dir_nodes:
                    return dir_nodes[dir_path]
                parent_path = dir_path.rsplit("/", 1)[0] if "/" in dir_path else ""
                parent_item = _ensure_dir(parent_path)
                dir_name = dir_path.rsplit("/", 1)[-1]

                name_item = QStandardItem(f"📁 {dir_name}")
                name_item.setCheckable(True)
                name_item.setCheckState(Qt.Unchecked)
                name_item.setData(dir_path, _ROLE_PATH)
                name_item.setData(True, _ROLE_IS_DIR)
                name_item.setData(0, _ROLE_SIZE)

                tag_item = QStandardItem(t("tree.folder"))
                size_item = QStandardItem("0 B")
                size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                size_item.setData(0, _ROLE_SIZE)
                status_item = QStandardItem("")

                parent_item.appendRow([name_item, tag_item, size_item, status_item])
                dir_nodes[dir_path] = name_item
                self._dir_rows[dir_path] = (name_item, tag_item, size_item, status_item)
                return name_item

            for entry in snapshot.files:
                parent_item = _ensure_dir(entry.parent_dir)
                name_item = QStandardItem(entry.name)
                name_item.setCheckable(True)
                name_item.setCheckState(Qt.Checked if preselect_all else Qt.Unchecked)
                name_item.setData(entry.path, _ROLE_PATH)
                name_item.setData(False, _ROLE_IS_DIR)
                name_item.setData(entry.size, _ROLE_SIZE)
                name_item.setData(entry, _ROLE_ENTRY)
                name_item.setToolTip(entry.path)

                tag_text = self._build_entry_tags(entry)
                tag_item = QStandardItem(tag_text)
                size_item = QStandardItem(format_bytes(entry.size))
                size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                size_item.setData(entry.size, _ROLE_SIZE)
                status_item = QStandardItem("")

                parent_item.appendRow([name_item, tag_item, size_item, status_item])
                self._file_rows[entry.path] = (name_item, tag_item, size_item, status_item)
                self._apply_default_local_visual(entry.path)

            self._recalculate_dir_aggregates()
            self._refresh_all_dir_check_states()
            self.expandToDepth(0)
        finally:
            self._updating_checks = False

        self.selection_changed.emit()

    def _build_entry_tags(self, entry: RepoFileEntry) -> str:
        tags: list[str] = []
        if entry.is_xet:
            tags.append("Xet")
        elif entry.is_lfs:
            tags.append("LFS")
        if entry.shard_group_id and entry.shard_index and entry.shard_total:
            tags.append(t("tree.tag.shard", index=entry.shard_index, total=entry.shard_total))
        if is_raw_weight_entry(entry):
            tags.append(t("tree.tag.raw_weight"))
        elif is_config_or_doc_entry(entry):
            tags.append(t("tree.tag.config"))
        return " · ".join(tags) if tags else t("tree.tag.plain")

    def _apply_default_local_visual(self, path: str) -> None:
        row = self._file_rows.get(path)
        if not row:
            return
        name_item, _, _, status_item = row
        entry = name_item.data(_ROLE_ENTRY)
        if not isinstance(entry, RepoFileEntry):
            return
        palette = get_palette(self._theme)
        if entry.local_status == "verified":
            status_item.setText(t("tree.status.verified"))
            status_item.setForeground(QBrush(QColor(palette["success"])))
        elif entry.local_status == "size_matched":
            status_item.setText(t("tree.status.size_matched"))
            status_item.setForeground(QBrush(QColor(palette["success"])))
        elif entry.local_status == "resumable":
            pct = (entry.downloaded_bytes / entry.size * 100.0) if entry.size > 0 else 0.0
            status_item.setText(t("tree.status.resumable", pct=f"{pct:.1f}"))
            status_item.setForeground(QBrush(QColor(palette["warn"])))
        else:
            status_item.setText(t("tree.status.missing"))
            status_item.setForeground(QBrush(QColor(palette["text_muted"])))

    def refresh_local_statuses(self) -> None:
        """在切换保存路径后更新树中本地状态列与文件夹摘要。"""
        for path in self._file_rows:
            if path not in self._runtime_states:
                self._apply_default_local_visual(path)
        self._recalculate_dir_aggregates()

    def update_file_runtime_state(self, path: str, status: str, downloaded: int, total: int, message: str = "") -> None:
        """O(1) 更新单个文件在下载过程中的状态与进度。"""
        self._runtime_states[path] = (status, downloaded, total, message)
        self._apply_file_row_visual(path, status, downloaded, total, message)

    def clear_runtime_states(self) -> None:
        self._runtime_states.clear()
        for path in self._file_rows:
            self._apply_default_local_visual(path)

    def _apply_file_row_visual(self, path: str, status: str, downloaded: int, total: int, message: str) -> None:
        row = self._file_rows.get(path)
        if not row:
            return
        _, _, _, status_item = row
        palette = get_palette(self._theme)
        if status == "skipped":
            status_item.setText(t("tree.status.skipped"))
            status_item.setForeground(QBrush(QColor(palette["success"])))
        elif status == "completed":
            status_item.setText(t("tree.status.completed"))
            status_item.setForeground(QBrush(QColor(palette["success"])))
        elif status == "downloading":
            if total > 0:
                pct = min(100.0, max(0.0, downloaded / total * 100.0))
                status_item.setText(t("tree.status.downloading_pct", pct=f"{pct:.1f}", size=format_bytes(downloaded)))
            else:
                status_item.setText(t("tree.status.downloading", size=format_bytes(downloaded)))
            status_item.setForeground(QBrush(QColor(palette["accent"])))
        elif status == "retrying":
            status_item.setText(message or t("tree.status.retrying"))
            status_item.setForeground(QBrush(QColor(palette["warn"])))
        elif status == "failed":
            status_item.setText(t("tree.status.failed_reason", reason=message) if message else t("tree.status.failed"))
            status_item.setForeground(QBrush(QColor(palette["danger"])))
        else:
            status_item.setText(message or t("tree.status.queued"))
            status_item.setForeground(QBrush(QColor(palette["text_muted"])))

    def apply_filter(self, preset: str, keyword: str) -> None:
        self._proxy.set_filter_params(preset, keyword)
        if keyword.strip() or preset != "all":
            self.expandAll()

    def _recalculate_dir_aggregates(self) -> None:
        if not self._snapshot:
            return
        dir_sizes: dict[str, int] = {d: 0 for d in self._dir_rows}
        dir_counts: dict[str, int] = {d: 0 for d in self._dir_rows}
        for entry in self._snapshot.files:
            parent = entry.parent_dir
            while parent:
                if parent in dir_sizes:
                    dir_sizes[parent] += entry.size
                    dir_counts[parent] += 1
                parent = parent.rsplit("/", 1)[0] if "/" in parent else ""

        for dir_path, (_, tag_item, size_item, _) in self._dir_rows.items():
            cnt = dir_counts.get(dir_path, 0)
            sz = dir_sizes.get(dir_path, 0)
            tag_item.setText(t("tree.folder_count", count=cnt))
            size_item.setText(format_bytes(sz))
            size_item.setData(sz, _ROLE_SIZE)

    def _on_item_changed(self, item: QStandardItem) -> None:
        if self._updating_checks or item.column() != 0:
            return

        self._updating_checks = True
        notice_msg = ""
        try:
            is_dir = bool(item.data(_ROLE_IS_DIR))
            target_state = item.checkState()
            if target_state == Qt.PartiallyChecked:
                target_state = Qt.Checked
                item.setCheckState(Qt.Checked)

            if is_dir:
                affected_files: list[str] = []
                self._set_subtree_state(item, target_state, affected_files)
                if self._auto_link_shards and self._snapshot is not None:
                    linked_extra = self._sync_shards_for_paths(affected_files, target_state)
                    if linked_extra:
                        key = "tree.notice.folder_linked_on" if target_state == Qt.Checked else "tree.notice.folder_linked_off"
                        notice_msg = t(key, count=len(linked_extra))
            else:
                entry = item.data(_ROLE_ENTRY)
                if (
                    self._auto_link_shards
                    and self._snapshot is not None
                    and isinstance(entry, RepoFileEntry)
                    and entry.shard_group_id
                ):
                    siblings = get_linked_shard_paths(self._snapshot.files, entry.path)
                    extra = [p for p in siblings if p != entry.path]
                    for sib_path in extra:
                        row = self._file_rows.get(sib_path)
                        if row:
                            row[0].setCheckState(target_state)
                    if extra:
                        group_total = sum(
                            self._file_rows[p][0].data(_ROLE_SIZE) or 0 for p in siblings if p in self._file_rows
                        )
                        key = "tree.notice.shard_on" if target_state == Qt.Checked else "tree.notice.shard_off"
                        notice_msg = t(key, count=len(siblings), size=format_bytes(group_total))

            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False

        if notice_msg:
            self.shard_notice.emit(notice_msg)
        self.selection_changed.emit()

    def _set_subtree_state(self, dir_item: QStandardItem, state: Qt.CheckState, affected_files: list[str]) -> None:
        for r in range(dir_item.rowCount()):
            child = dir_item.child(r, 0)
            if child is None:
                continue
            child.setCheckState(state)
            if bool(child.data(_ROLE_IS_DIR)):
                self._set_subtree_state(child, state, affected_files)
            else:
                path = child.data(_ROLE_PATH)
                if path:
                    affected_files.append(str(path))

    def _sync_shards_for_paths(self, file_paths: Iterable[str], state: Qt.CheckState) -> list[str]:
        if not self._snapshot:
            return []
        path_set = set(file_paths)
        extra_paths: list[str] = []
        for path in list(path_set):
            for sib in get_linked_shard_paths(self._snapshot.files, path):
                if sib not in path_set:
                    row = self._file_rows.get(sib)
                    if row:
                        row[0].setCheckState(state)
                        extra_paths.append(sib)
                        path_set.add(sib)
        return extra_paths

    def _refresh_all_dir_check_states(self) -> None:
        # 按路径深度从深到浅更新目录三态图标与已选计数
        for dir_path in sorted(self._dir_rows.keys(), key=lambda p: p.count("/"), reverse=True):
            name_item, _, _, status_item = self._dir_rows[dir_path]
            checked_cnt = 0
            partial_cnt = 0
            child_cnt = name_item.rowCount()
            for r in range(child_cnt):
                child = name_item.child(r, 0)
                if child is None:
                    continue
                st = child.checkState()
                if st == Qt.Checked:
                    checked_cnt += 1
                elif st == Qt.PartiallyChecked:
                    partial_cnt += 1

            if child_cnt == 0 or (checked_cnt == 0 and partial_cnt == 0):
                name_item.setCheckState(Qt.Unchecked)
            elif checked_cnt == child_cnt and partial_cnt == 0:
                name_item.setCheckState(Qt.Checked)
            else:
                name_item.setCheckState(Qt.PartiallyChecked)

            # 更新目录状态列显示选中的直系/后代统计
            selected_files, total_files = self._count_dir_files(name_item)
            if selected_files > 0:
                status_item.setText(t("tree.folder_selected", selected=selected_files, total=total_files))
            else:
                status_item.setText("")

    def _count_dir_files(self, dir_item: QStandardItem) -> tuple[int, int]:
        selected = 0
        total = 0
        for r in range(dir_item.rowCount()):
            child = dir_item.child(r, 0)
            if child is None:
                continue
            if bool(child.data(_ROLE_IS_DIR)):
                sub_selected, sub_total = self._count_dir_files(child)
                selected += sub_selected
                total += sub_total
            else:
                total += 1
                if child.checkState() == Qt.Checked:
                    selected += 1
        return selected, total

    def select_all_visible(self) -> None:
        """勾选当前筛选条件下的所有可见文件（如开启分卷联动则自动配对）。"""
        if not self._snapshot:
            return
        self._updating_checks = True
        extra: list[str] = []
        try:
            visible_paths: list[str] = []
            for path, row in self._file_rows.items():
                entry = row[0].data(_ROLE_ENTRY)
                if isinstance(entry, RepoFileEntry) and matches_filter(entry, self._proxy.preset, self._proxy.keyword):
                    row[0].setCheckState(Qt.Checked)
                    visible_paths.append(path)
            if self._auto_link_shards:
                extra = self._sync_shards_for_paths(visible_paths, Qt.Checked)
            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False
        if extra:
            self.shard_notice.emit(t("tree.notice.visible_linked", count=len(extra)))
        self.selection_changed.emit()

    def select_all_repo(self) -> None:
        self._updating_checks = True
        try:
            for row in self._file_rows.values():
                row[0].setCheckState(Qt.Checked)
            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False
        self.selection_changed.emit()

    def clear_selection(self) -> None:
        self._updating_checks = True
        try:
            for row in self._file_rows.values():
                row[0].setCheckState(Qt.Unchecked)
            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False
        self.selection_changed.emit()

    def check_paths(self, paths: Iterable[str], checked: bool = True) -> None:
        self._updating_checks = True
        try:
            state = Qt.Checked if checked else Qt.Unchecked
            for p in paths:
                row = self._file_rows.get(p)
                if row:
                    row[0].setCheckState(state)
            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False
        self.selection_changed.emit()

    def get_selected_entries(self) -> list[RepoFileEntry]:
        selected: list[RepoFileEntry] = []
        for row in self._file_rows.values():
            if row[0].checkState() == Qt.Checked:
                entry = row[0].data(_ROLE_ENTRY)
                if isinstance(entry, RepoFileEntry):
                    selected.append(entry)
        return selected

    def get_visible_file_count(self) -> int:
        if not self._snapshot:
            return 0
        return sum(
            1
            for entry in self._snapshot.files
            if matches_filter(entry, self._proxy.preset, self._proxy.keyword)
        )

    def get_column_widths(self) -> list[int]:
        return [self.columnWidth(i) for i in range(4)]

    def set_column_widths(self, widths: list[int]) -> None:
        if len(widths) == 4:
            for i, w in enumerate(widths):
                self.setColumnWidth(i, max(50, int(w)))

    def retranslate_ui(self) -> None:
        """原地刷新文件树的表头、标签、目录计数与状态列，保持勾选状态与列宽不变。"""
        widths = self.get_column_widths()
        self._updating_checks = True
        try:
            self._model.setHorizontalHeaderLabels(
                [t("tree.col.name"), t("tree.col.tags"), t("tree.col.size"), t("tree.col.status")]
            )
            for path, (name_item, tag_item, _, _) in self._file_rows.items():
                entry = name_item.data(_ROLE_ENTRY)
                if isinstance(entry, RepoFileEntry):
                    tag_item.setText(self._build_entry_tags(entry))
                rt = self._runtime_states.get(path)
                if rt:
                    self._apply_file_row_visual(path, *rt)
                else:
                    self._apply_default_local_visual(path)
            self._recalculate_dir_aggregates()
            self._refresh_all_dir_check_states()
        finally:
            self._updating_checks = False
        self.set_column_widths(widths)
