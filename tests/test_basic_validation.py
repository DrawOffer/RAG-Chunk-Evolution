"""Foundation checks use committed summaries or explicit toy inputs, never qrels."""

from copy import deepcopy
from pathlib import Path

import pytest
from basic_validation import (
    length_audit,
    paired,
    read,
    recompute,
    run,
    sha,
    source_audit,
    unique,
    verify_case,
    write,
)

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "configs/basic_validation_001.json"


@pytest.fixture
def inputs():
    plan = read(PLAN)
    return (plan, read(ROOT/plan["source_report"]), read(ROOT/plan["workflow"]),
            read(ROOT/plan["curation"]), read(ROOT/plan["experiment_report"]))


def test_source_manifest_consistency_does_not_promote_reserved_sources(inputs):
    plan, source, workflow, curation, experiment = inputs
    result = source_audit(source, workflow, curation, experiment)
    assert result["documents"] == 24
    reserved = [r for r in result["rows"] if r["cohort"] == "source_uncertain_diagnostic"]
    assert len(reserved) == 6
    assert sum(r["size_band"] in {"large", "extreme"} for r in reserved) == 5
    assert result["raw_source_quality_verified"] is False
    assert result["new_source_approvals"] == 0
    assert result["excluded_pairs_checked"] == 9


def test_rejects_cohort_overlap(inputs):
    _, source, workflow, curation, experiment = inputs
    group = workflow["cohorts"]["source_uncertain_diagnostic"]
    group["document_ids"].append(workflow["cohorts"]["primary_ai_consistent"]["document_ids"][0])
    with pytest.raises(ValueError, match="overlapping"):
        source_audit(source, workflow, curation, experiment)


def test_rejects_silent_source_promotion(inputs):
    _, source, workflow, curation, experiment = inputs
    source["provenance"][0]["drafter_source_verdict"] = "uncertain"
    with pytest.raises(ValueError, match="silently promoted"):
        source_audit(source, workflow, curation, experiment)


def test_rejects_curated_excluded_pair(inputs):
    _, source, workflow, curation, experiment = inputs
    curation["excluded_cases"].append({"case_id": source["source_features"][0]["case_id"]})
    with pytest.raises(ValueError, match="Excluded revision"):
        source_audit(source, workflow, curation, experiment)


def test_rejects_duplicate_source_identity(inputs):
    _, source, workflow, curation, experiment = inputs
    source["source_features"].append(deepcopy(source["source_features"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        source_audit(source, workflow, curation, experiment)


def test_rejects_changed_source_revision_binding(inputs):
    _, source, workflow, curation, experiment = inputs
    source["provenance"][0]["source_urls"][0] += "bad"
    with pytest.raises(ValueError, match="Revision identity"):
        source_audit(source, workflow, curation, experiment)


def test_rejects_missing_document_method_record(inputs):
    plan, _, _, _, experiment = inputs
    experiment["cohorts"]["primary_ai_consistent"]["per_document"].pop()
    with pytest.raises(ValueError, match="document-method"):
        length_audit(experiment, plan)


def test_length_audit_preserves_failures_and_marks_posthoc_selection(inputs):
    plan, _, _, _, experiment = inputs
    result = length_audit(experiment, plan)
    groups = {(g["cohort"], g["language"]): g for g in result["groups"]}
    zh = groups["primary_ai_consistent", "zh"]
    en = groups["primary_ai_consistent", "en"]
    assert (zh["full_documents"], zh["common_documents"], zh["length_matched_documents"]) == (6, 5, 1)
    assert (en["common_documents"], en["length_matched_documents"]) == (12, 5)
    assert zh["failed_document_ids"] == ["zhwiki-43886"]
    assert all(c["ci95_pp"] is None for c in zh["comparisons"] if c["subset"].endswith("posthoc"))
    assert "not a causal control" in result["selection_warning"]


def test_metadata_audit_does_not_read_method_scores(inputs):
    _, source, workflow, curation, experiment = inputs
    before = source_audit(source, workflow, curation, experiment)
    for group in experiment["cohorts"].values():
        for row in group["per_document"]:
            row["workload"] = {"irrelevant": 999999}
    assert source_audit(source, workflow, curation, experiment) == before


@pytest.mark.parametrize("values,n", [([], 0), ([1.0], 1), ([1.0, 2.0], 2)])
def test_no_bootstrap_interval_for_insufficient_documents(inputs, values, n):
    result = paired(values, inputs[0])
    assert result["documents"] == n
    assert result["ci95_pp"] is None


def test_paired_resampling_is_deterministic_and_document_weighted(inputs):
    a = paired([.1, -.2, .3], inputs[0])
    b = paired([.1, -.2, .3], inputs[0])
    assert a == b
    assert a["mean_pp"] == pytest.approx(20/3)
    assert a["loo_range_pp"] == pytest.approx([-5, 20])


def test_constant_pairs_have_zero_empirical_interval(inputs):
    assert paired([0, 0, 0], inputs[0])["ci95_pp"] == [0, 0]


@pytest.mark.parametrize("full,miss", [(0, 0), (-1, 0), (10, -1), (10, 11), (True, 1),
                                      (10, float("nan")), (10, float("inf"))])
def test_invalid_workload_never_silently_converted(full, miss):
    with pytest.raises(ValueError):
        recompute({"workload": {"full_new_input_tokens_estimated": full,
                                "miss_input_tokens_estimated": miss}})


def test_full_rebuild_normalizer_is_not_raw_document_length():
    assert recompute({"workload": {"full_new_input_tokens_estimated": 120,
                                   "miss_input_tokens_estimated": 30}}) == .25


def test_input_hash_is_unicode_byte_exact():
    assert sha("电池") == sha("电池".encode())
    assert sha("A B") != sha("A  B")


class CharacterMeter:
    """Toy counter for restore-contract tests, not the experiment's tokenizer."""
    def count(self, text):
        return len(text)


def restored_fixture():
    case = {"document_id": "zhwiki-1", "old_revision": 2, "new_revision": 3,
            "old_text": "旧版", "new_text": "新版"}
    expected = {**case, "source_sha256": [sha("旧版"), sha("新版")], "source_tokens": [2, 2],
                "cohort": "source_uncertain_diagnostic", "language": "zh", "size_band": "large",
                "title": "Toy input"}
    return case, expected


def test_restore_requires_exact_frozen_body():
    case, expected = restored_fixture()
    case["new_text"] += " "
    with pytest.raises(ValueError, match="canonical_body_hash_mismatch"):
        verify_case(case, expected, CharacterMeter())


def test_restore_requires_tokenizer_consistency():
    case, expected = restored_fixture()
    expected["source_tokens"] = [3, 3]
    with pytest.raises(ValueError, match="token_count"):
        verify_case(case, expected, CharacterMeter())


def test_restore_does_not_clear_source_reservation():
    case, expected = restored_fixture()
    assert verify_case(case, expected, CharacterMeter())["cohort"] == "source_uncertain_diagnostic"


def test_restore_rejects_different_revision():
    case, expected = restored_fixture()
    case["new_revision"] = 4
    with pytest.raises(ValueError, match="new_revision"):
        verify_case(case, expected, CharacterMeter())


def test_duplicate_method_keys_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        unique([{"id": 1}, {"id": 1}], lambda r: r["id"])


def test_report_files_cannot_be_overwritten(tmp_path):
    output = tmp_path/"result.json"
    write(output, {"status": "original"})
    with pytest.raises(FileExistsError):
        write(output, {"status": "replacement"})
    assert read(output)["status"] == "original"


def test_full_offline_run_is_replayable_and_not_marked_complete(tmp_path):
    first, second = tmp_path/"first", tmp_path/"second"
    before = {p: sha((ROOT/p).read_bytes()) for p in read(PLAN)["input_sha256"]}
    result = run(ROOT, PLAN, first)
    assert result["foundational_experiments_complete"] is False
    assert result["natural_grid_status"] == "not_run"
    assert result["formal_natural_UAF"] is None
    run(ROOT, PLAN, second)
    for path in first.glob("*.json"):
        assert path.read_bytes() == (second/path.name).read_bytes()
    with pytest.raises(FileExistsError):
        run(ROOT, PLAN, first)
    assert before == {p: sha((ROOT/p).read_bytes()) for p in before}


def test_changed_frozen_input_produces_failure_manifest(tmp_path):
    plan = read(PLAN)
    plan["input_sha256"][plan["source_report"]] = "0"*64
    altered = tmp_path/"plan.json"
    write(altered, plan)
    with pytest.raises(ValueError, match="hash mismatch"):
        run(ROOT, altered, tmp_path/"failed")
    assert read(tmp_path/"failed/manifest.json")["status"] == "failed"
