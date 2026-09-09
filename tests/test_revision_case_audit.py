import pytest
from revision_case_audit import (
    alignment_inventory,
    build,
    marked_group,
    probe,
    replace_span,
    unchanged_miss_witnesses,
)


def chunks(text, spans, miss=True):
    return [
        {
            "index": i,
            "source_spans": [[a, b]],
            "payload": text[a:b],
            "reuse_status": "cache_miss" if miss else "reusable",
        }
        for i, (a, b) in enumerate(spans)
    ]


def test_inventory_preserves_deletions_and_insertions_with_both_coordinates():
    old, new = "same\nabc\ntail\n", "same\naXc\ntail\nextra\n"
    groups, pairs = alignment_inventory(old, new)
    assert sum(b - a for a, b, c, d in pairs) == len(old) - 1
    assert [e for g in groups for e in g["edits"]] == [
        {"tag": "replace", "old_span": [6, 7], "new_span": [6, 7]},
        {"tag": "insert", "old_span": [14, 14], "new_span": [14, 20]},
    ]
    deleted, _ = alignment_inventory(new, old)
    assert deleted[-1]["edits"][-1] == {"tag": "delete", "old_span": [14, 20], "new_span": [14, 14]}


def test_exact_witness_proves_split_across_old_chunks_without_alignment():
    old, new = "ABCDEFGHIJKL", "XABCDEFGHIJKL"
    oc = chunks(old, [(0, 4), (4, 8), (8, 12)])
    nc = chunks(new, [(0, 4), (4, 8), (8, 12), (12, 13)])
    witnesses = unchanged_miss_witnesses(old, oc, nc)
    assert [w["new_chunk_number"] for w in witnesses] == [2, 3, 4]
    assert witnesses[0]["old_occurrences"] == [[3, 7]]
    assert witnesses[0]["old_chunk_intersections"] == [
        [
            {"old_chunk_number": 1, "old_span": [3, 4], "chars": 1},
            {"old_chunk_number": 2, "old_span": [4, 7], "chars": 3},
        ]
    ]


def test_repeated_text_keeps_all_candidate_occurrences():
    old, new = "ABCABC", "BC"
    witnesses = unchanged_miss_witnesses(old, chunks(old, [(0, 3), (3, 6)]), chunks(new, [(0, 2)]))
    assert witnesses[0]["old_occurrences"] == [[1, 3], [4, 6]]
    assert witnesses[0]["occurrence_count"] == 2
    assert unchanged_miss_witnesses(old, chunks(old, [(0, 6)]), chunks(new, [(0, 2)], False)) == []


def test_control_changes_only_declared_old_span():
    spec = {"old_span": [2, 4], "new_span": [1, 4]}
    assert replace_span("abcdef", "X123Y", spec) == "ab123ef"
    with pytest.raises(ValueError):
        replace_span("abc", "x", {"old_span": [0, 4], "new_span": [0, 1]})


def test_source_probe_preserves_missing_evidence_and_word_boundaries():
    assert probe("alpha beta", ["alpha  beta", "alphabet beta"])["matched_pages"] == [1]
    assert probe("absent", ["alpha beta"])["matched"] is False
    assert probe("", ["alpha beta"])["matched"] is False


def test_source_text_cannot_inject_review_html():
    text = "<script>alert(1)</script>"
    rendered = marked_group(text, 0, len(text), [], "old")
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_existing_run_and_nonignored_output_are_refused(tmp_path):
    run = tmp_path / "runs" / "existing"
    run.mkdir(parents=True)
    sentinel = run / "summary.json"
    sentinel.write_text("keep")
    with pytest.raises(FileExistsError):
        build(tmp_path, tmp_path, tmp_path / "unused.json", run)
    assert sentinel.read_text() == "keep"
    with pytest.raises(ValueError, match="must stay under runs"):
        build(tmp_path, tmp_path, tmp_path / "unused.json", tmp_path / "outside")
