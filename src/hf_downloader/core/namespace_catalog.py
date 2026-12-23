"""作者 / 组织主页整号列举：一次性取回其名下全部模型、数据集、Space 与 Bucket，并推导批量落盘目录。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from huggingface_hub import HfApi

from .disk_guard import sanitize_repo_folder_name, suggest_default_save_root
from .models import NamespaceRepo
from .platform_compat import normalize_display_path
from .repo_parser import configure_hf_http_client

# 批量下载按类型分子目录，避免同一作者的同名模型与数据集互相覆盖
TYPE_FOLDERS = {"model": "models", "dataset": "datasets", "space": "spaces", "bucket": "buckets"}


def _iso(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d") if isinstance(value, datetime) else ""


def list_namespace_repos(
    namespace: str,
    *,
    endpoint: str | None = None,
    token: str = "",
    proxy_mode: str = "system",
    proxy_url: str = "",
) -> list[NamespaceRepo]:
    """列出某作者/组织名下全部公开（及 Token 有权访问的私有）仓库与 Bucket。

    模型/数据集/Space 列举接口不返回体积（usedStorage 不允许在列表里 expand），体积需逐个解析文件树后回填。
    """
    configure_hf_http_client(proxy_mode=proxy_mode, proxy_url=proxy_url)
    api = HfApi(endpoint=endpoint or None, token=token or False)
    repos: list[NamespaceRepo] = []

    for info in api.list_models(author=namespace, expand=["lastModified", "private", "gated"]):
        repos.append(_from_repo_info(info, "model"))
    for info in api.list_datasets(author=namespace, expand=["lastModified", "private", "gated"]):
        repos.append(_from_repo_info(info, "dataset"))
    for info in api.list_spaces(author=namespace, expand=["lastModified", "private"]):
        repos.append(_from_repo_info(info, "space"))
    for bucket in api.list_buckets(namespace=namespace):
        repos.append(
            NamespaceRepo(
                repo_id=bucket.id,
                repo_type="bucket",
                last_modified=_iso(getattr(bucket, "created_at", None)),
                private=bool(bucket.private),
                size=int(bucket.size or 0),
                file_count=int(bucket.total_files or 0),
            )
        )
    return repos


def _from_repo_info(info, repo_type: str) -> NamespaceRepo:
    return NamespaceRepo(
        repo_id=info.id,
        repo_type=repo_type,
        last_modified=_iso(getattr(info, "last_modified", None)),
        private=bool(getattr(info, "private", False)),
        # gated 取值可能是 False / "auto" / "manual"
        gated=bool(getattr(info, "gated", False)),
    )


def author_dir(save_root: str | Path, namespace: str) -> Path:
    """某作者的批量下载根目录：<保存根目录>/<作者>。"""
    root_text = normalize_display_path(save_root)
    root = Path(root_text) if root_text else suggest_default_save_root()
    return root / sanitize_repo_folder_name(namespace)


def batch_local_dir(save_root: str | Path, repo: NamespaceRepo) -> Path:
    """批量下载落盘目录：<保存根目录>/<作者>/<models|datasets|spaces|buckets>/<仓库名>。"""
    owner = repo.repo_id.split("/", 1)[0]
    return author_dir(save_root, owner) / TYPE_FOLDERS[repo.repo_type] / sanitize_repo_folder_name(repo.repo_id)
