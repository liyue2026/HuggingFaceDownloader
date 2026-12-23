"""核心数据结构定义（纯 Python，不依赖 Qt）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .i18n import t


@dataclass(frozen=True)
class ParsedRepoInput:
    """智能解析后的 Hugging Face 仓库输入信息。"""

    repo_id: str
    repo_type: str = "model"  # "model" | "dataset" | "space" | "bucket"
    revision: str | None = None
    subpath: str | None = None


@dataclass(frozen=True)
class ParsedNamespaceInput:
    """用户或组织主页输入（如 https://huggingface.co/xtools-at），用于整号批量下载。"""

    namespace: str


@dataclass
class NamespaceRepo:
    """作者/组织名下的单个仓库或 Bucket 条目（批量下载清单的一行）。"""

    repo_id: str
    repo_type: str  # "model" | "dataset" | "space" | "bucket"
    last_modified: str = ""
    private: bool = False
    gated: bool = False
    # 列举接口不返回模型/数据集体积，需逐个解析文件树后回填；Bucket 列举时即可得知
    size: int | None = None
    file_count: int | None = None

    @property
    def key(self) -> str:
        """跨类型唯一键（同一作者可能有同名的模型与数据集）。"""
        return f"{self.repo_type}:{self.repo_id}"


@dataclass
class RepoFileEntry:
    """仓库内单个文件的元数据与本地状态。"""

    path: str
    name: str
    parent_dir: str
    size: int
    blob_id: str
    lfs_sha256: str | None = None
    xet_hash: str | None = None
    local_status: str = "missing"  # "missing" | "verified" | "resumable" | "size_matched"
    downloaded_bytes: int = 0
    shard_group_id: str | None = None
    shard_index: int | None = None
    shard_total: int | None = None

    @property
    def expected_etag(self) -> str:
        """返回与 huggingface_hub 一致的校验 ETag（LFS 文件优先用 sha256）。"""
        return self.lfs_sha256 or self.blob_id

    @property
    def is_xet(self) -> bool:
        """远端树元数据是否标注了 Xet 存储哈希。"""
        return bool(self.xet_hash)

    @property
    def is_lfs(self) -> bool:
        """是否为 LFS 大文件。"""
        return bool(self.lfs_sha256)


@dataclass
class RepoSnapshot:
    """某一分支/提交快照下的完整仓库文件树信息。"""

    repo_id: str
    repo_type: str
    revision: str
    commit_hash: str
    branches: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    files: list[RepoFileEntry] = field(default_factory=list)
    total_size: int = 0


@dataclass(frozen=True)
class ShardWarning:
    """分卷文件不完整告警。"""

    group_id: str
    display_name: str
    selected_count: int
    expected_total: int
    available_count: int
    missing_selected_paths: tuple[str, ...]
    missing_remote_indices: tuple[int, ...]


@dataclass(frozen=True)
class DiskSpaceReport:
    """目标落盘路径的磁盘空间评估结果。"""

    target_dir: str
    drive_label: str
    total_bytes: int
    free_bytes: int
    selected_total_bytes: int
    already_on_disk_bytes: int
    remaining_need_bytes: int
    recommended_free_bytes: int
    level: str  # "ok" | "warn_c_drive" | "warn_tight" | "blocked_insufficient"
    message: str


@dataclass(frozen=True)
class ErrorAdvice:
    """向用户展示的排障建议（保留翻译键与参数，切换语言时可原地重新渲染）。"""

    code: str
    short_title: str
    friendly_hint: str
    raw_detail: str
    retryable: bool = False
    # 429 限速时接口给出的配额重置秒数（批量统计据此自动等待后重试）
    retry_after_seconds: int | None = None
    title_key: str = ""
    hint_key: str = ""
    fmt_kwargs: tuple[tuple[str, Any], ...] = ()

    def localized_title(self) -> str:
        """按当前界面语言重新渲染简短标题；若构造时未提供键则回退原文本。"""
        if self.title_key:
            return t(self.title_key, **dict(self.fmt_kwargs))
        return self.short_title

    def localized_hint(self) -> str:
        """按当前界面语言重新渲染排障建议；若构造时未提供键则回退原文本。"""
        if self.hint_key:
            return t(self.hint_key, **dict(self.fmt_kwargs))
        return self.friendly_hint
