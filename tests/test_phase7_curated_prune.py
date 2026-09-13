import json

import pytest
from phase7_curated_prune import run


def test_requires_exact_flagged_document_coverage(tmp_path, monkeypatch):
    base = tmp_path / "base"
    base.mkdir()
    (base / "manifest.json").write_text("{}")
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"source_scope_documents_needing_review": ["doc-a"]}))
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "base_run": str(base),
        "base_manifest_sha256": "unused",
        "question_audit": str(audit),
        "question_audit_sha256": "unused",
        "decisions": [],
    }))
    monkeypatch.setattr("phase7_curated_prune.verify_run", lambda _: {})
    monkeypatch.setattr("phase7_curated_prune.digest", lambda _: "unused")

    with pytest.raises(ValueError, match="exactly"):
        run(plan)
