import hashlib
import json
from pathlib import Path

import pytest

from chunkevo.cli import diagnose, export_summary, fetch_asset, sha256
from chunkevo.reporting import write_json


@pytest.fixture
def experiment(tmp_path, monkeypatch, tokenizer):
    config = json.loads(Path("configs/diagnostic_001.json").read_text())
    text = "LOCAL_ONLY_CORPUS_SENTENCE_ABCDEF"
    data = {
        "fixture": {
            "1": {"fixture-1-0-0": text},
            "2": {"fixture-2-0-0": "X" + text},
            "alignment": [],
        }
    }
    data_path, token_path = tmp_path / "raw.json", tmp_path / "tokenizer.json"
    write_json(data_path, data)
    token_path.write_text("placeholder; fixture injects character tokenizer")
    config["dataset"].update(path="raw.json", sha256=sha256(data_path))
    config["tokenizer"].update(path="tokenizer.json", sha256=sha256(token_path))
    config["selection"]["transitions"] = [
        {"document_id": "fixture", "old_version": 1, "new_version": 2}
    ]
    config["chunking"]["target"] = 4
    config_path = tmp_path / "config.json"
    write_json(config_path, config)
    monkeypatch.setattr("chunkevo.cli.HuggingFaceTokenizer", lambda path: tokenizer)
    return tmp_path, config_path, text


def test_reruns_identical_outputs_and_sanitized_exports(experiment):
    root, config, corpus = experiment
    first, status = diagnose(root, config, "first")
    second, status2 = diagnose(root, config, "second")
    assert status == status2 == "success"
    assert sha256(first / "summary.json") == sha256(second / "summary.json")
    assert sha256(first / "diagnostic.html") == sha256(second / "diagnostic.html")
    assert corpus in (first / "diagnostic.html").read_text()
    paths = export_summary(root, first, "report_001")
    for path in paths:
        content = Path(path).read_text()
        assert corpus not in content
        assert '"payload":' not in content
    with pytest.raises(FileExistsError):
        diagnose(root, config, "first")
    with pytest.raises(FileExistsError):
        export_summary(root, first, "report_001")


def test_modified_run_outputs_cannot_be_exported(experiment):
    root, config, _ = experiment
    run, _ = diagnose(root, config, "integrity")
    (run / "summary.json").write_text("{}")
    with pytest.raises(ValueError, match="changed after completion"):
        export_summary(root, run, "tampered")


def test_asset_mismatch_fails_before_experiment(experiment):
    root, config, _ = experiment
    (root / "raw.json").write_text("{}")
    with pytest.raises(ValueError, match="hash mismatch"):
        diagnose(root, config, "corrupt")
    assert not (root / "runs" / "corrupt").exists()


def test_failed_rows_retained_in_manifest_and_denominator(experiment):
    root, path, _ = experiment
    config = json.loads(path.read_text())
    config["embedding_identity"]["max_input_tokens"] = 2
    write_json(path, config)
    run, status = diagnose(root, path, "failure")
    assert status == "failed"
    manifest = json.loads((run / "manifest.json").read_text())
    summary = json.loads((run / "summary.json").read_text())
    assert len(manifest["failures"]) == 2
    assert len(summary["results"]) == 2
    assert summary["aggregates"]["fixed"]["failed"] == 1
    assert summary["aggregates"]["fixed"]["RER_compute"]["mean"] is None


def test_fetch_verifies_download_and_never_overwrites(tmp_path):
    source = tmp_path / "source"
    source.write_bytes(b"pinned asset")
    config = {
        "path": "cache/asset",
        "url": source.as_uri(),
        "sha256": hashlib.sha256(b"pinned asset").hexdigest(),
    }
    assert fetch_asset(tmp_path, config) == "downloaded_verified"
    assert fetch_asset(tmp_path, config) == "verified_existing"
    source.write_bytes(b"changed upstream")
    assert fetch_asset(tmp_path, config) == "verified_existing"
    with pytest.raises(ValueError, match="Downloaded asset hash"):
        fetch_asset(tmp_path, {**config, "path": "cache/other"})
    assert not (tmp_path / "cache/other").exists()
