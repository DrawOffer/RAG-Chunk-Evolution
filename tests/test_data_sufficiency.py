import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "sufficiency", ROOT / "scripts/assess_data_sufficiency.py"
)
assessment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assessment)


def workload_row(doc, fixed, recursive, identical=False):
    return {
        "document_id": doc,
        "status": "success",
        "minimum_source_tokens": 1200,
        "identical_canonical_text": identical,
        "methods": {
            "fixed": {"RER_compute": fixed},
            "recursive": {"RER_compute": recursive},
        },
    }


def test_planning_uses_independent_document_differences():
    rows = [workload_row("a", 1, 0), workload_row("a", 0, 0), workload_row("b", 0, 1)]
    docs = assessment.paired_document_means(rows)
    # Two transitions in a must not give a twice the weight of b.
    assert [r["paired_difference_fixed_minus_recursive"] for r in docs] == [0.5, -1]
    assert sum(r["paired_difference_fixed_minus_recursive"] for r in docs) / len(docs) == -0.25
    assert assessment.required_n(0.2, 0.1) == 32
    assert assessment.required_n(0.2, 0.05) >= 4 * 32 - 3
    assert assessment.required_n(0.2, 0.1, alpha=0.05 / 6) > 32
    with pytest.raises(ValueError):
        assessment.required_n(0, 0.1)


@pytest.mark.parametrize("split", ["train", "test"])
def test_held_out_workload_is_rejected_before_access(split):
    with pytest.raises(ValueError, match="restricted to dev"):
        assessment.dev_workload(split, None, None, None, None)


def test_config_rejects_scope_or_parameter_drift():
    lock = json.loads((ROOT / "configs/data_sufficiency_001.json").read_text())
    config = json.loads((ROOT / "configs/diagnostic_001.json").read_text())
    assessment.validate_config(lock, config)
    lock["workload_scope"] = ["dev", "test"]
    with pytest.raises(ValueError, match="workload_scope"):
        assessment.validate_config(lock, config)
    lock["workload_scope"] = ["dev"]
    config["chunking"]["target"] = 256
    with pytest.raises(ValueError, match="chunking"):
        assessment.validate_config(lock, config)


def test_inventory_preserves_gaps_and_noops_without_exporting_text(tokenizer):
    secret_text = "fixture body must remain local " * 50
    release = {
        "x": {
            "1": {"x-1-0-0": secret_text},
            "2": {"x-2-0-0": secret_text},
            "4": {"x-4-0-0": secret_text + "change"},
        }
    }
    rows, errors = assessment.inventory_split("dev", release, tokenizer)
    assert not errors
    summary = assessment.summarize_inventory(rows)
    assert summary["consecutive_pairs"] == 1
    assert summary["nonconsecutive_gaps"] == 1
    assert summary["identical_text_pairs"] == 1
    eligible = summary["eligibility_both_versions_minimum_tokens"]["1024"]
    assert eligible["documents_with_at_least_one_pair"] == 1
    assert eligible["documents_with_text_changed_pair"] == 0
    assert secret_text not in json.dumps(rows)


def test_changed_subset_drops_noops_then_reaverages_documents():
    rows = [workload_row("a", 0, 0, True), workload_row("a", 1, 0), workload_row("b", 0, 0)]
    results = assessment.sensitivity_summary(rows)
    assert results["min1024_all_pairs"]["difference_mean"] == 0.25
    assert results["min1024_changed_only"]["difference_mean"] == 0.5
    assert results["min4096_all_pairs"]["n_documents"] == 0


def test_run_never_overwrites_previous_output(tmp_path):
    marker = tmp_path / "previous_result.json"
    marker.write_text("preserved")
    with pytest.raises(FileExistsError):
        assessment.run(ROOT, tmp_path)
    assert marker.read_text() == "preserved"
