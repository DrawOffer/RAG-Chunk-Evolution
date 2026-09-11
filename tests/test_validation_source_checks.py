"""Literal source checks retain reservations and reject unbound input bytes."""

import json

import pytest
from basic_validation import sha, write
from validation_source_checks import inspect


def make_run(tmp_path, parent=10, cohort="source_uncertain_diagnostic"):
    raw = tmp_path/"raw_snapshots/zh/10-11-revisions.json"
    raw.parent.mkdir(parents=True)
    write(raw, {"query": {"pages": [{"pageid": 147863, "revisions": [
        {"revid": 10, "parentid": 9, "slots": {"main": {"content": "1088年 1088年"}}},
        {"revid": 11, "parentid": parent, "comment": "Toy deletion", "slots": {"main": {"content": "1088年"}}}
    ]}]}})
    case = {"document_id": "zhwiki-147863", "title": "Toy fixture", "page_id": 147863,
            "language": "zh", "old_revision": 10, "new_revision": 11, "cohort": cohort,
            "old_text": "1088年 1088年", "new_text": "1088年",
            "source_sha256": [sha("1088年 1088年"), sha("1088年")],
            "assets_sha256": {"runs/toy/raw_snapshots/zh/10-11-revisions.json": sha(raw.read_bytes())}}
    write(tmp_path/"restored_cases.json", {"cases": [case]})
    write(tmp_path/"manifest.json", {"output_sha256": {"restored_cases.json": sha((tmp_path/"restored_cases.json").read_bytes())}})
    return raw


def test_literal_check_is_not_source_approval(tmp_path):
    make_run(tmp_path)
    result = inspect(tmp_path)
    assert result["source_quality_approved"] is False
    assert result["independent_blind_review"] is False
    case = result["cases"][1]
    assert case["original_cohort"] == "source_uncertain_diagnostic"
    assert case["cohort_changed"] is False
    assert case["checks"][0]["old_wikitext_count"] == 2
    assert case["checks"][0]["new_canonical_count"] == 1


def test_unavailable_sources_are_not_silently_dropped(tmp_path):
    make_run(tmp_path)
    result = inspect(tmp_path)
    assert len(result["cases"]) == 3
    assert sum(c["status"] == "source_unavailable" for c in result["cases"]) == 2


def test_modified_cases_are_rejected(tmp_path):
    make_run(tmp_path)
    with (tmp_path/"restored_cases.json").open("a") as handle:
        handle.write(" ")
    with pytest.raises(ValueError, match="manifest"):
        inspect(tmp_path)


def test_modified_metadata_is_rejected(tmp_path):
    raw = make_run(tmp_path)
    with raw.open("a") as handle:
        handle.write(" ")
    with pytest.raises(ValueError, match="metadata hash"):
        inspect(tmp_path)


def test_non_adjacent_versions_are_rejected(tmp_path):
    make_run(tmp_path, parent=9)
    with pytest.raises(ValueError, match="adjacency"):
        inspect(tmp_path)


def test_bad_canonical_hash_is_rejected_even_when_envelope_is_rebound(tmp_path):
    make_run(tmp_path)
    p = tmp_path/"restored_cases.json"
    data = json.loads(p.read_text())
    data["cases"][0]["new_text"] += " extra"
    p.write_text(json.dumps(data))
    (tmp_path/"manifest.json").write_text(json.dumps({"output_sha256": {"restored_cases.json": sha(p.read_bytes())}}))
    with pytest.raises(ValueError, match="Canonical"):
        inspect(tmp_path)


def test_existing_main_cohort_is_not_rewritten(tmp_path):
    make_run(tmp_path, cohort="primary_ai_consistent")
    assert inspect(tmp_path)["cases"][1]["original_cohort"] == "primary_ai_consistent"
