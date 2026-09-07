from update_amplification_pilot import diagnose, equal_intervals


def chunk(start, end, payload):
    return {
        "index": 0,
        "source_spans": [[start, end]],
        "core_spans": [[start, end]],
        "payload": payload,
        "payload_sha256": "unused",
        "content_tokens": len(payload),
        "input_tokens_with_special": len(payload),
    }


def test_equal_intervals_no_change():
    spans, equal = equal_intervals("abcdef", "abcdef")
    assert spans == [(0, 6)]
    assert equal == 6


def test_no_change_has_no_amplification():
    old = [chunk(0, 6, "abcdef")]
    new = [chunk(0, 6, "abcdef")]
    metrics = diagnose("abcdef", "abcdef", old, new)
    assert metrics["diagnostic_edit_fraction"] == 0
    assert metrics["recompute_char_fraction"] == 0
    assert metrics["unchanged_in_miss_fraction"] == 0
    assert metrics["unchanged_amplification_vs_changed_new"] is None


def test_prefix_insertion_can_trap_unchanged_text_in_miss_chunk():
    old = [chunk(0, 3, "abc"), chunk(3, 6, "def")]
    new = [chunk(0, 3, "xab"), chunk(3, 7, "cdef")]
    metrics = diagnose("abcdef", "xabcdef", old, new)
    assert metrics["changed_new_chars"] == 1
    assert metrics["unchanged_new_chars_in_cache_miss_chunks"] == 6
    assert metrics["recompute_char_fraction"] == 1
    assert metrics["unchanged_in_miss_fraction"] == 1
    assert metrics["unchanged_amplification_vs_changed_new"] == 6
