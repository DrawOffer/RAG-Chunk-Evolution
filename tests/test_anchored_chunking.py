import random
from types import SimpleNamespace

import pytest
from anchored_chunking import (
    anchor_value,
    anchored_spans,
    chunk_anchored,
    is_anchor,
    normalise,
    recursive_units,
    settings_for_target,
)
from chunking_pilot import chunk_text, compare_payloads, recursive_spans, validate_chunks
from length_calibration import settings_for, split_text


class CharacterMeter:
    def encode(self, text, special=False):
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])

    def count(self, text, special=False):
        return len(text) + (2 if special and text else 0)


METER = CharacterMeter()


def paragraphs(seed, count, words=(3, 12)):
    rng = random.Random(seed)
    return [" ".join(f"w{rng.randrange(1000)}" for _ in range(rng.randrange(*words))) for _ in range(count)]


def test_units_match_recursive_and_no_anchor_reduces_to_greedy_packing():
    text = "\n\n".join(paragraphs(3, 40))
    units = recursive_units(text, METER, 120)
    assert units[0][0] == 0 and units[-1][1] == len(text)
    assert all(a < b for a, b in units) and all(units[i][1] == units[i + 1][0] for i in range(len(units) - 1))
    # mask_bits 60 leaves no anchors within the test text: packing is then exactly recursive's greedy packing.
    assert anchored_spans(text, METER, {"max_tokens": 120, "min_tokens": 30, "mask_bits": 60}) == recursive_spans(text, METER, 120)


def test_chunks_are_lossless_bounded_and_validated():
    text = "\n\n".join(paragraphs(5, 60))
    settings = {"max_tokens": 150, "min_tokens": 40, "mask_bits": 2}
    chunks = chunk_anchored(text, METER, settings)
    validate_chunks(text, chunks, METER, 150)
    assert "".join(c["payload"] for c in chunks) == text
    assert max(c["content_tokens"] for c in chunks) <= 150
    assert chunks == chunk_anchored(text, METER, settings)
    # a chunk shorter than min_tokens can only be a forced close: the next unit did not fit
    units = recursive_units(text, METER, 150)
    for previous, following in zip(chunks, chunks[1:]):
        if previous["content_tokens"] < 40:
            next_unit = next(b - a for a, b in units if a == following["source_spans"][0][0])
            assert previous["content_tokens"] + next_unit > 150


def test_anchor_decision_ignores_surrounding_whitespace_and_empty_units():
    assert normalise("  a  b\n\n") == "a b"
    assert anchor_value("a b") == anchor_value("\ta   b \n")
    assert anchor_value("  \n\n") is None and not is_anchor("\n\n", 0)
    assert is_anchor("anything", 0)


def test_insertion_changes_fewer_chunks_than_greedy_packing_over_positions():
    paras = paragraphs(1, 150)
    old = "\n\n".join(paras)
    settings = {"max_tokens": 400, "min_tokens": 100, "mask_bits": 4}
    anchored, recursive = [], []
    for position in range(10, 140, 5):
        new = "\n\n".join(paras[:position] + [f"inserted text {position}"] + paras[position:])
        a = compare_payloads(chunk_anchored(old, METER, settings), chunk_anchored(new, METER, settings))
        r = compare_payloads(chunk_text(old, METER, "recursive", 400), chunk_text(new, METER, "recursive", 400))
        anchored.append(1 - a["saved_input_fraction"])
        recursive.append(1 - r["saved_input_fraction"])
    assert sum(anchored) / len(anchored) < 0.6 * sum(recursive) / len(recursive)
    assert max(anchored) < max(recursive)


def test_settings_validation_and_dispatch():
    for bad in ({"max_tokens": 10}, {"max_tokens": 10, "min_tokens": 20, "mask_bits": 1},
                {"max_tokens": 10, "min_tokens": 5, "mask_bits": -1}, {"max_tokens": 10.0, "min_tokens": 5, "mask_bits": 1}):
        with pytest.raises(ValueError):
            chunk_anchored("abc", METER, bad)
    assert settings_for_target(400, 3) == {"max_tokens": 400, "min_tokens": 100, "mask_bits": 3}
    assert settings_for("anchored", 400, mask_bits=3) == settings_for_target(400, 3)
    with pytest.raises(ValueError):
        settings_for("anchored", 400)
    assert settings_for("fixed", 304) == {"target": 304, "overlap": 0}
    text = "one two.\n\nthree four."
    assert split_text(text, METER, "anchored", settings_for_target(8, 0)) == chunk_anchored(text, METER, settings_for_target(8, 0))
