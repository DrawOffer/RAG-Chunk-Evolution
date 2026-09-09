import pytest
from dataset_pilot import read_json, reconstruct
from revision_case_audit import alignment_inventory, unchanged_miss_witnesses
from revision_followup_audit import (
    build,
    checked_reconstruction,
    chunk_change_inventory,
    source_sentence_from_bytes,
)


def test_deleted_middle_changes_payload_even_when_every_new_character_matches():
    old, new = "abcDELETEdef", "abcdef"
    groups, pairs = alignment_inventory(old, new)
    chunk = {
        "index": 0,
        "source_spans": [[0, len(new)]],
        "payload": new,
        "reuse_status": "cache_miss",
    }
    rows = chunk_change_inventory([chunk], groups, pairs)
    assert rows[0]["unmatched_new_chars"] == 0
    assert rows[0]["deleted_old_chars_inside"] == 6
    assert unchanged_miss_witnesses(old, [], [chunk]) == []


def test_deletion_on_boundary_does_not_change_either_adjacent_payload():
    groups, pairs = alignment_inventory("abcDELETEdef", "abcdef")
    chunks = [
        {"index": i, "source_spans": [s], "reuse_status": "reusable"}
        for i, s in enumerate([[0, 3], [3, 6]])
    ]
    rows = chunk_change_inventory(chunks, groups, pairs)
    assert [r["deleted_old_chars_inside"] for r in rows] == [0, 0]
    assert [r["unmatched_new_chars"] for r in rows] == [0, 0]


def test_replacement_counts_only_new_characters_within_the_chunk():
    groups, pairs = alignment_inventory("abcOLDdef", "abcNEWERdef")
    rows = chunk_change_inventory(
        [
            {"index": 0, "source_spans": [[0, 5]], "reuse_status": "cache_miss"},
            {"index": 1, "source_spans": [[5, 11]], "reuse_status": "cache_miss"},
        ],
        groups,
        pairs,
    )
    assert [r["unmatched_new_chars"] for r in rows] == [2, 3]
    assert sum(r["deleted_old_chars_inside"] for r in rows) == 0


def test_released_text_must_equal_frozen_input_before_attributing_source_loss():
    record = {"1": {"sample-1-0-0": "source text"}, "arxiv_link": "https://arxiv.org/abs/sample"}
    expected = reconstruct("sample", 1, record)
    assert checked_reconstruction(record, "sample", 1, expected)["text"] == "source text"
    record["1"]["sample-1-0-0"] = "changed source text"
    with pytest.raises(ValueError, match="differs from frozen"):
        checked_reconstruction(record, "sample", 1, expected)


def test_followup_run_cannot_overwrite_history_or_publish_source(tmp_path):
    run = tmp_path / "runs" / "existing"
    run.mkdir(parents=True)
    sentinel = run / "summary.json"
    sentinel.write_text("keep")
    with pytest.raises(FileExistsError):
        build(tmp_path, tmp_path, tmp_path / "unused", run)
    assert sentinel.read_text() == "keep"
    with pytest.raises(ValueError, match="must stay under runs"):
        build(tmp_path, tmp_path, tmp_path / "unused", tmp_path / "reports")


def test_failed_run_keeps_failure_manifest(tmp_path):
    run = tmp_path / "runs" / "failed"
    with pytest.raises(FileNotFoundError):
        build(tmp_path, tmp_path, tmp_path / "missing.json", run)
    manifest = read_json(run / "manifest.json")
    assert manifest["status"] == "failed"
    assert manifest["error_type"] == "FileNotFoundError"


def test_source_probe_does_not_require_utf8_elsewhere_or_silently_replace_bytes():
    raw = b"\xa1\xff The electricity sector emits text. Investment planning follows.\xa1"
    assert source_sentence_from_bytes(raw) == "The electricity sector emits text."
    with pytest.raises(UnicodeDecodeError):
        source_sentence_from_bytes(raw.replace(b"text", b"\xff"))
