from pathlib import Path

import pytest
from dataset_pilot import digest, read_json, write_json
from review_response_analysis import grid_length_matching, run

REPO = Path(__file__).resolve().parents[1]
SUMMARY = REPO / "reports/paper_summary_002.json"
SPOT_CHECKS = [REPO / "reports/label_spot_check_001.json", REPO / "reports/label_spot_check_002.json"]


def grid_fixture(path):
    def triple(targets, old, new, fixed, recursive, cdc):
        return {"targets": dict(zip(("fixed", "recursive", "steadlith_projected"), targets)),
                "old_length_ratio": old, "new_length_ratio": new,
                "length_matched_both_versions": max(old, new) <= 1.15,
                "mean_recompute_fraction": {"fixed": fixed, "recursive": recursive, "steadlith_projected": cdc}}
    triples = [triple((304, 304, 304), 1.04, 1.02, 0.70, 0.40, 0.50),
               triple((304, 352, 304), 1.12, 1.08, 0.70, 0.45, 0.50),
               triple((352, 352, 352), 1.20, 1.10, 0.72, 0.45, 0.75)]
    write_json(path, {"groups": [{"cohort": "primary_ai_consistent", "language": "en", "all_triples": triples,
                                  "matched_triples": 2, "sweep_common_document_ids": ["a", "b"]}]})
    return digest(path.read_bytes())


def test_grid_gates_use_both_versions_and_require_recorded_hash(tmp_path):
    path = tmp_path / "grid.json"
    sha = grid_fixture(path)
    group, = grid_length_matching(path, sha)
    gates = {g["max_min_ratio_limit"]: g for g in group["gates"]}
    assert [gates[x]["conditions"] for x in (1.15, 1.10, 1.05)] == [2, 1, 1]
    assert gates[1.15]["cdc_minus_fixed_pp"] == [-20.0, -20.0] and gates[1.15]["fixed_highest"] == 2
    assert group["recompute_range_over_targets_pp"]["fixed"] == [70.0, 72.0]
    assert group["fixed_minimum_above_maximum"] == {"recursive": True, "steadlith_projected": False}
    with pytest.raises(ValueError):
        grid_length_matching(path, "0" * 64)


@pytest.mark.skipif(not SUMMARY.exists(), reason="frozen summary missing")
def test_frozen_summary_checks_reproduce_table_and_refuse_overwrite(tmp_path):
    report = run(SUMMARY, SPOT_CHECKS, tmp_path / "review_response_001")
    assert report["success_rates"]["primary"]["zh"]["steadlith_projected"] == {
        "attempted": 62, "succeeded": 58, "failed": 4}
    rules = {r["rule"]: r for r in report["cdc_failure_imputation"]["rules"]}
    frozen = next(t for t in read_json(SUMMARY)["primary"]["table2_paired"] if t["language"] == "zh"
                  and t["contrast"] == "CDC minus fixed" and t["metric"] == "recompute_fraction")
    assert rules["exclude_failures"]["paired_pp"]["CDC minus fixed"]["mean_pp"] == round(100 * frozen["mean"], 2)
    assert rules["full_recomputation"]["documents"] == 62
    assert rules["full_recomputation"]["mean_recompute_pp"]["steadlith_projected"] == 57.01
    assert all(r["paired_pp"]["CDC minus fixed"]["ci95_pp"][1] < 0 for r in rules.values())
    labels = report["label_sensitivity"]
    assert labels["articles"]["zh"]["all_methods_full_recall"] == 54
    assert labels["articles"]["en"]["all_methods_full_recall"] == 51
    assert labels["audit_total"] == {"items": 60, "yes": 57, "no": 3, "uncertain": 0}
    assert report["labels_modified"] is False and report["experiments_rerun"] is False
    with pytest.raises(ValueError):
        run(SUMMARY, SPOT_CHECKS, tmp_path / "review_response_001")
