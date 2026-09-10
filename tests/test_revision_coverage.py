from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from chunking_pilot import TokenMeter, compare_payloads
from dataset_pilot import digest, read_json, write_json
from revision_coverage import controlled_cases, display_groups, edit_profile, verify_run
from revision_coverage_sources import select_candidates
from steadlith_adapter import chunk_projected, project_spans


def base():
    return {"id": "source", "document_id": "zhwiki-1", "language": "zh", "title": "测试",
            "topic": "测试", "topic_group": "test", "old_text": "甲乙丙丁戊己庚辛壬癸" * 100,
            "source_urls": ["https://zh.wikipedia.org/w/index.php?oldid=1"]}


def test_coverage_matrix_has_separate_noop_and_one_document():
    plan = read_json(Path("configs/revision_coverage_001.json"))["controlled"]
    cases = list(controlled_cases(base(), plan))
    assert len(cases) == len({c["id"] for c in cases}) == 65
    assert Counter(c["cohort"] for c in cases) == {"controlled": 64, "no_op": 1}
    assert {c["document_id"] for c in cases} == {"zhwiki-1"}
    matrix = [c for c in cases if "requested_fraction" in c]
    assert len({(c["operation"], c["position"], c["requested_fraction"]) for c in matrix}) == 60
    assert next(c for c in cases if c["cohort"] == "no_op")["new_text"] == base()["old_text"]


def test_controlled_exact_operation_lengths_and_move_preservation():
    plan = read_json(Path("configs/revision_coverage_001.json"))["controlled"]
    for case in controlled_cases(base(), plan):
        old, new, operation = case["old_text"], case["new_text"], case["operation"]
        if operation in {"move", "replace", "full_replace"}:
            assert len(new) == len(old)
        if operation == "move":
            assert Counter(old) == Counter(new)
        if operation in {"insert", "duplicate"}:
            assert len(new) == len(old) + case["edited_block_characters"]
        if operation == "delete":
            assert len(new) == len(old) - case["edited_block_characters"]
        if operation == "empty_new":
            assert new == ""


def test_known_edit_highlights_reconstruct_every_controlled_version():
    plan = read_json(Path("configs/revision_coverage_001.json"))["controlled"]
    source = {**base(), "old_text": "\n\n".join(f"第{i}段：内容不同 word{i}." for i in range(50))}
    for case in controlled_cases(source, plan):
        old, new, cursor, parts = case["old_text"], case["new_text"], 0, []
        for group in display_groups(case):
            for change in group["changes"]:
                a, b = change["old_start"], change["old_end"]
                c, d = change["new_start"], change["new_end"]
                assert cursor <= a <= b <= len(old) and 0 <= c <= d <= len(new)
                parts.extend([old[cursor:a], new[c:d]])
                cursor = b
        parts.append(old[cursor:])
        assert "".join(parts) == new, case["id"]


def test_display_proxy_is_symmetric_and_whitespace_is_not_content_edit():
    p = edit_profile("甲乙丙丁", "甲乙XY丙丁")
    assert p["atom_edit_fraction"] == pytest.approx(1/9)
    assert p["display_type"] == "insert" and p["size_band"] == "medium"
    assert edit_profile("甲乙XY丙丁", "甲乙丙丁")["atom_edit_fraction"] == p["atom_edit_fraction"]
    assert edit_profile("one\n\ntwo", "one two")["atom_edit_fraction"] == 0
    assert edit_profile("", "")["atom_edit_fraction"] is None
    assert edit_profile("甲乙", "丙丁")["size_band"] == "extreme"


def test_selection_is_adjacent_language_stratified_and_deterministic():
    plan = {"discovery_byte_bands": [[.05,.2]],
            "natural_candidates_per_language_per_proxy_band": 1}
    samples = []
    for lang in ("zh", "en"):
        sample = {"wiki": f"{lang}wiki", "language": lang, "page_id": 1, "title": "test",
                  "topic": "test", "topic_group": "same-topic"}
        history = {"query": {"pages": [{"pageid": 1, "revisions": [
            {"revid": 1, "parentid": 0, "size": 100},
            {"revid": 2, "parentid": 1, "size": 125},
            {"revid": 3, "parentid": 999, "size": 150},
        ]}]}}
        samples.append((sample, history))
    selected, pool = select_candidates(samples, plan)
    assert len(selected) == len(pool) == 2
    assert {c["language"] for c in selected} == {"en", "zh"}
    assert all(c["old_revision"] == 1 and c["new_revision"] == 2 for c in selected)
    assert select_candidates(samples, plan)[0] == selected


def test_source_projection_covers_unicode_and_gap_whitespace_without_new_cut():
    text = "  中文\n\nnext  "
    native = [SimpleNamespace(start_offset=2, end_offset=4),
              SimpleNamespace(start_offset=6, end_offset=10)]
    spans = project_spans(text, native)
    assert spans == [(0, 6), (6, 12)]
    assert "".join(text[a:b] for a, b in spans) == text
    assert project_spans(" \n", []) == [(0, 2)]
    assert project_spans("", []) == []


@pytest.mark.parametrize("native", [[], [SimpleNamespace(start_offset=1, end_offset=3)],
                                       [SimpleNamespace(start_offset=0, end_offset=2)]])
def test_projection_rejects_missing_nonwhitespace(native):
    with pytest.raises(ValueError):
        project_spans("ABCD", native)


def test_run_verification_rejects_changed_sources(tmp_path):
    write_json(tmp_path / "cases.json", [])
    write_json(tmp_path / "manifest.json", {"status": "success", "output_sha256": {
        "cases.json": digest((tmp_path / "cases.json").read_bytes())}})
    verify_run(tmp_path)
    write_json(tmp_path / "cases.json", ["changed"])
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_run(tmp_path)


def test_pinned_upstream_unicode_coverage_noop_and_explicit_oversize():
    from tokenizers import Tokenizer

    if not Path("data/raw/steadlith_runtime_001/_legacy_wire.py").exists() or not Path(
        ".cache/tokenizers/bge-m3.json"
    ).exists():
        pytest.skip("Pinned local source/tokenizer needed for CDC integration check")
    meter = TokenMeter(Tokenizer.from_file(".cache/tokenizers/bge-m3.json"))
    cfg = read_json(Path("configs/revision_coverage_001.json"))["methods"]["steadlith_projected"]
    text = "中文测试。\n\nNext paragraph.  "
    chunks = chunk_projected(text, meter, cfg)
    assert "".join(c["payload"] for c in chunks) == text
    assert compare_payloads(chunks, chunk_projected(text, meter, cfg))["miss_input_tokens_estimated"] == 0
    assert chunk_projected("", meter, cfg) == []
    with pytest.raises(ValueError):
        chunk_projected("中文" * 1000, meter, cfg)
