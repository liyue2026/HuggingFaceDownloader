"""测试作者整号批量下载的落盘目录推导与批量窗口设置持久化。"""

from pathlib import Path

from hf_downloader.core.models import NamespaceRepo
from hf_downloader.core.namespace_catalog import author_dir, batch_local_dir
from hf_downloader.core.settings_store import BATCH_COLUMN_WIDTHS, BATCH_TYPES, load_settings, save_settings


def test_batch_local_dir_separates_types(tmp_path: Path):
    model = NamespaceRepo(repo_id="xtools-at/SmolMed3-3B", repo_type="model")
    dataset = NamespaceRepo(repo_id="xtools-at/SmolMed3-3B", repo_type="dataset")
    bucket = NamespaceRepo(repo_id="xtools-at/precious-datasets", repo_type="bucket")
    assert author_dir(tmp_path, "xtools-at") == tmp_path / "xtools-at"
    assert batch_local_dir(tmp_path, model) == tmp_path / "xtools-at" / "models" / "SmolMed3-3B"
    assert batch_local_dir(tmp_path, dataset) == tmp_path / "xtools-at" / "datasets" / "SmolMed3-3B"
    assert batch_local_dir(tmp_path, bucket) == tmp_path / "xtools-at" / "buckets" / "precious-datasets"
    assert model.key != dataset.key


def test_batch_settings_roundtrip_and_coerce_bad_values(tmp_path: Path):
    cfg = tmp_path / "settings.json"
    settings, _ = load_settings(cfg)
    assert settings.batch_type_filters == list(BATCH_TYPES)
    settings.batch_type_filters = ["model", "bucket"]
    settings.batch_file_preset = "gguf_only"
    settings.batch_unchecked = {"xtools-at": ["model:xtools-at/A"]}
    settings.repo_type = "bucket"
    save_settings(settings, cfg)

    loaded, _ = load_settings(cfg)
    assert loaded.batch_type_filters == ["model", "bucket"]
    assert loaded.batch_file_preset == "gguf_only"
    assert loaded.batch_unchecked == {"xtools-at": ["model:xtools-at/A"]}
    assert loaded.repo_type == "bucket"

    raw = cfg.read_text(encoding="utf-8").replace('"gguf_only"', '"nonsense"')
    raw = raw.replace('"batch_column_widths": [', '"batch_column_widths": [1, ')
    cfg.write_text(raw, encoding="utf-8")
    coerced, _ = load_settings(cfg)
    assert coerced.batch_file_preset == "all"
    assert coerced.batch_column_widths == list(BATCH_COLUMN_WIDTHS)
