import hashlib
import json
from pathlib import Path

from phase7_source_reaudit import check_case, load_reviews, select_frozen_cases


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_check_case_accepts_bound_adjacent_revisions(tmp_path: Path):
    raw = tmp_path / "1-2-revisions.json"
    raw.write_text(json.dumps({"query": {"pages": {"7": {"pageid": 7, "revisions": [
        {"revid": 1, "parentid": 0}, {"revid": 2, "parentid": 1}
    ]}}}}), encoding="utf-8")
    old, new = "old", "new"
    case = {
        "id": "wiki-7-1-2", "page_id": 7, "old_revision": 1, "new_revision": 2,
        "old_text": old, "new_text": new,
        "source_sha256": [digest(old.encode()), digest(new.encode())],
        "source_tokens": [1, 1],
        "source_urls": ["https://x?oldid=1", "https://x?oldid=2"],
        "assets_sha256": {str(raw): digest(raw.read_bytes())},
        "following_revision_metadata": {"revid": 3, "parentid": 2},
    }
    assert check_case(case, tmp_path) == []


def test_load_reviews_rejects_method_boundary(tmp_path: Path):
    review = {
        "schema": "source_reaudit_batch_v1", "method_results_used": True,
        "human_review": False, "items": []
    }
    (tmp_path / "batch-001.json").write_text(json.dumps(review), encoding="utf-8")
    _, _, errors = load_reviews(tmp_path)
    assert any("method_results_boundary_not_false" in error for error in errors)


def test_select_frozen_cases_accepts_subset_and_preserves_selected_order():
    cases = [
        {"id": "case-a", "document_id": "doc-a"},
        {"id": "case-b", "document_id": "doc-b"},
        {"id": "case-c", "document_id": "doc-c"},
    ]
    selected, errors = select_frozen_cases(cases, ["case-c", "case-a"])
    assert [case["id"] for case in selected] == ["case-c", "case-a"]
    assert errors == []


def test_select_frozen_cases_reports_unknown_and_duplicate_ids():
    selected, errors = select_frozen_cases(
        [{"id": "case-a"}, {"id": "case-a"}], ["missing", "missing"]
    )
    assert selected == []
    assert "duplicate_case_ids" in errors
    assert "duplicate_selected_ids" in errors
    assert "unknown_selected_ids:missing,missing" in errors
