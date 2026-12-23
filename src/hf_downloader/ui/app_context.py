"""主窗口交给各个页面（单个仓库 / 作者批量）的共享服务：设置、日志、保存目录与线路学习。

页面只通过它与外壳打交道，彼此之间互不引用，主窗口也不必知道页面内部细节。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from hf_downloader.core.network_route import Route
from hf_downloader.core.settings_store import AppSettings
from hf_downloader.ui.log_panel import CollapsibleLogPanel


@dataclass
class AppContext:
    settings: AppSettings
    log: CollapsibleLogPanel
    schedule_save: Callable[[], None]
    # 主窗口「保存到」输入框的当前内容（两个页面共用一个保存根目录）
    save_root: Callable[[], str]
    # 某次请求或下载实际在哪条线路上成功 / 换到了哪条线路，自动模式据此记住更好用的线路
    note_route_used: Callable[[Route], None]

    def routes(self) -> tuple[Route, Route | None]:
        return self.settings.routes()
