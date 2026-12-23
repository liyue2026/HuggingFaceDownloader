"""面向大模型的筛选规则与分卷文件自动识别、联动逻辑。"""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict

from .models import RepoFileEntry, ShardWarning

# 支持两类主流分卷命名：
# 1) model-00001-of-00004.gguf / Q4_K_M-00001-of-00002.gguf / model-00001-of-00008.safetensors
# 2) model.gguf.part1of3 / model.bin.part01of04
_SHARD_PATTERNS = (
    re.compile(
        r"^(?P<prefix>.+)-(?P<idx>\d{4,5})-of-(?P<total>\d{4,5})\.(?P<ext>gguf|safetensors|bin|pt|pth)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?P<prefix>.+\.(?:gguf|safetensors|bin|pt|pth))\.part(?P<idx>\d+)of(?P<total>\d+)$",
        re.IGNORECASE,
    ),
)

_RAW_WEIGHT_TOKENS = ("bf16", "bfloat16", "fp16", "float16", "fp32", "float32", "fp8", "float8", "original")
_RAW_WEIGHT_EXTS = (".safetensors", ".bin", ".pt", ".pth")
_CONFIG_EXTS = (
    ".json",
    ".txt",
    ".model",
    ".tiktoken",
    ".jinja",
    ".yaml",
    ".yml",
    ".md",
    ".py",
    ".gitattributes",
    ".vocab",
    ".merges",
)
_CONFIG_SIZE_LIMIT = 20 * 1024 * 1024  # 超过 20 MB 的非文本类权重不归入"仅配置与文档"

FILTER_PRESETS = ("all", "gguf_only", "exclude_raw_weights", "configs_only")


def parse_shard_filename(rel_path: str) -> tuple[str, int, int] | None:
    """解析仓库相对路径中的分卷信息。

    返回 ``(shard_group_id, shard_index, shard_total)``；非分卷返回 ``None``。
    """
    normalized = rel_path.replace("\\", "/").strip("/")
    parent = posixpath.dirname(normalized)
    name = posixpath.basename(normalized)

    for idx_pattern, pattern in enumerate(_SHARD_PATTERNS):
        match = pattern.match(name)
        if not match:
            continue
        shard_index = int(match.group("idx"))
        shard_total = int(match.group("total"))
        if shard_total <= 1 or shard_index < 1 or shard_index > shard_total:
            return None
        prefix = match.group("prefix")
        if idx_pattern == 0:
            ext = match.group("ext").lower()
            group_key = f"{parent}/{prefix.lower()}.{ext}|of{shard_total}" if parent else f"{prefix.lower()}.{ext}|of{shard_total}"
        else:
            group_key = f"{parent}/{prefix.lower()}|of{shard_total}" if parent else f"{prefix.lower()}|of{shard_total}"
        return group_key, shard_index, shard_total
    return None


def annotate_shard_groups(files: list[RepoFileEntry]) -> None:
    """就地标注文件列表中的分卷组属性。"""
    for entry in files:
        parsed = parse_shard_filename(entry.path)
        if parsed is None:
            entry.shard_group_id = None
            entry.shard_index = None
            entry.shard_total = None
        else:
            entry.shard_group_id, entry.shard_index, entry.shard_total = parsed


def get_linked_shard_paths(files: list[RepoFileEntry], target_path: str) -> list[str]:
    """给定某分卷路径，返回同分卷组的全部文件相对路径（按分卷序号升序）。"""
    target_entry = next((f for f in files if f.path == target_path), None)
    if target_entry is None or not target_entry.shard_group_id:
        return [target_path] if target_entry is not None else []
    siblings = [f for f in files if f.shard_group_id == target_entry.shard_group_id]
    siblings.sort(key=lambda item: (item.shard_index or 0, item.path))
    return [item.path for item in siblings]


def validate_selected_shards(files: list[RepoFileEntry], selected_paths: set[str]) -> list[ShardWarning]:
    """校验当前已勾选文件集合中是否存在漏选分卷或远端缺卷的情况。"""
    groups: dict[str, list[RepoFileEntry]] = defaultdict(list)
    for entry in files:
        if entry.shard_group_id:
            groups[entry.shard_group_id].append(entry)

    warnings: list[ShardWarning] = []
    for group_id, members in groups.items():
        members.sort(key=lambda item: (item.shard_index or 0, item.path))
        selected_members = [m for m in members if m.path in selected_paths]
        if not selected_members:
            continue

        expected_total = members[0].shard_total or len(members)
        available_indices = {m.shard_index for m in members if m.shard_index is not None}
        missing_remote = tuple(i for i in range(1, expected_total + 1) if i not in available_indices)
        missing_selected = tuple(m.path for m in members if m.path not in selected_paths)

        if missing_selected or missing_remote:
            display_name = members[0].name
            if len(display_name) > 56:
                display_name = display_name[:53] + "..."
            warnings.append(
                ShardWarning(
                    group_id=group_id,
                    display_name=display_name,
                    selected_count=len(selected_members),
                    expected_total=expected_total,
                    available_count=len(members),
                    missing_selected_paths=missing_selected,
                    missing_remote_indices=missing_remote,
                )
            )
    return warnings


def is_raw_weight_entry(entry: RepoFileEntry) -> bool:
    """判断文件是否属于原精度权重（如 bf16 / fp8 / fp16 目录或非量化大权重）。"""
    lower_path = entry.path.lower().replace("\\", "/")
    if lower_path.endswith(".gguf"):
        return False

    segments = [seg for seg in lower_path.split("/")[:-1] if seg]
    for seg in segments:
        # 使用单词分隔符判定目录名，避免误伤常规模型名
        tokens = set(re.split(r"[-_.\s]+", seg))
        if tokens.intersection(_RAW_WEIGHT_TOKENS) or seg in _RAW_WEIGHT_TOKENS:
            return True

    lower_name = entry.name.lower()
    if lower_name.endswith(_RAW_WEIGHT_EXTS):
        name_tokens = set(re.split(r"[-_.\s]+", lower_name))
        if name_tokens.intersection(_RAW_WEIGHT_TOKENS):
            return True
        # 未放在子目录里的顶层 bf16/fp16 safetensors 原权重通常也应排除，仅保留 GGUF 与配置
        if "model" in lower_name or "pytorch_model" in lower_name or "consolidated" in lower_name:
            return True
    return False


def is_config_or_doc_entry(entry: RepoFileEntry) -> bool:
    """判断文件是否属于配置、词表或说明文档。"""
    lower_name = entry.name.lower()
    if lower_name.endswith(_CONFIG_EXTS):
        return entry.size <= _CONFIG_SIZE_LIMIT or lower_name.endswith((".json", ".md", ".txt", ".yaml", ".yml"))
    return False


def matches_filter(entry: RepoFileEntry, preset: str, keyword: str) -> bool:
    """判断文件是否满足预设快捷过滤条件和关键词搜索（大小写不敏感）。"""
    if preset == "gguf_only":
        if not entry.name.lower().endswith(".gguf"):
            return False
    elif preset == "exclude_raw_weights":
        if is_raw_weight_entry(entry):
            return False
    elif preset == "configs_only":
        if not is_config_or_doc_entry(entry):
            return False

    cleaned_kw = keyword.strip().lower()
    if not cleaned_kw:
        return True

    lower_path = entry.path.lower()
    terms = [term for term in cleaned_kw.split() if term]
    return all(term in lower_path for term in terms)


def format_bytes(num_bytes: int | float) -> str:
    """将字节数格式化为易读体积字符串。"""
    value = max(0.0, float(num_bytes))
    units = ("B", "KB", "MB", "GB", "TB")
    idx = 0
    while value >= 1024.0 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    if value >= 100:
        return f"{value:.1f} {units[idx]}"
    return f"{value:.2f} {units[idx]}"
