"""测试作者主页批量下载页：类型/关键词筛选、按作者记忆勾选、文件预设体积重算、429 退避与主窗口路由。"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hf_downloader.core.i18n import t
from hf_downloader.core.models import ErrorAdvice, NamespaceRepo, RepoFileEntry, RepoSnapshot
from hf_downloader.ui.main_window import MainWindow
from hf_downloader.ui.namespace_batch_panel import NamespaceBatchPanel


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _entry(path: str, size: int) -> RepoFileEntry:
    return RepoFileEntry(path=path, name=path.rsplit("/", 1)[-1], parent_dir="", size=size, blob_id=f"b-{path}")


def _repos() -> list[NamespaceRepo]:
    return [
        NamespaceRepo(repo_id="demo/Alpha-GGUF", repo_type="model"),
        NamespaceRepo(repo_id="demo/Beta", repo_type="model"),
        NamespaceRepo(repo_id="demo/Alpha-GGUF", repo_type="dataset"),
        NamespaceRepo(repo_id="demo/bucket1", repo_type="bucket", size=900, file_count=3),
    ]


def _feed_listing(panel: NamespaceBatchPanel, monkeypatch) -> None:
    # 禁止后台真实联网统计体积，由测试直接喂入解析结果
    monkeypatch.setattr(panel, "_pump_scan", lambda: None)
    panel._namespace = "demo"
    panel._on_list_succeeded(panel._list_request_id, _repos())


def _feed_snapshot(panel: NamespaceBatchPanel, key: str, files: list[RepoFileEntry]) -> None:
    repo = panel._repos[key]
    panel._scan_inflight[999] = key
    snap = RepoSnapshot(
        repo_id=repo.repo_id, repo_type=repo.repo_type, revision="main", commit_hash="c" * 40,
        files=files, total_size=sum(f.size for f in files),
    )
    panel._on_snapshot_ok(999, snap)


def _main(tmp_path: Path) -> MainWindow:
    _ensure_qapp()
    main = MainWindow(settings_path=tmp_path / "settings.json")
    main._save_root_edit.setText(str(tmp_path / "models"))
    main._on_save_root_settled()
    return main


def test_batch_page_filters_presets_and_remembers_unchecked(tmp_path: Path, monkeypatch):
    main = _main(tmp_path)
    panel = main._batch_panel
    try:
        _feed_listing(panel, monkeypatch)
        assert len(panel._selected_keys()) == 4
        assert panel._type_checks["bucket"].text() == f"{t('type.bucket')} (1)"
        # Bucket 列举时已知体积
        assert panel._items["bucket:demo/bucket1"].text(3) == "900 B"

        _feed_snapshot(panel, "model:demo/Alpha-GGUF", [_entry("a-Q4.gguf", 1000), _entry("config.json", 10)])
        assert panel._items["model:demo/Alpha-GGUF"].text(3) == "1010 B"
        panel._preset_combo.setCurrentIndex(panel._preset_combo.findData("gguf_only"))
        assert panel._items["model:demo/Alpha-GGUF"].text(2) == "1"
        assert panel._items["model:demo/Alpha-GGUF"].text(3) == "1000 B"

        # 类型与关键词筛选：只剩模型里的 GGUF
        panel._type_checks["dataset"].setChecked(False)
        panel._type_checks["bucket"].setChecked(False)
        panel._keyword_edit.setText("gguf")
        assert panel._selected_keys() == ["model:demo/Alpha-GGUF"]

        # 取消勾选按作者记忆并持久化
        panel._items["model:demo/Alpha-GGUF"].setCheckState(0, Qt.Unchecked)
        assert main._settings.batch_unchecked == {"demo": ["model:demo/Alpha-GGUF"]}
        assert panel._selected_keys() == []
    finally:
        main.close()

    main2 = MainWindow(settings_path=tmp_path / "settings.json")
    try:
        s = main2._settings
        assert s.batch_unchecked == {"demo": ["model:demo/Alpha-GGUF"]}
        assert s.batch_type_filters == ["model", "space"]
        assert s.batch_keyword == "gguf"
        assert s.batch_file_preset == "gguf_only"
        assert s.batch_namespace == "demo"
    finally:
        main2.close()


def test_batch_queue_skips_repo_without_matching_files(tmp_path: Path, monkeypatch):
    main = _main(tmp_path)
    panel = main._batch_panel
    try:
        _feed_listing(panel, monkeypatch)
        _feed_snapshot(panel, "model:demo/Beta", [])  # 空仓库：当前筛选无文件
        panel._queue, panel._queue_total, panel._state = ["model:demo/Beta"], 1, "running"
        panel._advance_queue()
        assert t("batch.status.skipped_empty") in panel._items["model:demo/Beta"].text(5)
        assert panel._state == "idle"
        assert panel._progress.value() == 1000
    finally:
        main.close()


def test_author_link_switches_to_batch_page_in_main_window(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(NamespaceBatchPanel, "load_namespace", lambda self, ns, force=False: calls.append(ns))
    main = _main(tmp_path)
    try:
        assert main._pages.currentIndex() == 0
        main._input_combo.setEditText("https://huggingface.co/xtools-at")
        main._on_fetch_clicked()
        assert calls == ["xtools-at"]
        # 不再弹出独立窗口：直接切到主窗口内的「作者主页批量」页，控制卡片同步切换
        assert main._pages.currentWidget() is main._batch_panel
        assert main._controls.currentWidget() is main._batch_panel.controls
        assert main._settings.active_page == "batch"
        assert main._repo_panel._snapshot is None
    finally:
        main.close()


def test_batch_page_restores_last_author_lazily(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(NamespaceBatchPanel, "load_namespace", lambda self, ns, force=False: calls.append(ns))
    main = _main(tmp_path)
    main._settings.batch_namespace = "demo"
    main._persist_settings_now()
    main.close()

    main2 = MainWindow(settings_path=tmp_path / "settings.json")
    try:
        assert calls == []  # 停在单仓库页时不联网
        main2._switch_page(1)
        assert calls == ["demo"]
    finally:
        main2.close()


def test_rate_limited_scan_requeues_and_pauses(tmp_path: Path, monkeypatch):
    main = _main(tmp_path)
    panel = main._batch_panel
    try:
        _feed_listing(panel, monkeypatch)
        panel._scan_queue.clear()
        advice = ErrorAdvice(
            code="HTTP_429_RATELIMIT", short_title="Rate limited (429)", friendly_hint="", raw_detail="",
            retryable=True, retry_after_seconds=42,
        )
        panel._scan_inflight[7] = "model:demo/Beta"
        panel._on_snapshot_failed(7, advice)
        assert panel._scan_queue == ["model:demo/Beta"]
        assert panel._scan_resume_timer.isActive()
        assert t("batch.status.rate_limited", seconds=42) in panel._items["model:demo/Beta"].text(5)

        # 超过重试上限后标记失败，不再回队
        for attempt in range(3):
            panel._scan_queue.clear()
            panel._scan_inflight[8 + attempt] = "model:demo/Beta"
            panel._on_snapshot_failed(8 + attempt, advice)
        assert panel._scan_queue == []
        assert t("batch.status.scan_failed", reason=advice.short_title) in panel._items["model:demo/Beta"].text(5)
    finally:
        main.close()
