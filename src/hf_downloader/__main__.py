"""桌面 GUI 与冻结子进程统一入口。"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)

    # 打包成 PyInstaller EXE 后，通过 --worker-mode 复用同一可执行文件启动独立下载子进程
    if "--worker-mode" in args_list:
        from hf_downloader.core.download_worker import main as worker_main

        return worker_main(args_list)

    parser = argparse.ArgumentParser(description="Hugging Face Downloader (desktop GUI)")
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="open the main window, finish the first render, then exit (for automated checks)",
    )
    parser.add_argument(
        "--settings-file",
        default="",
        help="use a custom settings file instead of the project's data/settings.json",
    )
    parsed = parser.parse_args(args_list)

    from PySide6.QtCore import QLocale, Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from hf_downloader.core.i18n import detect_system_language, set_language
    from hf_downloader.core.settings_store import load_settings

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("HuggingFaceDownloader")
    icon_path = Path(__file__).resolve().parent / "ui" / "assets" / "app_icon.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    from hf_downloader.ui.main_window import MainWindow

    settings_path = Path(parsed.settings_file) if parsed.settings_file else None
    settings, load_warn = load_settings(settings_path)
    set_language(settings.language or detect_system_language(QLocale.system().uiLanguages()))
    window = MainWindow(settings_path=settings_path, settings=settings, load_warning=load_warn)
    window.show()
    if parsed.self_check:
        QTimer.singleShot(350, window.close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
