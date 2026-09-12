from pathlib import Path

from phase7_source_adjudication import validate_batch


def test_validate_batch_checks_action_and_agreement():
    payload = {
        "schema": "source_reaudit_adjudication_batch_v1",
        "method_results_used": False,
        "human_review": False,
        "items": [{
            "case_id": "d-1-2", "initial_verdict": "exclude", "final_verdict": "accept",
            "agrees_with_initial": False, "reason_zh": "合法重写", "evidence_signals": ["comment"],
            "repair_action": "none",
        }],
    }
    assert validate_batch(payload, Path("batch.json")) == []


def test_validate_batch_rejects_wrong_action():
    payload = {
        "schema": "source_reaudit_adjudication_batch_v1",
        "method_results_used": False,
        "human_review": False,
        "items": [{
            "case_id": "d-1-2", "initial_verdict": "exclude", "final_verdict": "exclude",
            "agrees_with_initial": True, "reason_zh": "破坏", "evidence_signals": ["text"],
            "repair_action": "none",
        }],
    }
    assert any("action_verdict_mismatch" in error for error in validate_batch(payload, Path("batch.json")))
