"""测试仓库 URL/CLI 输入智能解析与本地已下载文件只读检测。"""

from pathlib import Path

import pytest

from hf_downloader.core.models import ParsedNamespaceInput, ParsedRepoInput, RepoFileEntry
from hf_downloader.core.repo_parser import (
    RepoInputError,
    _short_hash,
    incomplete_path_for,
    inspect_local_files,
    parse_hub_input,
    parse_repo_input,
    write_local_metadata,
)


@pytest.mark.parametrize(
    ("raw", "expected_id", "expected_type", "expected_rev", "expected_subpath"),
    [
        ("Qwen/Qwen2.5-7B-Instruct-GGUF", "Qwen/Qwen2.5-7B-Instruct-GGUF", "model", None, None),
        ("https://huggingface.co/unsloth/DeepSeek-R1-GGUF", "unsloth/DeepSeek-R1-GGUF", "model", None, None),
        (
            "https://huggingface.co/unsloth/DeepSeek-R1-GGUF/tree/main",
            "unsloth/DeepSeek-R1-GGUF",
            "model",
            "main",
            None,
        ),
        (
            "https://huggingface.co/unsloth/DeepSeek-R1-GGUF/tree/dev/Q4_K_M",
            "unsloth/DeepSeek-R1-GGUF",
            "model",
            "dev",
            "Q4_K_M",
        ),
        (
            "https://hf-mirror.com/unsloth/DeepSeek-R1-GGUF/blob/main/DeepSeek-R1-Q4_K_M-00001-of-00002.gguf?download=true",
            "unsloth/DeepSeek-R1-GGUF",
            "model",
            "main",
            "DeepSeek-R1-Q4_K_M-00001-of-00002.gguf",
        ),
        (
            "https://huggingface.co/datasets/wikimedia/wikipedia/tree/main/20231101.zh",
            "wikimedia/wikipedia",
            "dataset",
            "main",
            "20231101.zh",
        ),
        (
            "https://hf.co/spaces/gradio/hello_world",
            "gradio/hello_world",
            "space",
            None,
            None,
        ),
        (
            "hf download bartowski/Llama-3.2-3B-Instruct-GGUF --local-dir ./models",
            "bartowski/Llama-3.2-3B-Instruct-GGUF",
            "model",
            None,
            None,
        ),
        (
            "huggingface-cli download owner/repo.git",
            "owner/repo",
            "model",
            None,
            None,
        ),
    ],
)
def test_parse_repo_input_variants(raw, expected_id, expected_type, expected_rev, expected_subpath):
    parsed = parse_repo_input(raw)
    assert parsed.repo_id == expected_id
    assert parsed.repo_type == expected_type
    assert parsed.revision == expected_rev
    assert parsed.subpath == expected_subpath


@pytest.mark.parametrize("bad", ["", "   ", "only_one_segment", "https://huggingface.co/", "bad/repo/with/.."])
def test_parse_repo_input_invalid(bad):
    if bad == "bad/repo/with/..":
        # 多余非 tree 段仍取前两段
        parsed = parse_repo_input(bad)
        assert parsed.repo_id == "bad/repo"
        return
    with pytest.raises(RepoInputError):
        parse_repo_input(bad)


def test_inspect_local_files_readonly_states(tmp_path: Path):
    commit_hash = "0123456789abcdef0123456789abcdef01234567"
    verified_file = tmp_path / "config.json"
    verified_file.write_bytes(b'{"a":1}')
    mtime = verified_file.stat().st_mtime

    meta_dir = tmp_path / ".cache" / "huggingface" / "download"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "config.json.metadata").write_text(
        f"{commit_hash}\netag_cfg\n{mtime + 2.0}\n",
        encoding="utf-8",
    )

    size_only_file = tmp_path / "sub" / "readme.txt"
    size_only_file.parent.mkdir(parents=True, exist_ok=True)
    size_only_file.write_bytes(b"hello")

    resumable_dir = meta_dir / "weights"
    resumable_dir.mkdir(parents=True, exist_ok=True)
    inc_prefix = _short_hash("part.gguf.metadata")
    (resumable_dir / f"{inc_prefix}.sha_part.incomplete").write_bytes(b"1234")

    entries = [
        RepoFileEntry(path="config.json", name="config.json", parent_dir="", size=7, blob_id="etag_cfg"),
        RepoFileEntry(path="sub/readme.txt", name="readme.txt", parent_dir="sub", size=5, blob_id="etag_txt"),
        RepoFileEntry(
            path="weights/part.gguf",
            name="part.gguf",
            parent_dir="weights",
            size=10,
            blob_id="blob_part",
            lfs_sha256="sha_part",
        ),
        RepoFileEntry(path="missing.bin", name="missing.bin", parent_dir="", size=100, blob_id="blob_miss"),
    ]

    inspect_local_files(entries, local_dir=tmp_path, commit_hash=commit_hash)

    assert entries[0].local_status == "verified"
    assert entries[0].downloaded_bytes == 7
    assert entries[1].local_status == "size_matched"
    assert entries[1].downloaded_bytes == 5
    assert entries[2].local_status == "resumable"
    assert entries[2].downloaded_bytes == 4
    assert entries[3].local_status == "missing"
    assert entries[3].downloaded_bytes == 0


@pytest.mark.parametrize(
    ("raw", "expected_subpath"),
    [
        ("https://huggingface.co/buckets/xtools-at/precious-datasets", None),
        ("https://huggingface.co/buckets/xtools-at/precious-datasets/tree/Astra-CoT-40k", "Astra-CoT-40k"),
        ("hf-mirror.com/buckets/xtools-at/precious-datasets/resolve/Astra-CoT-40k/README.md", "Astra-CoT-40k/README.md"),
    ],
)
def test_parse_bucket_links(raw, expected_subpath):
    parsed = parse_repo_input(raw)
    assert parsed.repo_id == "xtools-at/precious-datasets"
    assert parsed.repo_type == "bucket"
    assert parsed.revision is None
    assert parsed.subpath == expected_subpath


@pytest.mark.parametrize(
    "raw", ["https://huggingface.co/xtools-at", "xtools-at", "hf.co/xtools-at?tab=models", "https://hf-mirror.com/xtools-at/"]
)
def test_parse_hub_input_detects_author_homepage(raw):
    assert parse_hub_input(raw) == ParsedNamespaceInput(namespace="xtools-at")


def test_parse_hub_input_keeps_repo_and_rejects_site_pages():
    parsed = parse_hub_input("https://huggingface.co/datasets/xtools-at/austrian-law-cpt")
    assert parsed == ParsedRepoInput(repo_id="xtools-at/austrian-law-cpt", repo_type="dataset")
    for bad in ("https://huggingface.co/models", "https://huggingface.co/buckets", "collections"):
        with pytest.raises(RepoInputError):
            parse_hub_input(bad)


def test_bucket_entry_verified_by_written_metadata(tmp_path: Path):
    # Bucket 文件以 Xet 哈希充当 blob_id / 校验 ETag，下载后写入官方格式元数据即可被判定为“已完整”
    entry = RepoFileEntry(
        path="sub/data.jsonl", name="data.jsonl", parent_dir="sub", size=5, blob_id="xethash1", xet_hash="xethash1"
    )
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "data.jsonl").write_bytes(b"12345")
    write_local_metadata(tmp_path, entry.path, "", entry.expected_etag)
    inspect_local_files([entry], tmp_path, commit_hash=None)
    assert entry.local_status == "verified"

    # 断点文件命名与官方一致，可被识别为可续传
    other = RepoFileEntry(path="big.bin", name="big.bin", parent_dir="", size=100, blob_id="xh2", xet_hash="xh2")
    part = incomplete_path_for(tmp_path, other.path, other.expected_etag)
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_bytes(b"x" * 40)
    inspect_local_files([other], tmp_path, commit_hash=None)
    assert other.local_status == "resumable" and other.downloaded_bytes == 40
