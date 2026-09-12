import pytest
from arxivedits_cost_check import (
    EXPERIMENT_ID,
    eligible_cases,
    reconstruct,
    render,
    run_chunkers,
    sample_cases,
    summarise,
    version_pairs,
)


def test_reconstruct_orders_sentences_and_blocks_on_headings():
    text = reconstruct({"2": "Second sentence.", "1": "# Title", "3": "# Sec", "4": "Body one.", "5": "Body two."})
    assert text == "# Title\n\nSecond sentence.\n\n# Sec\n\nBody one. Body two."


def test_version_pairs_take_first_consecutive_pair_only():
    docs = {"b": {"1": {}, "3": {}, "4": {}, "license": {}}, "a": {"1": {}, "2": {}, "3": {}}, "c": {"1": {}}}
    assert version_pairs(docs) == [("a", "1", "2"), ("b", "3", "4")]


def fake_docs():
    body = {str(i): f"Sentence number {i} of the paper body." for i in range(1, 300)}
    edited = dict(body, **{"150": "Sentence number 150 was rewritten here."})
    return {"p1": {"1": body, "2": edited, "license": {"1": "cc"}},
            "p2": {"1": body, "2": dict(body)},
            "p3": {"1": {"1": "Too short."}, "2": {"1": "Too short still."}}}


def word_count(text):
    return len(text.split())


def test_eligibility_filters_length_and_unchanged_pairs_and_sampling_is_seeded():
    cases, rejected = eligible_cases(fake_docs(), word_count, min_tokens=100, max_tokens=5000)
    assert [c["document_id"] for c in cases] == ["p1"]
    assert {r["document_id"]: r["reason"] for r in rejected} == {"p2": "no_visible_edit", "p3": "length"}
    assert 0 < cases[0]["atom_edit_fraction"] < 0.05 and cases[0]["size_band"] == "small"
    many = [dict(cases[0], document_id=f"d{i}") for i in range(10)]
    assert sample_cases(many, 4, 1) == sample_cases(many, 4, 1) and len(sample_cases(many, 4, 1)) == 4


def toy_splitter(text, method):
    words = text.split()
    size = {"fixed": 7, "recursive": 11, "steadlith_projected": 9}[method]
    if method == "steadlith_projected" and "FAIL" in text:
        raise ValueError("unit too long")
    return [{"payload": " ".join(words[i:i + size])} for i in range(0, len(words), size)]


def toy_compare(old, new):
    cache = {c["payload"] for c in old}
    miss = sum(len(c["payload"].split()) for c in new if c["payload"] not in cache)
    full = sum(len(c["payload"].split()) for c in new)
    return {"miss_input_tokens_estimated": miss, "saved_input_fraction": (full - miss) / full,
            "new_chunk_tokens": {"p50": 7}, "new_chunks": len(new)}


def test_run_and_summary_keep_failures_and_bootstrap_paired_differences():
    body = " ".join(f"w{i}" for i in range(200))
    cases = [{"document_id": f"d{i}", "old_text": body, "new_text": body.replace(f"w{10 * i + 5}", "EDIT"),
              "size_band": "small", "atom_edit_fraction": 0.005} for i in range(4)]
    cases.append({"document_id": "bad", "old_text": body, "new_text": body + " FAIL", "size_band": "small", "atom_edit_fraction": 0.005})
    rows = run_chunkers(cases, toy_splitter, toy_compare)
    assert sum(r["status"] == "failed" for r in rows) == 1
    s = summarise(rows, 7)
    assert s["documents"] == 5 and s["common_success_documents"] == 4
    fixed = next(t for t in s["table"] if t["method"] == "fixed")
    assert fixed["documents"] == 4 and 0 < fixed["mean_recompute_fraction"] < 1
    cdc = next(t for t in s["table"] if t["method"] == "steadlith_projected")
    assert cdc["chunk_failures"] == 1
    p = s["paired"][0]
    assert p["documents"] == 4 and p["ci95"] is not None and p["contrast"] == "recursive minus fixed"
    assert summarise(rows, 7) == s


def test_reconstruct_skips_blank_sentences():
    assert reconstruct({"1": "  ", "2": "Only."}) == "Only."
    with pytest.raises(TypeError):
        reconstruct(None)


def test_experiment_identity_does_not_depend_on_output_directory():
    assert EXPERIMENT_ID == "arxivedits_cost_check_001"


def test_report_keeps_rejection_reason_counts():
    summary = {"documents": 0, "common_success_documents": 0, "table": [
        {"method": m, "documents": 0, "chunk_failures": 0, "mean_recompute_fraction": None,
         "median_chunk_p50": None} for m in ("fixed", "recursive", "steadlith_projected")
    ], "paired": [], "by_size_band": []}
    meta = {"experiment_id": EXPERIMENT_ID, "input_sha256": "a" * 64, "papers_in_file": 2,
            "eligible": 0, "seed": 1, "rejected": 2,
            "rejection_reasons": {"length": 1, "no_visible_edit": 1}}
    report = render(summary, meta)
    assert "拒绝 2 篇（length=1、no_visible_edit=1）" in report
