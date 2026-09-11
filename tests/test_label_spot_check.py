import json
from pathlib import Path

import pytest
from dataset_pilot import write_json
from label_spot_check import sample, summarise, summarise_items


def inputs_fixture(root: Path):
    cohort = root / "primary_ai_consistent"
    cases, questions, reviews = [], [], []
    for doc, lang in (("zh-1", "zh"), ("zh-2", "zh"), ("en-1", "en"), ("en-2", "en")):
        old, new = f"{doc} old text with the answer inside", f"{doc} new text with the answer inside and more"
        cases.append({"id": doc, "document_id": doc, "language": lang, "old_text": old, "new_text": new,
                      "old_revision": 1, "new_revision": 2, "source_urls": ["u1", "u2"]})
        for k, state in ((1, "stable"), (2, "introduced")):
            labels = {"old": {"answerable": state == "stable", "evidence_sets": [[[0, 8]]] if state == "stable" else [],
                              "answer_draft": "a", "answer_zh": "答", "na_reason": None if state == "stable" else "absent"},
                      "new": {"answerable": True, "evidence_sets": [[[0, 8], [9, 12]]], "answer_draft": "a", "answer_zh": "答"}}
            qid = f"{doc}:supplement-q{k}"
            questions.append({"id": qid, "document_id": doc, "language": lang, "query_text": f"Q{k}", "question_zh": f"问{k}",
                              "labels": labels, "answer_state": state})
            reviews.append({"question_id": qid, "labels": {"old": {"verdict": "accept"}, "new": {"verdict": "accept"}}})
    cohort.mkdir(parents=True)
    write_json(cohort / "cases.json", cases)
    write_json(cohort / "questions.json", {"questions": questions})
    write_json(cohort / "ai_reviews.json", {"reviews": reviews})
    return root


def test_sample_is_stratified_deterministic_and_refuses_overwrite(tmp_path):
    inputs = inputs_fixture(tmp_path / "inputs")
    a = sample(inputs, ["primary_ai_consistent"], 3, 7, tmp_path / "a")
    b = sample(inputs, ["primary_ai_consistent"], 3, 7, tmp_path / "b")
    assert [i["id"] for i in a] == [i["id"] for i in b] and len(a) == 6
    assert {i["language"] for i in a} == {"zh", "en"}
    assert any(not i["answerable"] for i in a) and any(i["answerable"] for i in a)
    item = next(i for i in a if i["answerable"] and i["version"] == "new")
    text = f"{item['document_id']} new text with the answer inside and more"
    assert item["evidence_excerpts"] == [f"{text[0:8]} … {text[9:12]}"] and item["ai_verdict"] == "accept"
    assert all(i["judgment"] is None for i in a)
    assert "判断：______" in (tmp_path / "a/form.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        sample(inputs, ["primary_ai_consistent"], 3, 7, tmp_path / "a")


def test_summarise_requires_every_judgment_and_reports_rates(tmp_path):
    inputs = inputs_fixture(tmp_path / "inputs")
    sample(inputs, ["primary_ai_consistent"], 2, 1, tmp_path / "s")
    items_path = tmp_path / "s/items.json"
    data = json.loads(items_path.read_text())
    with pytest.raises(ValueError):
        summarise_items(data)
    for n, item in enumerate(data["items"]):
        item["judgment"] = "no" if n == 0 else "yes"
        item["note"] = "quote too short" if n == 0 else ""
    items_path.write_text(json.dumps(data, ensure_ascii=False))
    rep = summarise(items_path, tmp_path / "reports/label_spot_check_001")
    assert rep["overall"] == {"items": 4, "yes": 3, "no": 1, "uncertain": 0, "agreement": 0.75}
    assert sum(b["items"] for b in rep["by_language"].values()) == 4 and rep["labels_modified"] is False
    assert rep["disagreements"][0]["note"] == "quote too short"
    md = (tmp_path / "reports/label_spot_check_001.md").read_text(encoding="utf-8")
    assert "同意 3 / 4（75%）" in md
    with pytest.raises(ValueError):
        summarise(items_path, tmp_path / "reports/label_spot_check_001")
