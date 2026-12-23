"""仓库输入智能解析、HF API 目录树递归拉取与本地已落盘文件只读校验。"""

from __future__ import annotations

import base64
import hashlib
import os
import posixpath
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import httpx
from huggingface_hub import BucketFile, HfApi, set_client_factory
from huggingface_hub.hf_api import RepoFile
from huggingface_hub.utils._http import hf_request_event_hook

from .i18n import t
from .models import ParsedNamespaceInput, ParsedRepoInput, RepoFileEntry, RepoSnapshot
from .selection_rules import annotate_shard_groups

_CLI_PREFIX_RE = re.compile(r"^\s*(?:hf|huggingface-cli)\s+download\s+", re.IGNORECASE)
_REPO_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
_NAMESPACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_HUB_HOST_PREFIXES = ("huggingface.co/", "hf.co/", "hf-mirror.com/")
# URL 第一段为类型前缀；Bucket 是 HF 的 Xet 对象存储桶（非 git 仓库），网页路径为 /buckets/作者/名字
_TYPE_PREFIXES = {
    "models": "model",
    "model": "model",
    "datasets": "dataset",
    "dataset": "dataset",
    "spaces": "space",
    "space": "space",
    "buckets": "bucket",
    "bucket": "bucket",
}
# 主页单段路径中属于 HF 站点功能页而非用户名的保留词
_RESERVED_SINGLE_SEGMENTS = set(_TYPE_PREFIXES) | {
    "collections", "docs", "settings", "organizations", "papers", "pricing", "login", "join", "new", "blog", "api",
}
REPO_TYPES = ("model", "dataset", "space", "bucket")


class RepoInputError(ValueError):
    """仓库地址或 ID 输入格式不合法。"""


def build_hf_client_factory(proxy_mode: str = "system", proxy_url: str = "", timeout: float = 30.0):
    """构造保留 Hugging Face 请求钩子的 httpx.Client 工厂。"""
    cleaned_proxy = proxy_url.strip()

    def _factory() -> httpx.Client:
        kwargs: dict = {
            "event_hooks": {"request": [hf_request_event_hook]},
            "follow_redirects": True,
            "timeout": httpx.Timeout(timeout=timeout, connect=15.0),
        }
        if proxy_mode == "none":
            kwargs["trust_env"] = False
        elif proxy_mode == "manual" and cleaned_proxy:
            kwargs["trust_env"] = False
            kwargs["proxy"] = cleaned_proxy
        else:
            kwargs["trust_env"] = True
        return httpx.Client(**kwargs)

    return _factory


def configure_hf_http_client(proxy_mode: str = "system", proxy_url: str = "") -> None:
    """将指定代理模式应用到 huggingface_hub 全局 HTTP 会话。"""
    set_client_factory(build_hf_client_factory(proxy_mode=proxy_mode, proxy_url=proxy_url))


def detect_system_proxies() -> dict[str, str]:
    """读取 Windows 系统当前代理配置（供界面显示与子进程环境变量同步）。"""
    try:
        return urllib.request.getproxies() or {}
    except Exception:
        return {}


def _input_path_segments(raw_text: str) -> list[str]:
    """把链接 / CLI 命令 / 纯文本统一剥离成 URL 路径段列表（不含域名、query 与锚点）。"""
    text = (raw_text or "").strip().strip('"').strip("'")
    if not text:
        raise RepoInputError(t("input.empty"))

    # 兼容直接粘贴 `hf download owner/repo ...`
    if _CLI_PREFIX_RE.match(text):
        text = _CLI_PREFIX_RE.sub("", text, count=1).strip()
        text = text.split()[0].strip('"').strip("'")

    if "://" in text or text.lower().startswith(_HUB_HOST_PREFIXES):
        if "://" not in text:
            text = "https://" + text
        path_text = urlparse(text).path
    else:
        # 剥离可能残余的 ?query 或 #anchor
        path_text = text.split("?", 1)[0].split("#", 1)[0]
    return [seg for seg in path_text.strip("/").split("/") if seg]


def parse_hub_input(
    raw_text: str, default_repo_type: str = "model"
) -> ParsedRepoInput | ParsedNamespaceInput:
    """解析任意 HF 输入：单段路径（作者/组织主页）返回命名空间，其余按单仓库解析。"""
    segments = _input_path_segments(raw_text)
    if len(segments) == 1 and segments[0].lower() not in _RESERVED_SINGLE_SEGMENTS and _NAMESPACE_RE.match(segments[0]):
        return ParsedNamespaceInput(namespace=segments[0])
    return parse_repo_input(raw_text, default_repo_type=default_repo_type)


def parse_repo_input(raw_text: str, default_repo_type: str = "model") -> ParsedRepoInput:
    """智能解析 HF 网页链接、镜像链接、CLI 下载命令或直接输入的 ``作者/仓库名``（含 Bucket 链接）。"""
    segments = _input_path_segments(raw_text)
    if not segments:
        raise RepoInputError(t("input.no_repo"))

    repo_type = default_repo_type if default_repo_type in REPO_TYPES else "model"
    prefix_type = _TYPE_PREFIXES.get(segments[0].lower())
    if prefix_type:
        repo_type = prefix_type
        segments = segments[1:]

    if len(segments) < 2:
        raise RepoInputError(t("input.need_two_parts"))

    owner, repo_name = segments[0], segments[1]
    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]
    repo_id = f"{owner}/{repo_name}"

    if not _REPO_ID_RE.match(repo_id):
        raise RepoInputError(t("input.bad_chars", repo_id=repo_id))

    revision: str | None = None
    subpath: str | None = None
    rest = segments[2:]
    if repo_type == "bucket":
        # Bucket 没有分支概念：/buckets/作者/名字/tree/<子目录> 或 /resolve/<文件路径>
        if len(rest) >= 2 and rest[0] in {"tree", "blob", "resolve"}:
            subpath = "/".join(rest[1:])
        return ParsedRepoInput(repo_id=repo_id, repo_type=repo_type, revision=None, subpath=subpath)
    if len(rest) >= 2 and rest[0] in {"tree", "blob", "resolve", "raw"}:
        revision = rest[1]
        if len(rest) > 2:
            subpath = "/".join(rest[2:])

    return ParsedRepoInput(
        repo_id=repo_id,
        repo_type=repo_type,
        revision=revision,
        subpath=subpath,
    )


def _short_hash(filename: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha1(filename.encode()).digest()).decode()


def _win_long_path(path: Path) -> Path:
    if os.name != "nt":
        return path
    text = str(path)
    if text.startswith("\\\\?\\"):
        return path
    abs_text = os.path.abspath(text)
    if len(abs_text) > 250:
        return Path("\\\\?\\" + abs_text)
    return path


def metadata_path_for(local_dir: Path, rel_path: str) -> Path:
    """官方 local_dir 规范下某文件的校验元数据路径：<local_dir>/.cache/huggingface/download/<path>.metadata。"""
    rel_parts = [p for p in rel_path.split("/") if p]
    return _win_long_path(
        Path(local_dir) / ".cache" / "huggingface" / "download" / Path(*rel_parts[:-1]) / f"{rel_parts[-1]}.metadata"
    )


def incomplete_path_for(local_dir: Path, rel_path: str, etag: str) -> Path:
    """与 huggingface_hub 相同命名的 .incomplete 断点文件路径（界面据此识别“可续传”）。"""
    meta_path = metadata_path_for(local_dir, rel_path)
    return meta_path.parent / f"{_short_hash(meta_path.name)}.{etag}.incomplete"


def write_local_metadata(local_dir: Path, rel_path: str, commit_hash: str, etag: str) -> None:
    """写入官方格式校验元数据（三行：commit、etag、时间戳），供下次只读检测判定为“已完整”。"""
    meta_path = metadata_path_for(local_dir, rel_path)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(f"{commit_hash}\n{etag}\n{time.time()}\n", encoding="utf-8")


def inspect_local_files(
    files: list[RepoFileEntry],
    local_dir: Path | None,
    commit_hash: str | None = None,
) -> None:
    """只读检测目标落盘目录中的文件是否已完整存在或存在断点文件（绝不新建任何文件或锁）。"""
    if local_dir is None:
        for entry in files:
            entry.local_status = "missing"
            entry.downloaded_bytes = 0
        return

    base_dir = Path(local_dir)

    for entry in files:
        rel_parts = [p for p in entry.path.split("/") if p]
        if not rel_parts:
            entry.local_status = "missing"
            entry.downloaded_bytes = 0
            continue

        file_path = _win_long_path(base_dir.joinpath(*rel_parts))
        metadata_path = metadata_path_for(base_dir, entry.path)
        expected_etag = entry.expected_etag

        if file_path.is_file():
            try:
                stat = file_path.stat()
            except OSError:
                stat = None
            if stat is not None and stat.st_size == entry.size:
                if metadata_path.is_file():
                    try:
                        lines = metadata_path.read_text(encoding="utf-8").splitlines()
                        meta_commit = lines[0].strip() if len(lines) >= 1 else ""
                        meta_etag = lines[1].strip() if len(lines) >= 2 else ""
                        meta_ts = float(lines[2].strip()) if len(lines) >= 3 else 0.0
                        if stat.st_mtime - 1.0 <= meta_ts and (
                            (expected_etag and meta_etag == expected_etag)
                            or (commit_hash and meta_commit == commit_hash)
                        ):
                            entry.local_status = "verified"
                            entry.downloaded_bytes = entry.size
                            continue
                    except Exception:
                        pass
                entry.local_status = "size_matched"
                entry.downloaded_bytes = entry.size
                continue

        # 检测官方 .incomplete 断点文件（可能以 etag 命名或带双引号）
        resumable_bytes = 0
        meta_parent = metadata_path.parent
        if meta_parent.is_dir():
            prefix = _short_hash(metadata_path.name) + "."
            candidates = [f"{prefix}{expected_etag}.incomplete"]
            if expected_etag:
                candidates.append(f"{prefix}\"{expected_etag}\".incomplete")
            for cand_name in candidates:
                inc_path = _win_long_path(meta_parent / cand_name)
                if inc_path.is_file():
                    try:
                        resumable_bytes = max(resumable_bytes, inc_path.stat().st_size)
                    except OSError:
                        pass
            if resumable_bytes == 0:
                try:
                    for item in meta_parent.iterdir():
                        if item.name.startswith(prefix) and item.name.endswith(".incomplete") and item.is_file():
                            resumable_bytes = max(resumable_bytes, item.stat().st_size)
                except OSError:
                    pass

        if resumable_bytes > 0:
            entry.local_status = "resumable"
            entry.downloaded_bytes = min(entry.size, resumable_bytes)
        else:
            entry.local_status = "missing"
            entry.downloaded_bytes = 0


def fetch_repo_snapshot(
    repo_id: str,
    *,
    repo_type: str = "model",
    revision: str = "main",
    endpoint: str | None = None,
    token: str | None = None,
    proxy_mode: str = "system",
    proxy_url: str = "",
    local_dir: Path | None = None,
    include_refs: bool = True,
) -> RepoSnapshot:
    """调用 Hugging Face API 获取分支、精确 commit 以及完整递归文件树（Bucket 走对象存储列举接口）。

    批量统计时传 include_refs=False 省掉分支列表请求，降低触发 429 限速的概率。
    """
    configure_hf_http_client(proxy_mode=proxy_mode, proxy_url=proxy_url)

    api = HfApi(
        endpoint=endpoint or None,
        token=token or None,
    )
    if repo_type == "bucket":
        return _fetch_bucket_snapshot(api, repo_id, local_dir)

    effective_revision = (revision or "main").strip() or "main"

    info = api.repo_info(repo_id=repo_id, repo_type=repo_type, revision=effective_revision)
    commit_hash = getattr(info, "sha", None) or effective_revision

    branches: list[str] = []
    tags: list[str] = []
    if include_refs:
        try:
            refs = api.list_repo_refs(repo_id=repo_id, repo_type=repo_type)
            branches = [ref.name for ref in getattr(refs, "branches", []) if getattr(ref, "name", None)]
            tags = [ref.name for ref in getattr(refs, "tags", []) if getattr(ref, "name", None)]
        except Exception:
            branches = []
            tags = []

    if effective_revision not in branches and effective_revision not in tags:
        branches = [effective_revision] + branches
    elif "main" in branches and branches[0] != "main":
        branches = ["main"] + [b for b in branches if b != "main"]

    files: list[RepoFileEntry] = []
    total_size = 0
    for item in api.list_repo_tree(
        repo_id=repo_id,
        repo_type=repo_type,
        revision=commit_hash,
        recursive=True,
    ):
        if not isinstance(item, RepoFile):
            continue
        rel_path = item.path.replace("\\", "/").strip("/")
        file_size = int(getattr(item, "size", 0) or 0)
        lfs_info = getattr(item, "lfs", None)
        lfs_sha256 = getattr(lfs_info, "sha256", None) if lfs_info is not None else None
        xet_hash = getattr(item, "xet_hash", None)
        entry = _make_entry(rel_path, file_size, str(getattr(item, "blob_id", "") or ""), lfs_sha256, xet_hash)
        files.append(entry)
        total_size += file_size

    files.sort(key=lambda f: f.path.lower())
    annotate_shard_groups(files)
    inspect_local_files(files, local_dir=local_dir, commit_hash=commit_hash)

    return RepoSnapshot(
        repo_id=repo_id,
        repo_type=repo_type,
        revision=effective_revision,
        commit_hash=commit_hash,
        branches=branches,
        tags=tags,
        files=files,
        total_size=total_size,
    )


def _make_entry(rel_path: str, size: int, blob_id: str, lfs_sha256: str | None, xet_hash: str | None) -> RepoFileEntry:
    return RepoFileEntry(
        path=rel_path,
        name=posixpath.basename(rel_path),
        parent_dir=posixpath.dirname(rel_path),
        size=size,
        blob_id=blob_id,
        lfs_sha256=lfs_sha256,
        xet_hash=xet_hash,
    )


def _fetch_bucket_snapshot(api: HfApi, bucket_id: str, local_dir: Path | None) -> RepoSnapshot:
    """列举 Bucket 全部文件。Bucket 无分支与 commit，文件只有 Xet 哈希，故用它充当校验 ETag（blob_id）。"""
    files: list[RepoFileEntry] = []
    for item in api.list_bucket_tree(bucket_id, recursive=True):
        if not isinstance(item, BucketFile):
            continue
        rel_path = item.path.replace("\\", "/").strip("/")
        files.append(_make_entry(rel_path, int(item.size or 0), item.xet_hash, None, item.xet_hash))

    files.sort(key=lambda f: f.path.lower())
    annotate_shard_groups(files)
    inspect_local_files(files, local_dir=local_dir, commit_hash=None)
    return RepoSnapshot(
        repo_id=bucket_id,
        repo_type="bucket",
        revision="",
        commit_hash="",
        files=files,
        total_size=sum(f.size for f in files),
    )


def test_hub_connection(
    *,
    endpoint: str,
    token: str = "",
    proxy_mode: str = "system",
    proxy_url: str = "",
) -> tuple[bool, str]:
    """验证当前线路、代理与 Token 是否可正常通信（供设置界面使用）。"""
    configure_hf_http_client(proxy_mode=proxy_mode, proxy_url=proxy_url)
    api = HfApi(endpoint=endpoint or None, token=token or None)
    started = time.perf_counter()
    if token.strip():
        who = api.whoami(token=token.strip())
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        username = who.get("name") or who.get("fullname") or "?"
        return True, t("conn.ok_token", ms=elapsed_ms, user=username)

    list(api.list_models(limit=1))
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return True, t("conn.ok_public", ms=elapsed_ms)
