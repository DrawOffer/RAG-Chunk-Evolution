import json

import pytest
from phase7_source_review_batch import run


def test_rejects_decision_coverage_mismatch(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "selected_ids.json").write_text(json.dumps(["case-a"]))
    (source / "cases.json").write_text(json.dumps([{"id": "case-a"}]))
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"decisions": []}))
    monkeypatch.setattr("phase7_source_review_batch.verify_run", lambda _: {})

    with pytest.raises(ValueError, match="coverage"):
        run(source, decisions, tmp_path / "out.json")
