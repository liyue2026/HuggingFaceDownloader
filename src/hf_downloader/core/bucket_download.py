"""Bucket（HF Xet 对象存储桶）单文件下载：Xet 高速通道，或 HTTP Range 断点续传。

`hf_hub_download` 不支持 Bucket，官方 `download_bucket_files` 又无法接入逐文件进度与暂停，
因此这里按官方 `xet_get` 的同款调用方式自行组装下载组，并复用 download_worker 的 tqdm 进度代理。
本模块会导入 huggingface_hub，只能在 download_worker 完成缓存目录 / 代理环境隔离之后导入。
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from urllib.parse import quote

from huggingface_hub import HfApi
from huggingface_hub.utils._http import get_session, hf_raise_for_status

from .models import RepoFileEntry
from .repo_parser import incomplete_path_for, write_local_metadata

_CHUNK_SIZE = 1024 * 1024


class BucketFileDownloader:
    """某个 Bucket 的文件下载器，可被下载子进程的多个工作线程并发复用。"""

    def __init__(self, bucket_id: str, *, endpoint: str, token: str, local_dir: Path) -> None:
        self._bucket_id = bucket_id
        self._endpoint = endpoint.rstrip("/")
        self._local_dir = Path(local_dir)
        self._api = HfApi(endpoint=self._endpoint, token=token or False)
        self._headers = self._api._build_hf_headers(token=token or False)
        self._refresh_route: str | None = None
        self._route_lock = threading.Lock()

    def download(self, entry: RepoFileEntry, tqdm_cls: type, *, use_xet: bool) -> None:
        """下载单个文件到 <local_dir>/<path>，成功后写入校验元数据（etag 为 Xet 哈希）。"""
        dest = self._local_dir.joinpath(*[p for p in entry.path.split("/") if p])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if entry.size == 0:
            dest.write_bytes(b"")
        elif use_xet:
            self._download_xet(entry, dest, tqdm_cls)
        else:
            self._download_http(entry, dest, tqdm_cls)
        write_local_metadata(self._local_dir, entry.path, "", entry.expected_etag)

    def _resolve_url(self, rel_path: str) -> str:
        return f"{self._endpoint}/buckets/{self._bucket_id}/resolve/{quote(rel_path, safe='')}"

    def _xet_refresh_route(self, rel_path: str) -> str:
        """Xet 读令牌刷新地址对整个 Bucket 通用，只需对任一文件 HEAD 一次。"""
        with self._route_lock:
            if self._refresh_route is None:
                meta = self._api.get_bucket_file_metadata(self._bucket_id, rel_path)
                self._refresh_route = meta.xet_file_data.refresh_route
            return self._refresh_route

    def _download_xet(self, entry: RepoFileEntry, dest: Path, tqdm_cls: type) -> None:
        from hf_xet import XetFileInfo  # type: ignore[attr-defined]
        from huggingface_hub.utils._xet import get_xet_session, xet_headers_without_auth
        from huggingface_hub.utils._xet_progress_reporting import XetDownloadProgressReporter

        # Xet 可能乱序写块，不能当 HTTP 断点续传的起点，因此用独立后缀放在 .cache 内，完成后再原子挪到位
        part = incomplete_path_for(self._local_dir, entry.path, entry.expected_etag).with_suffix(".xetpart")
        part.parent.mkdir(parents=True, exist_ok=True)
        refresh_route = self._xet_refresh_route(entry.path)
        with XetDownloadProgressReporter(
            reconstruction_desc=entry.name,
            total=entry.size,
            log_level=logging.WARNING,
            tqdm_class=tqdm_cls,
        ) as progress:
            with get_xet_session().new_file_download_group(
                token_refresh_url=refresh_route,
                token_refresh_headers=self._headers,
                custom_headers=xet_headers_without_auth(self._headers),
                progress_callback=progress.update_progress,
            ) as group:
                group.start_download_file(XetFileInfo(entry.xet_hash, entry.size), str(part))
        _finalize(part, dest, entry.size)

    def _download_http(self, entry: RepoFileEntry, dest: Path, tqdm_cls: type) -> None:
        """/buckets/<id>/resolve/<path> 会 302 到 CDN 并支持 Range；httpx 跨域跳转时会自动去掉 Authorization。"""
        part = incomplete_path_for(self._local_dir, entry.path, entry.expected_etag)
        part.parent.mkdir(parents=True, exist_ok=True)
        start = part.stat().st_size if part.is_file() else 0
        if start > entry.size:
            start = 0
        bar = tqdm_cls(total=entry.size, initial=start)

        if start < entry.size:
            headers = dict(self._headers)
            if start:
                headers["Range"] = f"bytes={start}-"
            with get_session().stream("GET", self._resolve_url(entry.path), headers=headers, follow_redirects=True) as resp:
                hf_raise_for_status(resp)
                if start and resp.status_code != 206:
                    # 服务器忽略了 Range，只能从头写
                    bar.update(-start)
                    start = 0
                with open(part, "ab" if start else "wb") as handle:
                    for chunk in resp.iter_bytes(_CHUNK_SIZE):
                        handle.write(chunk)
                        bar.update(len(chunk))
        _finalize(part, dest, entry.size)


def _finalize(part: Path, dest: Path, expected_size: int) -> None:
    actual = part.stat().st_size
    if actual != expected_size:
        raise OSError(f"Bucket file size mismatch: expected {expected_size} bytes, got {actual} (partial file kept for resume)")
    os.replace(part, dest)
