import json

from phase7_question_audit import load_review_items


def _review(question_id):
    return {"question_id": question_id}


def test_load_review_items_applies_document_include_and_exclude(tmp_path):
    old = tmp_path / "old.json"
    repair = tmp_path / "repair.json"
    old.write_text(json.dumps({"items": [_review("doc-a:q1"), _review("doc-b:q1")]}))
    repair.write_text(json.dumps({"items": [_review("doc-a:q1"), _review("doc-c:q1")]}))

    items, provenance = load_review_items(
        [
            {"path": str(old), "exclude_document_ids": ["doc-a"]},
            {"path": str(repair), "include_document_ids": ["doc-a"]},
        ],
        {"doc-a:q1", "doc-b:q1"},
    )

    assert [item["question_id"] for item in items] == ["doc-b:q1", "doc-a:q1"]
    assert [item["selected_questions"] for item in provenance] == [1, 1]
