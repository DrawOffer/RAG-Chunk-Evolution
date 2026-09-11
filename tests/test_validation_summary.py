"""Configuration sensitivity must not silently change the compared document pool."""

from copy import deepcopy

import pytest
from basic_validation import METHODS
from summarize_validation_grid import summarize


def fixture_rows():
    return [{"document_id": did, "cohort": "primary_ai_consistent", "language": "en", "method": m,
             "target": t, "status": "success", "workload": {"miss_input_tokens_estimated": 25,
             "full_new_input_tokens_estimated": 100, "new_chunk_tokens": {"p50": t}}}
            for did in ("enwiki-1", "enwiki-2") for m in METHODS for t in (304, 352)]


def test_all_combinations_preserved_without_score_selection():
    result = summarize(fixture_rows(), [304, 352])
    group, = result["groups"]
    assert len(group["conditions"]) == 8
    assert result["selected_configuration"] is None
    assert group["constant_pool_documents"] == 2
    assert all(c["CDC_minus_recursive_pp"] == 0 for c in group["conditions"])


def test_single_configuration_failure_removes_document_only_from_constant_pool():
    rows = fixture_rows()
    rows[-1].update(status="failed", error="native unit too long")
    result = summarize(rows, [304, 352])
    group, = result["groups"]
    assert group["constant_pool_documents"] == 1
    assert group["excluded_from_constant_pool"] == ["enwiki-2"]
    assert len(group["applicability_failures"]) == 1
    assert {c["available_documents"] for c in group["conditions"]} == {1, 2}
    assert {c["constant_pool_documents"] for c in group["conditions"]} == {1}


def test_incomplete_grid_is_rejected():
    with pytest.raises(ValueError, match="Missing"):
        summarize(fixture_rows()[:-1], [304, 352])


def test_duplicate_grid_is_rejected():
    rows = fixture_rows()
    rows.append(deepcopy(rows[0]))
    with pytest.raises(ValueError, match="Duplicate"):
        summarize(rows, [304, 352])


def test_cohort_change_is_rejected():
    rows = fixture_rows()
    rows[-1]["cohort"] = "source_uncertain_diagnostic"
    with pytest.raises(ValueError, match="changes source cohort"):
        summarize(rows, [304, 352])


def test_zero_shared_pool_does_not_become_zero_cost():
    rows = fixture_rows()
    for r in rows:
        r.update(status="failed", error="not supported")
    result = summarize(rows, [304, 352])
    group, = result["groups"]
    assert group["constant_pool_documents"] == 0
    assert all("mean_recompute" not in c for c in group["conditions"])
    assert all(r["CDC_minus_fixed_range_pp"] is None for r in group["ranges"])


def test_aggregate_matching_does_not_imply_every_document_matches():
    rows = fixture_rows()
    for r in rows:
        if r["method"] == "recursive":
            r["workload"]["new_chunk_tokens"]["p50"] = r["target"] * (1.4 if r["document_id"] == "enwiki-1" else .6)
    result = summarize(rows, [304, 352])
    cond = result["groups"][0]["conditions"][0]
    assert cond["aggregate_length_pass"] is True
    assert cond["all_documents_length_pass"] is False
    assert cond["matched_documents"] == 0
