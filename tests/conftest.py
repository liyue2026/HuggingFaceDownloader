"""测试公共夹具：固定界面语言为英文，禁止主窗口启动时真实联网探测线路，并在退出前清理 Qt 顶级窗口避免循环引用崩溃。"""

import gc
import sys

import pytest

from hf_downloader.core.i18n import set_language


def _drain_qt_widgets() -> None:
    qt_widgets = sys.modules.get("PySide6.QtWidgets")
    if qt_widgets is None:
        return
    qapp_cls = getattr(qt_widgets, "QApplication", None)
    if qapp_cls is None:
        return
    app = qapp_cls.instance()
    if app is None:
        return
    for widget in list(app.topLevelWidgets()):
        widget.close()
        widget.deleteLater()
    app.processEvents()
    gc.collect()
    app.processEvents()


@pytest.fixture(autouse=True)
def _english_and_no_route_probe(monkeypatch):
    set_language("en")
    try:
        from hf_downloader.ui.main_window import MainWindow
    except ImportError:  # 无 PySide6 的纯 core 测试环境
        yield
        return
    monkeypatch.setattr(MainWindow, "_start_route_probe", lambda self: None)
    yield
    set_language("en")
    _drain_qt_widgets()


def pytest_sessionfinish(session) -> None:
    _drain_qt_widgets()
