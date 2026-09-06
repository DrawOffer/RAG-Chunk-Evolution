import pytest

from chunkevo.dataset import load_release, parse_sentence_id, reconstruct, transition


def test_sentence_id_uses_right_split():
    assert parse_sentence_id("hep-th-0308084-2-11-3") == ("hep-th-0308084", 2, 11, 3)


def test_reconstruction_numeric_order_coordinates_and_line_endings():
    record = {
        "1": {
            "hep-th-0308084-1-10-0": "C\r\nD",
            "hep-th-0308084-1-2-1": "B",
            "hep-th-0308084-1-2-0": "A",
        }
    }
    result = reconstruct("hep-th-0308084", 1, record)
    assert result.text == "A B\n\nC\nD"
    assert [result.text[u.span.start : u.span.end] for u in result.sentences] == ["A", "B", "C\nD"]
    assert len(result.metadata["generated_separator_spans"]) == 2


def test_missing_and_duplicate_coordinates_fail(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"a": 1, "a": 2}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        load_release(path)
    with pytest.raises(ValueError, match="duplicated coordinate"):
        reconstruct("x", 1, {"1": {"x-1-0-0": "a", "x-1-00-0": "b"}})


def test_transition_rejects_orphan_hint_and_version_gap():
    data = {
        "x": {"1": {"x-1-0-0": "a"}, "2": {"x-2-0-0": "b"}, "alignment": [["x-1-9-0", "x-2-0-0"]]}
    }
    with pytest.raises(ValueError, match="endpoint"):
        transition(data, "x", 1, 2)
    with pytest.raises(ValueError, match="consecutive"):
        transition(data, "x", 1, 3)
