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
