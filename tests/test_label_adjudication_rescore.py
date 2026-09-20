import copy
import json
from pathlib import Path

import pytest

from label_adjudication_rescore import apply_decisions, rescore_rows

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    text = "alpha evidence omega"
    source_hash = "source-hash"
    cases = [{
        "document_id": "d", "old_text": text, "new_text": text,
        "old_revision": 1, "new_revision": 2, "source_sha256": [source_hash, source_hash],
    }]
    questions = {"questions": [{
        "id": "d:q1", "document_id": "d", "source_sha256": [source_hash, source_hash],
        "answer_state": "introduced", "annotation_provenance": "agent_draft_not_human_gold",
        "human_review": "pending",
        "labels": {
            "old": {"answerable": False, "evidence_sets": [], "na_reason": "missing"},
            "new": {"answerable": True, "evidence_sets": [[[6, 14]]], "na_reason": None},
        },
    }]}
    rows = {"rows": [{
        "pool": "common_success", "question_id": "d:q1", "document_id": "d", "language": "en",
        "side": "old", "method": "fixed", "answerable": False, "status": "success",
        "evidence_recall": None, "na_reason": "draft_unanswerable", "auxiliary_top_k": {},
        "retrieved": [{"document_id": "d", "version_id": "1", "source_spans": [[0, 20]]}],
    }]}
    decision = {
        "question_id": "d:q1", "version": "old", "source_hash": source_hash,
        "expected_old_label": {"answerable": False, "evidence_sets": []},
        "replacement_label": {"answerable": True, "evidence_sets": [[[6, 14]]], "na_reason": None},
        "evidence_text_sha256": ["ee8250fb76e094b34b471f13a73dbbe51d1ae142e9df59d7c0d31ec20f0a0a8e"],
        "question_updates": {"answer_state": "stable"},
    }
    return cases, questions, rows, decision


def test_apply_and_rescore_adjudicated_answerable_label():
    cases, questions, rows, decision = fixture()
    revised, changed = apply_decisions(
        questions, cases, [decision], "ai_reviewed_with_human_spot_check_adjudication_not_human_gold"
    )
    assert questions["questions"][0]["labels"]["old"]["answerable"] is False
    assert revised["questions"][0]["labels"]["old"]["answerable"] is True
    assert revised["questions"][0]["answer_state"] == "stable"
    rescored = rescore_rows(rows, revised, cases, changed)
    row = rescored["rows"][0]
    assert row["answerable"] is True and row["evidence_recall"] == 1
    assert row["rescored_from_frozen_selection"] is True
    assert rescored["summaries"][0]["answerable_scored"] == 1


def test_rejects_source_span_hash_mismatch():
    cases, questions, _, decision = fixture()
    broken = copy.deepcopy(decision)
    broken["evidence_text_sha256"] = ["0" * 64]
    with pytest.raises(ValueError, match="evidence text hash mismatch"):
        apply_decisions(questions, cases, [broken], "mixed")


def test_published_adjudication_closes_all_three_disagreements():
    report = json.loads((ROOT / "reports/label_adjudication_001.json").read_text())
    assert report["scorable_labels"] == {
        "after": 332,
        "after_by_language": {"en": 178, "zh": 154},
        "before": 330,
        "before_by_language": {"en": 177, "zh": 153},
        "potential": 464,
    }
    decisions = {row["id"]: row for row in report["decisions"]}
    assert set(decisions) == {
        "enwiki-81036:supplement-q1:v1",
        "zhwiki-2107:supplement-q1:v1",
        "zhwiki-132000:supplement-q1:v1",
    }
    assert decisions["zhwiki-2107:supplement-q1:v1"]["answerable_after"] is False
    for label_id in ("enwiki-81036:supplement-q1:v1", "zhwiki-132000:supplement-q1:v1"):
        assert decisions[label_id]["answerable_after"] is True
        assert set(decisions[label_id]["common_success_scores"].values()) == {1}
