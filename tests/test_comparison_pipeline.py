from copy import deepcopy
from pathlib import Path

import pytest
from comparison_run import selected_sources
from dataset_pilot import digest, write_json
from dense_retrieval import evidence_found, pack_ranked, similarity_scores, validate_questions
from length_calibration import METHODS, choose, settings_for


def test_length_selection_ignores_reuse_and_rejects_one_language_mismatch():
    candidates = [{"id": m, "method": m, "target": 304, "settings": {"target": 304},
                   "failure_count": 0, "document_balanced_medians": {"zh": 300, "en": 310},
                   "reuse_score": 999 if m == "fixed" else 0} for m in METHODS]
    good = choose(candidates)
    assert good["status"] == "passed"
    altered = deepcopy(candidates)
    for c in altered:
        c["reuse_score"] = -999
    assert choose(altered) == good
    candidates[-1]["document_balanced_medians"]["zh"] = 500
    assert choose(candidates)["status"] == "failed"
    candidates[-1]["document_balanced_medians"]["zh"] = 300
    candidates[-1]["failure_count"] = 1
    assert choose(candidates)["status"] == "failed"


def test_calibration_topics_cannot_cross_language_into_comparison(tmp_path):
    case = {"id": "pair", "document_id": "en-2", "topic_group": "coffee", "split": "comparison",
            "eligible_for_development": True, "old_text": "old", "new_text": "new",
            "source_sha256": [digest("old"), digest("new")]}
    write_json(tmp_path / "cases.json", [case])
    write_json(tmp_path / "selected_ids.json", ["pair"])
    write_json(tmp_path / "manifest.json", {"status": "success", "split": "comparison",
        "output_sha256": {p.name: digest(p.read_bytes()) for p in tmp_path.glob("*.json")}})
    cal = {"source_document_ids": ["zh-1"], "source_topic_groups": ["coffee"]}
    with pytest.raises(ValueError, match="topic leaked"):
        selected_sources([tmp_path], cal)
    cal["source_topic_groups"] = ["tea"]
    assert selected_sources([tmp_path], cal) == [case]
    with pytest.raises(ValueError, match="one comparison pair"):
        selected_sources([tmp_path, tmp_path], cal)


def test_budget_counts_complete_inputs_and_skips_unfitting_whole_chunks():
    rows = [{"id": i, "input_tokens_with_special": n} for i, n in enumerate([1500, 700, 548, 1])]
    selected, total = pack_ranked(rows)
    assert [c["id"] for c in selected] == [0, 2] and total == 2048
    assert pack_ranked(rows, candidate_cap=2)[1] == 1500
    with pytest.raises(ValueError):
        pack_ranked([{"input_tokens_with_special": 0}])


def test_similarity_preserves_cosine_geometry_and_rejects_invalid_vectors():
    np = pytest.importorskip("numpy")
    matrix = np.array([[1, 0], [0, 1], [-1, 0], [0.6, 0.8]], dtype=np.float32)
    scores = similarity_scores(matrix, np.array([1, 0], dtype=np.float32))
    np.testing.assert_allclose(scores, [1, 0, -1, 0.6], atol=1e-7)
    with pytest.raises(ValueError, match="Non-finite"):
        similarity_scores(matrix, np.array([np.nan, 0]))
    with pytest.raises(ValueError, match="shape mismatch"):
        similarity_scores(matrix, np.zeros(3))
    with pytest.raises(ValueError, match="Invalid cosine"):
        similarity_scores(matrix * 2, np.array([1, 0]))


def test_repeated_evidence_needs_explicit_alternatives(tmp_path):
    from comparison_questions import build
    from dataset_pilot import read_json

    text = "A supported answer.\n\nOther words.\n\nA supported answer."
    case = {"id": "p", "document_id": "d", "language": "en", "old_text": text,
            "new_text": text, "source_sha256": [digest(text)] * 2}
    source = tmp_path / "sources"
    source.mkdir()
    write_json(source / "cases.json", [case])
    write_json(source / "selected_ids.json", ["p"])
    write_json(source / "manifest.json", {"status": "success", "output_sha256": {
        p.name: digest(p.read_bytes()) for p in source.glob("*.json")}})
    specs = [{"document_id": "d", "questions": [{"query": "What?", "answer": "answer",
              "start": "A supported answer.", "end": "A supported answer."}]}]
    path = tmp_path / "specs.json"
    write_json(path, specs)
    with pytest.raises(ValueError, match="ambiguous"):
        build([source], path, tmp_path / "rejected.json")
    specs[0]["questions"][0]["allow_repeated"] = True
    write_json(path, specs)
    output = tmp_path / "questions.json"
    build([source], path, output)
    alternatives = read_json(output)["questions"][0]["labels"]["old"]["evidence_sets"]
    assert len(alternatives) == 2
    assert all(text[a:b] == "A supported answer." for group in alternatives for a, b in group)


def test_evidence_needs_correct_version_and_source_and_all_required_parts():
    label = {"answerable": True, "evidence_sets": [[[2, 8], [12, 15]]]}
    def c(start, end, doc="d", version="2"):
        return {"document_id": doc, "version_id": version, "source_spans": [[start, end]]}
    assert evidence_found([c(0, 5), c(5, 8), c(12, 17)], label, "d", "2")
    assert not evidence_found([c(0, 5), c(6, 8), c(12, 17)], label, "d", "2")
    assert not evidence_found([c(0, 20, version="1"), c(0, 20, doc="other")], label, "d", "2")
    assert evidence_found([], {"answerable": False, "evidence_sets": []}, "d", "2") is None


def test_draft_labels_are_source_bound_not_chunk_ids():
    case = {"id": "p", "document_id": "d", "old_text": "abcdef", "new_text": "abcdghi",
            "source_sha256": [digest("abcdef"), digest("abcdghi")]}
    q = {"id": "q", "case_id": "p", "document_id": "d", "query_text": "What?",
         "source_sha256": case["source_sha256"], "annotation_provenance": "agent_draft_not_human_gold",
         "labels": {s: {"answerable": True, "evidence_sets": [[[1, 4]]]} for s in ("old", "new")}}
    validate_questions([q], [case])
    q["labels"]["new"]["evidence_sets"] = [[[1, 99]]]
    with pytest.raises(ValueError, match="Invalid source-bound"):
        validate_questions([q], [case])


def test_cdc_source_limit_is_separate_without_changing_native_cuts():
    from chunking_pilot import TokenMeter
    from steadlith_adapter import chunk_projected
    from tokenizers import Tokenizer

    if not Path(".cache/tokenizers/bge-m3.json").exists() or not Path("data/raw/steadlith_runtime_001/_legacy_wire.py").exists():
        pytest.skip("Pinned local CDC/tokenizer integration assets unavailable")
    meter = TokenMeter(Tokenizer.from_file(".cache/tokenizers/bge-m3.json"))
    text = "  First line with words.\n\n中文段落。 Another line.  " * 25
    settings = settings_for("steadlith_projected", 352)
    projected = chunk_projected(text, meter, settings)
    assert "".join(c["payload"] for c in projected) == text
    assert all(c["content_tokens"] <= 512 for c in projected)
    assert chunk_projected(text, meter, {k: v for k, v in settings.items() if k != "source_content_limit"}) == projected
    with pytest.raises(ValueError, match="must cover"):
        chunk_projected(text, meter, {**settings, "source_content_limit": 300})
