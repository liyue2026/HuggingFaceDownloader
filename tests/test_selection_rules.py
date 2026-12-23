"""测试大模型快捷筛选与分卷自动识别联动逻辑。"""

from hf_downloader.core.models import RepoFileEntry
from hf_downloader.core.selection_rules import (
    annotate_shard_groups,
    format_bytes,
    get_linked_shard_paths,
    matches_filter,
    parse_shard_filename,
    validate_selected_shards,
)


def _entry(path: str, size: int = 1024) -> RepoFileEntry:
    parts = path.split("/")
    name = parts[-1]
    parent = "/".join(parts[:-1])
    return RepoFileEntry(path=path, name=name, parent_dir=parent, size=size, blob_id="b")


def test_parse_shard_filename_patterns():
    p1 = parse_shard_filename("Q4_K_M/DeepSeek-R1-Q4_K_M-00001-of-00003.gguf")
    p2 = parse_shard_filename("Q4_K_M/DeepSeek-R1-Q4_K_M-00002-of-00003.gguf")
    assert p1 is not None and p2 is not None
    assert p1[0] == p2[0]
    assert p1[1] == 1 and p1[2] == 3
    assert p2[1] == 2 and p2[2] == 3

    p_st = parse_shard_filename("bf16/model-00001-of-00016.safetensors")
    assert p_st is not None and p_st[2] == 16

    assert parse_shard_filename("single-00001-of-00001.gguf") is None
    assert parse_shard_filename("config.json") is None


def test_linked_shards_and_partial_warning():
    files = [
        _entry("Q4_K_M/Model-Q4_K_M-00001-of-00003.gguf", 100),
        _entry("Q4_K_M/Model-Q4_K_M-00002-of-00003.gguf", 100),
        _entry("Q4_K_M/Model-Q4_K_M-00003-of-00003.gguf", 100),
        _entry("IQ2_XS/Model-IQ2_XS-00001-of-00002.gguf", 100),
        _entry("IQ2_XS/Model-IQ2_XS-00002-of-00002.gguf", 100),
        _entry("config.json", 10),
    ]
    annotate_shard_groups(files)

    linked = get_linked_shard_paths(files, "Q4_K_M/Model-Q4_K_M-00002-of-00003.gguf")
    assert linked == [
        "Q4_K_M/Model-Q4_K_M-00001-of-00003.gguf",
        "Q4_K_M/Model-Q4_K_M-00002-of-00003.gguf",
        "Q4_K_M/Model-Q4_K_M-00003-of-00003.gguf",
    ]

    # 选完整分卷无警告
    assert validate_selected_shards(files, set(linked)) == []

    # 漏选分卷产生清晰告警
    partial = {
        "Q4_K_M/Model-Q4_K_M-00001-of-00003.gguf",
        "Q4_K_M/Model-Q4_K_M-00003-of-00003.gguf",
    }
    warnings = validate_selected_shards(files, partial)
    assert len(warnings) == 1
    assert warnings[0].selected_count == 2
    assert warnings[0].expected_total == 3
    assert warnings[0].missing_selected_paths == ("Q4_K_M/Model-Q4_K_M-00002-of-00003.gguf",)


def test_filter_presets_and_keyword():
    files = [
        _entry("bf16/model-00001-of-00002.safetensors", 5_000_000_000),
        _entry("fp8/weights.safetensors", 3_000_000_000),
        _entry("Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf", 2_000_000_000),
        _entry("UD-IQ2_XS/Model-UD-IQ2_XS.gguf", 1_000_000_000),
        _entry("config.json", 2048),
        _entry("README.md", 4096),
    ]

    gguf = [f.path for f in files if matches_filter(f, "gguf_only", "")]
    assert gguf == [
        "Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf",
        "UD-IQ2_XS/Model-UD-IQ2_XS.gguf",
    ]

    no_raw = [f.path for f in files if matches_filter(f, "exclude_raw_weights", "")]
    assert "bf16/model-00001-of-00002.safetensors" not in no_raw
    assert "fp8/weights.safetensors" not in no_raw
    assert "Q4_K_M/Model-Q4_K_M-00001-of-00002.gguf" in no_raw
    assert "config.json" in no_raw

    configs = [f.path for f in files if matches_filter(f, "configs_only", "")]
    assert configs == ["config.json", "README.md"]

    kw_match = [f.path for f in files if matches_filter(f, "all", "ud iq2_xs")]
    assert kw_match == ["UD-IQ2_XS/Model-UD-IQ2_XS.gguf"]


def test_format_bytes():
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024 * 1024) == "1.00 MB"
    assert format_bytes(150 * 1024 * 1024) == "150.0 MB"
