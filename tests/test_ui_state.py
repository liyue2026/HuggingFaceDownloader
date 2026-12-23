"""测试 PySide6 文件树联动、筛选不丢勾选、线路 / 语言切换与主窗口状态持久化。"""

from pathlib import Path
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hf_downloader.core.i18n import set_language, t
from hf_downloader.core.models import ParsedRepoInput, RepoFileEntry, RepoSnapshot
from hf_downloader.core.network_route import MIRROR_ENDPOINT, Route, RouteProbeResult
from hf_downloader.core.selection_rules import annotate_shard_groups
from hf_downloader.ui.main_window import MainWindow
from hf_downloader.ui.repo_panel import RepoPanel


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    return QApplication([])


def _build_demo_snapshot() -> RepoSnapshot:
    files = [
        RepoFileEntry(
            path="bf16/model-00001-of-00002.safetensors",
            name="model-00001-of-00002.safetensors",
            parent_dir="bf16",
            size=5000,
            blob_id="b1",
        ),
        RepoFileEntry(
            path="bf16/model-00002-of-00002.safetensors",
            name="model-00002-of-00002.safetensors",
            parent_dir="bf16",
            size=5000,
            blob_id="b2",
        ),
        RepoFileEntry(
            path="Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf",
            name="Model-Q4_K_M-00001-of-00002.gguf",
            parent_dir="Q4_K_M",
            size=2000,
            blob_id="b3",
            xet_hash="x3",
        ),
        RepoFileEntry(
            path="Q4_K_M/Model-Q4_K_M-00002-of-00002.gguf",
            name="Model-Q4_K_M-00002-of-00002.gguf",
            parent_dir="Q4_K_M",
            size=1500,
            blob_id="b4",
            xet_hash="x4",
        ),
        RepoFileEntry(
            path="config.json",
            name="config.json",
            parent_dir="",
            size=200,
            blob_id="b5",
        ),
    ]
    annotate_shard_groups(files)
    return RepoSnapshot(
        repo_id="demo/TestModel",
        repo_type="model",
        revision="main",
        commit_hash="0123456789abcdef0123456789abcdef01234567",
        branches=["main"],
        tags=[],
        files=files,
        total_size=sum(f.size for f in files),
    )


def test_tree_shard_linking_and_filter_preserves_checked(tmp_path: Path):
    _ensure_qapp()
    win = MainWindow(settings_path=tmp_path / "settings.json")
    panel = win._repo_panel
    try:
        assert panel._stack.currentIndex() == 0  # 未打开仓库时显示新手引导
        panel._on_repo_fetch_succeeded(panel._fetch_request_id, _build_demo_snapshot())
        assert panel._stack.currentIndex() == 1

        # 仅勾选第一个 GGUF 分卷，应自动联动勾选第二个分卷
        first_item = panel._tree_view._file_rows["Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf"][0]
        first_item.setCheckState(Qt.Checked)
        selected_paths = {e.path for e in panel._tree_view.get_selected_entries()}
        assert selected_paths == {
            "Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf",
            "Q4_K_M/Model-Q4_K_M-00002-of-00002.gguf",
        }
        assert panel._tree_view._dir_rows["Q4_K_M"][0].checkState() == Qt.Checked

        # 切换到“仅配置与文档”并全选可见项，已选的 GGUF 不能被冲掉
        panel._filter_pills["configs_only"].click()
        assert panel._tree_view.get_visible_file_count() == 1
        panel._tree_view.select_all_visible()
        assert {e.path for e in panel._tree_view.get_selected_entries()} == {
            "Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf",
            "Q4_K_M/Model-Q4_K_M-00002-of-00002.gguf",
            "config.json",
        }

        # 取消其中一卷应同步取消同组
        first_item.setCheckState(Qt.Unchecked)
        assert {e.path for e in panel._tree_view.get_selected_entries()} == {"config.json"}
    finally:
        win.close()


def test_mainwindow_persists_all_user_controls(tmp_path: Path):
    _ensure_qapp()
    cfg_path = tmp_path / "settings.json"
    custom_dir = tmp_path / "custom_save"
    custom_dir.mkdir(parents=True, exist_ok=True)

    win1 = MainWindow(settings_path=cfg_path)
    panel = win1._repo_panel
    win1.resize(1040, 740)
    win1._toggle_theme()  # dark -> light
    panel._filter_pills["gguf_only"].click()
    panel._search_edit.setText("Q4_K_M")
    panel._auto_shard_chk.setChecked(False)
    panel._auto_subdir_chk.setChecked(False)
    win1._save_root_edit.setText(str(custom_dir))
    win1._log_panel._toggle_btn.click()  # 收起日志
    panel._tree_view.setColumnWidth(0, 380)
    win1._switch_page(1)
    win1.close()

    win2 = MainWindow(settings_path=cfg_path)
    panel2 = win2._repo_panel
    try:
        assert win2._settings.theme == "light"
        assert panel2._filter_pills["gguf_only"].isChecked() is True
        assert panel2._search_edit.text() == "Q4_K_M"
        assert panel2._auto_shard_chk.isChecked() is False
        assert panel2._auto_subdir_chk.isChecked() is False
        assert os.path.normcase(win2._save_root_edit.text()) == os.path.normcase(str(custom_dir))
        assert win2._log_panel.expanded is False
        assert win2.width() == 1040
        assert win2.height() == 740
        assert panel2._tree_view.columnWidth(0) == 380
        assert win2._pages.currentIndex() == 1  # 记住上次停留的页面
    finally:
        win2.close()


def test_route_selector_switches_and_persists_without_touching_proxy(tmp_path: Path):
    _ensure_qapp()
    cfg_path = tmp_path / "settings.json"
    win1 = MainWindow(settings_path=cfg_path)
    combo = win1._route_combo
    assert win1._settings.route_mode == "auto"
    assert combo.currentData() == "auto"
    assert t("route.short.official") in combo.currentText()

    combo.setCurrentIndex(combo.findData("mirror"))
    win1._on_route_combo_activated(combo.currentIndex())
    assert win1._settings.route_mode == "mirror"
    # 镜像线路自带直连与关 Xet，用户自己的代理 / Xet 设置保持原样
    assert win1._settings.proxy_mode == "system"
    assert win1._settings.xet_mode == "auto"
    primary, fallback = win1._settings.routes()
    assert (primary.endpoint, primary.proxy_mode, primary.xet_mode, fallback) == (MIRROR_ENDPOINT, "none", "disabled", None)
    win1.close()

    win2 = MainWindow(settings_path=cfg_path)
    try:
        assert win2._route_combo.currentData() == "mirror"
        assert "hf-mirror.com" in win2._route_combo.currentText()
    finally:
        win2.close()


def test_auto_route_learns_the_route_that_worked(tmp_path: Path):
    _ensure_qapp()
    win = MainWindow(settings_path=tmp_path / "settings.json")
    try:
        assert win._settings.auto_route_choice == "official"
        win._note_route_used(Route("mirror", MIRROR_ENDPOINT, "none", "", "disabled"))
        assert win._settings.auto_route_choice == "mirror"
        assert t("route.short.mirror") in win._route_combo.currentText()
        # 手动线路下不学习
        win._settings.route_mode = "official"
        win._note_route_used(Route("mirror", MIRROR_ENDPOINT, "none", "", "disabled"))
        win._settings.auto_route_choice = "official"
        win._note_route_used(Route("mirror", MIRROR_ENDPOINT, "none", "", "disabled"))
        assert win._settings.auto_route_choice == "official"
    finally:
        win.close()


def test_language_switch_updates_in_place_without_closing(tmp_path: Path):
    _ensure_qapp()
    cfg_path = tmp_path / "settings.json"
    win = MainWindow(settings_path=cfg_path)
    try:
        win.show()
        win._repo_panel._on_repo_fetch_succeeded(win._repo_panel._fetch_request_id, _build_demo_snapshot())
        win._repo_panel._tree_view.check_paths(["config.json"], checked=True)

        index = win._lang_combo.findData("ja")
        assert index > 0
        win._lang_combo.setCurrentIndex(index)
        win._on_language_activated(index)

        # 原地热切换：窗口不关闭、已加载的仓库快照与勾选状态全部保留
        assert win.isVisible() is True
        assert win._settings.language == "ja"
        assert [e.path for e in win._repo_panel._tree_view.get_selected_entries()] == ["config.json"]
        assert win._repo_panel._start_btn.text() == t("dl.start")
        assert win._tab_buttons[0].text() == t("page.repo")
        assert win._repo_panel._tree_view._model.horizontalHeaderItem(0).text() == t("tree.col.name")
    finally:
        win.close()

    win2 = MainWindow(settings_path=cfg_path)
    try:
        assert win2._settings.language == "ja"
        assert win2._lang_combo.currentData() == "ja"
    finally:
        win2.close()


def test_example_chip_and_repo_input_route_to_repo_page(tmp_path: Path, monkeypatch):
    _ensure_qapp()
    fetched: list[ParsedRepoInput] = []
    monkeypatch.setattr(RepoPanel, "fetch", lambda self, parsed: fetched.append(parsed))
    win = MainWindow(settings_path=tmp_path / "settings.json")
    try:
        win._switch_page(1)
        win._repo_panel._empty.example_clicked.emit("Qwen/Qwen2.5-0.5B-Instruct-GGUF")
        assert [p.repo_id for p in fetched] == ["Qwen/Qwen2.5-0.5B-Instruct-GGUF"]
        assert win._pages.currentIndex() == 0
        assert win._settings.recent_repos[0] == "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
    finally:
        win.close()


def test_download_pause_and_cancel_buttons_and_process_lifecycle(monkeypatch, tmp_path: Path):
    import sys
    import time
    from PySide6.QtCore import QProcess
    from hf_downloader.ui import repo_panel as repo_panel_mod

    app = _ensure_qapp()
    cfg_path = tmp_path / "settings.json"
    save_dir = tmp_path / "save"
    save_dir.mkdir(parents=True, exist_ok=True)

    stub_worker = tmp_path / "stub_worker.py"
    stub_worker.write_text(
        "\n".join(
            [
                "import json, sys",
                "sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)",
                "sys.stdout.write(json.dumps({'event': 'started', 'total_files': 1, 'total_bytes': 200}) + '\\n')",
                "sys.stdout.flush()",
                "raw = sys.stdin.readline().strip()",
                "cmd = json.loads(raw).get('cmd', 'pause') if raw else 'pause'",
                "outcome = 'paused' if cmd == 'pause' else 'cancelled'",
                "sys.stdout.write(json.dumps({'event': 'finished', 'outcome': outcome, 'completed_files': 0, 'total_files': 1, 'failed_files': [], 'elapsed_seconds': 0.05}) + '\\n')",
                "sys.stdout.flush()",
            ]
        ),
        encoding="utf-8",
    )

    orig_start = QProcess.start

    def _patched_start(self, program, arguments=None, *rest):
        if arguments and "-m" in arguments and "hf_downloader.core.download_worker" in arguments:
            return orig_start(self, sys.executable, [str(stub_worker)])
        return orig_start(self, program, arguments or [], *rest)

    monkeypatch.setattr(QProcess, "start", _patched_start)
    monkeypatch.setattr(repo_panel_mod, "ask_styled_choice", lambda *args, **kwargs: "yes")

    def _wait_until(cond, timeout: float = 4.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        app.processEvents()
        assert cond()

    win = MainWindow(settings_path=cfg_path)
    panel = win._repo_panel
    try:
        win._save_root_edit.setText(str(save_dir))
        win._on_save_root_settled()
        panel._on_repo_fetch_succeeded(panel._fetch_request_id, _build_demo_snapshot())
        panel._tree_view.check_paths(["config.json"], checked=True)

        # 1. 启动下载后，暂停与取消按钮必须立即可用，页签显示“下载中”
        panel._launch_download(panel._tree_view.get_selected_entries())
        assert panel._dl_controller.is_running is True
        assert panel._pause_btn.isEnabled() is True
        assert panel._cancel_btn.isEnabled() is True
        assert panel._start_btn.isEnabled() is False
        assert win._tab_buttons[0].text() == t("page.busy_suffix", page=t("page.repo"))

        _wait_until(lambda: "0 / 1" in panel._file_count_label.text() and "0.0%" in panel._total_progress_bar.text())
        assert panel._pause_btn.isEnabled() is True
        assert panel._cancel_btn.isEnabled() is True

        # 2. 点击「暂停」，子进程应收到 pause 并退出，按钮切换为可「继续」
        panel._pause_btn.click()
        assert panel._dl_stopping is True
        assert panel._pause_btn.isEnabled() is False
        assert panel._cancel_btn.isEnabled() is False

        _wait_until(lambda: (not panel._dl_controller.is_running) and panel._dl_state == "paused")
        assert panel._dl_stopping is False
        assert panel._resume_btn.isEnabled() is True
        assert panel._start_btn.isEnabled() is True
        assert panel._pause_btn.isEnabled() is False
        assert panel._cancel_btn.isEnabled() is False
        assert win._tab_buttons[0].text() == t("page.repo")

        # 3. 点击「继续」后再点击「取消」，子进程应收到 cancel 并恢复 idle 状态
        panel._resume_btn.click()
        assert panel._dl_controller.is_running is True
        assert panel._pause_btn.isEnabled() is True
        assert panel._cancel_btn.isEnabled() is True
        _wait_until(lambda: "0.0%" in panel._total_progress_bar.text())

        panel._cancel_btn.click()
        assert panel._dl_stopping is True
        assert panel._pause_btn.isEnabled() is False
        assert panel._cancel_btn.isEnabled() is False

        _wait_until(lambda: (not panel._dl_controller.is_running) and panel._dl_state == "idle")
        assert panel._dl_stopping is False
        assert panel._resume_btn.isEnabled() is False
        assert panel._start_btn.isEnabled() is True
        assert panel._pause_btn.isEnabled() is False
        assert panel._cancel_btn.isEnabled() is False

        # 4. 模拟子进程启动失败（FailedToStart），按钮不得永久锁死
        monkeypatch.setattr(QProcess, "start", lambda self, program, arguments=None, *rest: orig_start(self, "nonexistent_hf_exe_xyz_12345", []))
        panel._launch_download(panel._tree_view.get_selected_entries())
        _wait_until(lambda: not panel._dl_controller.is_running and panel._start_btn.isEnabled())
        assert panel._pause_btn.isEnabled() is False
        assert panel._cancel_btn.isEnabled() is False
    finally:
        win.close()


def test_log_panel_and_banner_retranslate_on_language_switch(tmp_path: Path):
    def _has_devanagari(text: str) -> bool:
        return any("\u0900" <= ch <= "\u097f" for ch in text)

    _ensure_qapp()
    cfg_path = tmp_path / "settings.json"
    win = MainWindow(settings_path=cfg_path)
    try:
        win._lang_combo.setCurrentIndex(win._lang_combo.findData("hi"))
        win._on_language_activated(win._lang_combo.currentIndex())

        win._settings.route_mode = "mirror"
        win._on_route_probe_done(
            win._probe_id,
            RouteProbeResult(
                choice="official",
                official_ok=True,
                official_ms=1205,
                mirror_status="cdn_unreachable",
                cdn_host="cas-bridge.xethub.hf.co",
            ),
        )
        win._repo_panel._dl_controller._dispatch_event(
            {
                "event": "log",
                "level": "warn",
                "message": "stale message",
                "i18n_key": "worker.route_switched",
                "i18n_params": {"route_kind": "mirror", "endpoint": "https://hf-mirror.com"},
            }
        )
        assert _has_devanagari(win._log_panel._latest_label.full_text())
        assert _has_devanagari(win._log_panel._text_edit.toPlainText())
        assert _has_devanagari(win._log_panel._advice_label.text())

        # 热切换到简体中文：顶栏最新预览、历史日志行、排障横幅及复制内容全部重译为中文，不残留印地语
        win._lang_combo.setCurrentIndex(win._lang_combo.findData("zh_CN"))
        win._on_language_activated(win._lang_combo.currentIndex())

        latest_zh = win._log_panel._latest_label.full_text()
        body_zh = win._log_panel._text_edit.toPlainText()
        banner_zh = win._log_panel._advice_label.text()
        assert not _has_devanagari(latest_zh)
        assert not _has_devanagari(body_zh)
        assert not _has_devanagari(banner_zh)
        assert "hf-mirror.com" in latest_zh
        assert "切换" in latest_zh
        assert "1205 毫秒" in body_zh
        assert "cas-bridge.xethub.hf.co" in banner_zh

        win._log_panel._copy_logs()
        clip = QApplication.clipboard().text()
        assert not _has_devanagari(clip)
        assert "1205 毫秒" in clip

        # 再切回英文，确认仍可连续重译
        win._lang_combo.setCurrentIndex(win._lang_combo.findData("en"))
        win._on_language_activated(win._lang_combo.currentIndex())
        assert "switched to the backup route" in win._log_panel._latest_label.full_text()
        assert "Official: reachable (1205 ms)" in win._log_panel._text_edit.toPlainText()
    finally:
        set_language("en")
        win.close()


def test_browse_save_root_normalizes_slash_consistency(tmp_path: Path, monkeypatch):
    from hf_downloader.ui import main_window as mw_mod

    _ensure_qapp()
    win = MainWindow(settings_path=tmp_path / "settings.json")
    try:
        win._repo_panel._on_repo_fetch_succeeded(win._repo_panel._fetch_request_id, _build_demo_snapshot())
        picked = "F:/" if os.name == "nt" else str(tmp_path) + "//hf_out/"
        monkeypatch.setattr(mw_mod.QFileDialog, "getExistingDirectory", lambda *args, **kwargs: picked)

        win._on_browse_save_root()
        if os.name == "nt":
            assert win._save_root_edit.text() == "F:\\"
            resolved = win._repo_panel._resolved_dir_label.full_text()
            assert "F:\\TestModel" in resolved
            assert "/" not in resolved
            batch_layout = win._batch_panel._layout_label.full_text()
            assert "F:\\" in batch_layout
            assert "<repo>" in batch_layout
            # batch.layout 路径自身不混用斜杠（仅检查路径尾部方向）
            assert "/<models" not in batch_layout
        else:
            expected_root = os.path.normpath(picked)
            assert win._save_root_edit.text() == expected_root
            assert f"{expected_root}/TestModel" in win._repo_panel._resolved_dir_label.full_text()
    finally:
        win.close()
