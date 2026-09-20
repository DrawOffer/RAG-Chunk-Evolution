import json
from pathlib import Path

from label_traceability import compare

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_scoring_inputs_are_not_silently_upgraded_to_human_gold():
    report = json.loads((ROOT / "reports/label_traceability_001.json").read_text())
    assert report["scoring_questions"] == 240
    assert report["scoring_version_labels"] == 480
    assert report["comparison"]["status"] == "missing_final_human_labels"
    assert report["comparison"]["provenance_upgrade_allowed"] is False
    assert [item["questions"] for item in report["scoring_inputs"]] == [52, 36, 152]
    assert [item["annotation_provenance"] for item in report["scoring_inputs"]] == [
        {"agent_draft_not_human_gold": 52},
        {
            "agent_draft_not_human_gold": 34,
            "ai_reviewed_with_human_spot_check_adjudication_not_human_gold": 2,
        },
        {
            "agent_draft_not_human_gold": 151,
            "ai_reviewed_with_human_spot_check_adjudication_not_human_gold": 1,
        },
    ]
    assert [item["human_review"] for item in report["scoring_inputs"]] == [
        {"pending": 52},
        {"pending": 34, "spot_check_disagreement_adjudicated": 2},
        {"pending": 151, "spot_check_disagreement_adjudicated": 1},
    ]
    for item in report["scoring_inputs"]:
        assert item["retrieval_manifest"]["human_gold"] is False
        assert item["retrieval_manifest"]["question_hash_verified"] is True
        assert item["retrieval_results"]["manifest_hash_verified"] is True


def test_exact_manual_mapping_requires_all_identity_and_label_fields():
    scoring = {
        ("q1", "old"): {
            "question_id": "q1",
            "version": "old",
            "source_hash": "abc",
            "answerable": True,
            "evidence_sets": [[[1, 2]]],
        }
    }
    assert compare(scoring, dict(scoring))["status"] == "exact_match"
    changed = json.loads(json.dumps(scoring[("q1", "old")]))
    changed["answerable"] = False
    result = compare(scoring, {("q1", "old"): changed})
    assert result["status"] == "mismatch"
    assert result["field_mismatches"] == [
        {"question_id": "q1", "version": "old", "fields": ["answerable"]}
    ]


def test_manuscript_does_not_claim_unproven_full_manual_mapping():
    manuscript = (ROOT / "paper/main.tex").read_text()
    assert "All 480 version-level labels were manually verified" not in manuscript
    assert "AI-reviewed" in manuscript
    assert "targeted adjudication is not a complete independent human annotation" in manuscript
    assert "yield 332 scorable labels" in manuscript
