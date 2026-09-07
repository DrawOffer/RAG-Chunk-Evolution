import copy
import json
from pathlib import Path

import pytest
from dataset_pilot import (
    build,
    classify,
    digest,
    fetch_asset,
    load_config,
    measure_tokens,
    read_json,
    reconstruct,
    validate_document,
    validate_pack,
)
from pilot_annotations import materialize
from pilot_sources import check_source, normalized_words, probes

ROOT = Path(__file__).resolve().parents[1]


def document(doc_id="fixture", version=1, text=None):
    text = (
        text
        or "One reliable prose sentence records the observed phenomenon in a specific scientific context. "
        * 20
    )
    doc = reconstruct(
        doc_id,
        version,
        {
            str(version): {f"{doc_id}-{version}-0-0": text},
            "arxiv_link": "https://arxiv.org/abs/" + doc_id,
            "license": {str(version): "https://example.org/fixture-license"},
        },
    )
    doc["source_tokens"] = len(text)
    return doc


def annotation_fixture():
    docs = [document(version=v) for v in (1, 2)]
    curation = {
        "schema": "pilot_curation_v1",
        "human_approved": 0,
        "documents": [
            {
                "document_id": "fixture",
                "disposition": "smoke_candidate",
                "canonical_sha256": {d["version_id"]: d["text_sha256"] for d in docs},
            }
        ],
    }
    seed = {
        "query_id": "q1",
        "source_document_id": "fixture",
        "query_text": "What is recorded?",
        "annotation_status": "agent_draft",
        "answers_by_version": {"1": "A phenomenon", "2": "A phenomenon"},
        "evidence_by_version": {
            d["version_id"]: {
                "start": 0,
                "end": 50,
                "span_text_sha256": digest(d["text"][:50]),
                "canonical_sha256": d["text_sha256"],
                "source_sentence_id": d["sentences"][0]["source_sentence_id"],
            }
            for d in docs
        },
    }
    seeds = {"schema": "pilot_question_seeds_v1", "human_reviewed": False, "questions": [seed]}
    return docs, curation, seeds


def test_reconstruction_numeric_order_unicode_and_generated_separators():
    record = {
        "1": {"old-id-1-10-0": "后文", "old-id-1-2-1": "😀\r\nsecond", "old-id-1-2-0": "前文"},
        "arxiv_link": "https://arxiv.org/abs/old/id",
        "license": {"1": "fixture"},
    }
    result = reconstruct("old-id", 1, record)
    assert result["text"] == "前文 😀\nsecond\n\n后文"
    assert result["sentences"][1]["start"] == 3  # Unicode code points, not UTF-8 bytes.
    validate_document(result)


def test_duplicate_keys_and_coordinates_are_not_silently_lost(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"a": 1, "a": 2}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        read_json(path)
    with pytest.raises(ValueError, match="duplicated"):
        reconstruct("x", 1, {"1": {"x-1-0-0": "a", "x-1-00-0": "b"}})


@pytest.mark.parametrize("field", ["source_split", "study_split"])
def test_heldout_split_is_rejected(tmp_path, field):
    config = read_json(ROOT / "configs/dataset_pilot_001.json")
    config[field] = "test"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="development"):
        load_config(path)


@pytest.mark.parametrize("change", ["text", "span", "paragraph", "version"])
def test_source_corruption_is_rejected(change):
    doc = document()
    if change == "text":
        doc["text"] += "corrupted"
    elif change == "span":
        doc["sentences"][0]["end"] -= 1
    elif change == "paragraph":
        doc["paragraphs"][0]["end"] -= 1
    else:
        doc["sentences"][0]["source_sentence_id"] = "fixture-2-0-0"
    with pytest.raises(ValueError):
        validate_document(doc)


def test_tokenizer_normalization_gap_is_visible():
    class TokenizerWithGap:
        def encode(self, text, add_special_tokens=False):
            class Encoding:
                ids = [1]
                offsets = [(0, 1)]

            return Encoding()

    with pytest.raises(ValueError, match="uncovered"):
        measure_tokens(document(text="AB"), TokenizerWithGap())


def test_identical_is_not_invented_as_a_real_edit_and_risk_has_priority():
    old, new = document(), document(version=2)
    assert classify(old, new) == "identical_control"
    new["text_sha256"] = digest("different")
    new["placeholder_char_fraction"] = 0.3
    assert classify(old, new) == "placeholder_risk"


def test_wrong_existing_asset_is_preserved(tmp_path):
    path = tmp_path / "asset.json"
    path.write_text("existing")
    asset = {"path": path.name, "sha256": digest("correct"), "url": "https://example.invalid"}
    with pytest.raises(ValueError, match="SHA-256"):
        fetch_asset(tmp_path, asset)
    assert path.read_text() == "existing"


def test_build_cannot_overwrite_historical_pack(tmp_path):
    marker = tmp_path / "result"
    marker.write_text("preserve")
    with pytest.raises(FileExistsError):
        build(ROOT, ROOT / "configs/dataset_pilot_001.json", tmp_path)
    assert marker.read_text() == "preserve"


def test_pack_rejects_missing_version_duplicate_or_nonconsecutive_pair():
    docs, pairs, plans = [], [], []
    for i in range(10):
        old, new = document(f"fixture-{i}"), document(f"fixture-{i}", 2)
        docs.extend((old, new))
        pairs.append(
            {
                "document_id": old["document_id"],
                "old_version": 1,
                "new_version": 2,
                "stratum": "identical_control",
                "identical_extracted_text": True,
            }
        )
        plans.append(
            {
                **pairs[-1],
                "expected_canonical_sha256": {"1": old["text_sha256"], "2": new["text_sha256"]},
            }
        )
    config = {"transitions": plans}
    assert validate_pack(docs, pairs, config)["status"] == "passed"
    with pytest.raises(ValueError):
        validate_pack(docs[:-1], pairs, config)
    with pytest.raises(ValueError):
        validate_pack(docs[:-1] + [docs[0]], pairs, config)
    broken = copy.deepcopy(pairs)
    broken[0]["new_version"] = 3
    with pytest.raises(ValueError, match="Nonconsecutive"):
        validate_pack(docs, broken, config)


@pytest.mark.parametrize("tamper", ["span", "version", "hash", "approved", "quarantine"])
def test_draft_evidence_guards(tamper):
    docs, curation, seeds = annotation_fixture()
    evidence = seeds["questions"][0]["evidence_by_version"]["1"]
    if tamper == "span":
        evidence["end"] += 1
    elif tamper == "version":
        evidence["source_sentence_id"] = "fixture-2-0-0"
    elif tamper == "hash":
        evidence["canonical_sha256"] = digest("different")
    elif tamper == "approved":
        seeds["human_reviewed"] = True
    else:
        curation["documents"][0]["disposition"] = "quarantine"
    with pytest.raises(ValueError):
        materialize(docs, curation, seeds)


def test_drafts_are_explicitly_ineligible_for_final_evaluation():
    _, questions, qrels = materialize(*annotation_fixture())
    assert len(questions) == 1 and len(qrels) == 2
    assert all(q["annotation_provenance"]["human_reviewers"] == 0 for q in qrels)
    assert not any(q["annotation_provenance"]["eligible_for_final_evaluation"] for q in qrels)
    assert not any("chunk_id" in json.dumps(q) for q in qrels)


def test_placeholders_cannot_be_used_as_answer_evidence():
    docs, curation, seeds = annotation_fixture()
    for doc in docs:
        version = doc["version_id"]
        new = document(version=int(version), text="[MATH] " + doc["text"])
        doc.update(new)
        curation["documents"][0]["canonical_sha256"][version] = new["text_sha256"]
        seeds["questions"][0]["evidence_by_version"][version].update(
            start=0, end=6, span_text_sha256=digest("[MATH]"), canonical_sha256=new["text_sha256"]
        )
    with pytest.raises(ValueError, match="placeholders"):
        materialize(docs, curation, seeds)


def test_source_probes_cannot_prove_document_completeness():
    doc = document()
    pages = ["arXiv:fixturev1\n" + doc["text"], "Unobserved prose beyond the introduction. " * 1000]
    result = check_source(doc, pages, "fixturev1")
    assert result["matched_probes"] == result["probe_count"] > 0
    assert result["version_marker_found"]
    assert result["volume_warning_below_025"]
    assert result["human_review"] == "pending"


def test_source_normalization_and_formula_fragments():
    assert normalized_words("decarboni-\nsation ﬁeld") == ["decarbonisation", "field"]
    assert not probes(document(text="x y r x y r x y r x y r x y r"))
