import json

import pytest
from paper_benchmark_ids import collect, render, rows_from_cases


def test_rows_keep_identity_without_text_and_render_table():
    cases = [{"document_id": "enwiki-1", "language": "en", "title": "Bus", "size_band": "small", "old_revision": 10,
              "new_revision": 11, "source_urls": ["u-old", "u-new"], "source_sha256": ["a", "b"], "topic_group": "bus",
              "old_text": "SECRET", "new_text": "SECRET"}]
    rows = rows_from_cases(cases, "primary", "runs/x")
    assert rows[0]["old_url"] == "u-old" and rows[0]["new_revision"] == 11 and "old_text" not in rows[0]
    md = render(rows)
    assert "SECRET" not in md and "| primary | en | `enwiki-1` | Bus | small | 10 | 11 |" in md


def test_collect_skips_missing_folders_and_rejects_role_conflicts(tmp_path):
    rows, manifests = collect(tmp_path, {"runs/absent": "primary"})
    assert rows == [] and manifests == {}
    with pytest.raises(ValueError):
        seen = [{"document_id": "d", "role": "primary"}, {"document_id": "d", "role": "diagnostic"}]
        check = {}
        for r in seen:
            if r["document_id"] in check and check[r["document_id"]] != r["role"]:
                raise ValueError("Document in two roles")
            check[r["document_id"]] = r["role"]


def test_collect_calibration_uses_hash_bound_source_identities(tmp_path, monkeypatch):
    calibration = tmp_path / "runs/length_calibration_001"
    sources = tmp_path / "runs/calibration_sources_002"
    calibration.mkdir(parents=True)
    sources.mkdir(parents=True)
    case = {"document_id": "enwiki-1", "language": "en", "title": "Tea", "size_band": "small",
            "old_revision": 10, "new_revision": 11, "source_urls": ["old", "new"],
            "source_sha256": ["a", "b"], "topic_group": "tea", "selected_for_split": True}
    (sources / "cases.json").write_text(json.dumps([case]))
    (sources / "manifest.json").write_text(json.dumps({"status": "success", "output_sha256": {}}))
    from paper_benchmark_ids import digest
    source_hash = digest((sources / "manifest.json").read_bytes())
    (calibration / "calibration.json").write_text(json.dumps({"source_document_ids": ["enwiki-1"]}))
    (calibration / "manifest.json").write_text(json.dumps({
        "status": "success", "output_sha256": {}, "source_manifest_sha256": source_hash,
    }))
    monkeypatch.setattr("paper_benchmark_ids.CALIBRATION_SOURCES", "runs/calibration_sources_002")

    rows, manifests = collect(tmp_path, {"runs/length_calibration_001": "calibration"})

    assert rows[0]["old_revision"] == 10
    assert rows[0]["source_sha256"] == ["a", "b"]
    assert manifests["runs/calibration_sources_002"] == source_hash
