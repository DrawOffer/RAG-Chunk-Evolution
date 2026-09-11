import json

import pytest
from batch1_label_review import acceptance, build_packets, derived_state, summarise
from dataset_pilot import write_json


def fixture():
    text = "Alpha beta gamma delta epsilon zeta."
    cases = [{"document_id": "enwiki-1", "language": "en", "title": "T", "old_text": text, "new_text": text + " eta."}]
    questions = [
        {"id": "enwiki-1:q1", "document_id": "enwiki-1", "language": "en", "query_text": "Q1", "question_zh": "问1",
         "labels": {"old": {"answerable": True, "evidence_sets": [[[0, 10]]], "answer_draft": "a", "answer_zh": "答"},
                    "new": {"answerable": True, "evidence_sets": [[[0, 10], [11, 16]]], "answer_draft": "a", "answer_zh": "答"}}},
        {"id": "enwiki-1:q2", "document_id": "enwiki-1", "language": "en", "query_text": "Q2", "question_zh": "问2",
         "labels": {"old": {"answerable": False, "evidence_sets": [], "answer_draft": None, "answer_zh": None, "na_reason": "absent"},
                    "new": {"answerable": True, "evidence_sets": [[[37, 41]]], "answer_draft": "eta", "answer_zh": "eta"}}}]
    return cases, questions


def review(qid, old="accept", new="accept"):
    def label(v):
        d = {"source_match": "yes", "sufficiency": "yes", "answer_accuracy": "yes"}
        if v != "accept":
            d["sufficiency"] = "issue" if v == "revise" else "unsure"
        return {"verdict": v, "decisions": d, "reason_zh": "理由"}
    return {"question_id": qid, "actor_type": "ai_reviewer", "human_gold": False,
            "labels": {"old": label(old), "new": label(new)},
            "source_scope": {"verdict": "accept", "reason_zh": "同一文章"},
            "answer_state": {"verdict": "accept", "reason_zh": "一致"},
            "edit_relatedness": {"verdict": "uncertain", "reason_zh": "未声明"}}


def test_packets_carry_excerpts_and_texts_without_touching_labels(tmp_path):
    cases, questions = fixture()
    before = json.dumps(questions, sort_keys=True)
    index = build_packets(questions, cases, tmp_path / "packets")
    assert index == [{"document_id": "enwiki-1", "questions": 2}]
    packet = json.loads((tmp_path / "packets/enwiki-1.json").read_text())
    q1 = packet["questions"][0]
    assert q1["labels"]["new"]["evidence_excerpts"] == ["Alpha beta … gamma"]
    assert q1["derived_answer_state"] == "stable_or_changed" and packet["questions"][1]["derived_answer_state"] == "introduced"
    assert (tmp_path / "packets/sources/enwiki-1-new.txt").read_text().endswith("eta.")
    assert "reviews.json" in (tmp_path / "packets/README.md").read_text(encoding="utf-8")
    assert json.dumps(questions, sort_keys=True) == before
    with pytest.raises(ValueError):
        build_packets(questions, cases, tmp_path / "packets")


def test_summary_uses_batch_two_contract_and_reports_rates(tmp_path):
    cases, questions = fixture()
    reviews = [review("enwiki-1:q1"), review("enwiki-1:q2", old="revise")]
    rep = acceptance(questions, reviews)
    assert rep["overall"] == {"version_labels": 4, "accept": 3, "revise": 1, "uncertain": 0, "acceptance": 0.75,
                              "dimension_yes": {"source_match": 4, "sufficiency": 3, "answer_accuracy": 4}}
    assert rep["by_answerable"]["unanswerable"]["accept"] == 0 and rep["flagged"][0]["version"] == "old"
    with pytest.raises(ValueError):
        acceptance(questions, reviews[:1])
    qp, rp = tmp_path / "questions.json", tmp_path / "reviews.json"
    write_json(qp, {"questions": questions})
    write_json(rp, reviews)
    out = summarise(qp, rp, tmp_path / "reports/comparison_label_review_001", "test-model")
    assert out["overall"]["accept"] == 3
    md = (tmp_path / "reports/comparison_label_review_001.md").read_text(encoding="utf-8")
    assert "接受 3 / 4（75%）" in md and "enwiki-1:q2" in md
    assert derived_state({"old": {"answerable": False}, "new": {"answerable": False}}) == "unanswerable_both"
