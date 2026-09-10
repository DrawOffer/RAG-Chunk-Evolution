from copy import deepcopy

import pytest
from dataset_pilot import digest
from supplement_experiment import validate_cohorts


def fixture():
    cases, questions, reviews, provenance = [], [], [], []
    for i, accepted in enumerate([True, False]):
        doc = f"d{i}"
        case = {"id": doc, "document_id": doc, "language": "zh", "old_text": "abc", "new_text": "def",
                "source_sha256": [digest("abc"), digest("def")]}
        cases.append(case)
        for n in range(2):
            qid = f"{doc}-q{n}"
            questions.append({"id": qid, "case_id": doc, "document_id": doc, "query_text": qid,
                              "source_sha256": case["source_sha256"], "annotation_provenance": "agent_draft_not_human_gold",
                              "labels": {s: {"answerable": True, "evidence_sets": [[[0, 3]]]} for s in ("old", "new")}})
            reviews.append({"question_id": qid, "actor_type": "ai_reviewer", "human_gold": False,
                            **{k: {"verdict": "accept", "reason_zh": "已检查"} for k in ("source_scope", "answer_state", "edit_relatedness")},
                            "labels": {s: {"verdict": "accept", "reason_zh": "已检查",
                                "decisions": {k: "yes" for k in ("source_match", "sufficiency", "answer_accuracy")}}
                                for s in ("old", "new")}})
        provenance.append({"document_id": doc, "drafter_source_verdict": "accept" if accepted else "uncertain",
                           "source_disagreement": not accepted})
    workflow = {"cohorts": {name: {"document_ids": [f"d{i}"], "question_ids": [f"d{i}-q0", f"d{i}-q1"],
                 "documents": 1, "questions": 2, "version_labels": 4, "languages": {"zh": 1}}
                 for i, name in enumerate(("primary_ai_consistent", "source_uncertain_diagnostic"))}}
    return workflow, cases, questions, reviews, provenance


def test_source_quality_grouping_keeps_uncertainty_and_does_not_mutate_labels():
    args = fixture()
    before = deepcopy(args)
    result = validate_cohorts(*args)
    assert result == {"primary_ai_consistent": {"d0"}, "source_uncertain_diagnostic": {"d1"}}
    assert args == before


@pytest.mark.parametrize("error", ["omit", "duplicate", "wrong_group", "unreviewed_label", "source_mismatch"])
def test_supplement_rejects_omissions_label_changes_and_source_disagreement(error):
    workflow, cases, questions, reviews, provenance = fixture()
    if error == "omit":
        questions.pop()
    elif error == "duplicate":
        workflow["cohorts"]["primary_ai_consistent"]["document_ids"].append("d0")
    elif error == "wrong_group":
        workflow["cohorts"]["primary_ai_consistent"]["document_ids"] = ["d1"]
    elif error == "unreviewed_label":
        reviews[0]["labels"]["old"]["verdict"] = "uncertain"
    else:
        questions[0]["source_sha256"] = ["wrong", "wrong"]
    with pytest.raises(ValueError):
        validate_cohorts(workflow, cases, questions, reviews, provenance)


def test_quality_averages_documents_before_pool_and_keeps_na_out():
    from supplement_results import document_scores, mean

    rows = [{"document_id": "a", "status": "success", "evidence_recall": v} for v in [1, None, None]]
    rows += [{"document_id": "b", "status": "success", "evidence_recall": v} for v in [0, 0, 0, 1]]
    rows += [{"document_id": "failed", "status": "failed", "evidence_recall": None}]
    scores = document_scores(rows)
    assert scores == {"a": 1, "b": 0.25}
    assert mean(list(scores.values())) == 0.625
    assert mean([]) is None


def test_uncertainty_uses_document_values_and_skips_tiny_strata():
    from supplement_results import interval

    settings = {"seed": 20260909, "minimum_documents_for_interval": 3, "bootstrap_replicates": 2000}
    assert interval([0.2, -0.1], settings)["ci95"] is None
    actual = interval([0.25, 0.25, 0.25], settings)
    assert actual["ci95"] == [0.25, 0.25]
    assert actual["documents"] == 3 and actual["bootstrap_replicates"] == 2000
