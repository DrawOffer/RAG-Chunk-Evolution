import pytest
from conftest import document

from chunkevo.alignment import align
from chunkevo.chunking import chunk_document
from chunkevo.metrics import evaluate, identity, propagation
from chunkevo.model import Chunk, Span
from chunkevo.tokenization import SourceMass


def measure(before, after, tokenizer, policy, target=4, overlap=0, **kwargs):
    old, new = document(before), document(after, "2")
    return evaluate(
        old,
        new,
        chunk_document(old, tokenizer, "fixed", target, overlap),
        chunk_document(new, tokenizer, "fixed", target, overlap),
        align(old, new),
        tokenizer,
        policy,
        target=target,
        **kwargs,
    )


def value(result, metric):
    return result["metrics"][metric]["value"]


def test_prefix_insertion_hand_calculation(tokenizer, policy):
    result = measure("ABCDEFGHIJKL", "XABCDEFGHIJKL", tokenizer, policy)
    assert value(result, "ER") == pytest.approx(1 / 25)
    assert value(result, "RER_compute") == 1
    assert value(result, "RER_coverage") == 1
    assert value(result, "UAF") == 12
    assert value(result, "URBC_char") == pytest.approx(5 / 11)
    assert value(result, "BCR") == 1
    assert result["counts"]["planned_embedding_tokens"] == 13
    assert result["propagation"]["recompute_new"]["codepoints"]["value"] == 12
    assert result["propagation"]["boundary_new"]["codepoints"]["value"] == 11


def test_stable_layout_reference_hand_calculation(tokenizer, policy):
    old, new = document("ABCDEFGHIJKL"), document("XABCDEFGHIJKL", "2")
    stable = [
        Chunk(Span(a, b), Span(a, b), new.text[a:b]) for a, b in [(0, 1), (1, 5), (5, 9), (9, 13)]
    ]
    result = evaluate(
        old,
        new,
        chunk_document(old, tokenizer, "fixed", 4),
        stable,
        align(old, new),
        tokenizer,
        policy,
    )
    assert value(result, "RER_compute") == pytest.approx(1 / 13)
    assert value(result, "UAF") == value(result, "URBC_char") == 0


def test_replacement_counts_both_sides(tokenizer, policy):
    result = measure("ABCDEFGHIJKL", "ABCZEFGHIJKL", tokenizer, policy)
    assert result["counts"]["changed_tokens"] == 2
    assert value(result, "ER") == pytest.approx(2 / 24)
    assert value(result, "RER_compute") == pytest.approx(4 / 12)
    assert value(result, "UAF") == 1.5
    assert value(result, "URBC_char") == 0


def test_noop_and_version_metadata_are_separate(tokenizer, policy):
    result = measure("ABCDEFGH", "ABCDEFGH", tokenizer, policy)
    assert value(result, "RER_compute") == 0
    assert result["metrics"]["UAF"]["na_reason"] == "noop"
    assert result["index"]["metadata_updates"] == 2
    assert result["index"]["write_ratio"]["value"] == 0.5
    assert result["counts"]["actual_embedding_requests"] == 0


def test_same_version_noop_has_no_index_work(tokenizer, policy):
    doc = document("ABCDEFGH")
    chunks = chunk_document(doc, tokenizer, "fixed", 4)
    result = evaluate(doc, doc, chunks, chunks, align(doc, doc), tokenizer, policy)
    assert result["index"]["write_ratio"]["value"] == 0


def test_complete_tail_chunk_deletion(tokenizer, policy):
    result = measure("ABCDEFGHIJKL", "ABCDEFGH", tokenizer, policy)
    assert value(result, "RER_compute") == value(result, "UAF") == 0
    assert result["counts"]["changed_tokens"] == 4
    assert result["index"]["deletes"] == 1


def test_internal_deletion_excludes_created_join(tokenizer, policy):
    result = measure("ABCDEFGHIJKL", "ABCEFGHIJKL", tokenizer, policy)
    assert result["metrics"]["URBC_char"]["denominator"] == 9
    assert {"start": 3, "end": 3} in result["trace"]["edit_regions_new"]
    assert result["propagation"]["recompute_new"]["codepoints"]["value"] == 8


def test_repeated_vector_occurrences_still_need_index_insert(tokenizer, policy):
    result = measure("AAAA", "AAAAAA", tokenizer, policy, target=2)
    assert result["counts"]["unique_vector_misses"] == 0
    assert result["counts"]["new_occurrences"] == 3
    assert result["index"]["inserts"] == 1


def test_misses_deduplicate_within_new_version(tokenizer, policy):
    result = measure("ZZ", "AAAAAA", tokenizer, policy, target=2)
    assert result["counts"]["unique_vector_misses"] == 1
    assert result["counts"]["miss_occurrences"] == 3
    assert result["counts"]["planned_embedding_tokens"] == 2
    assert value(result, "RER_coverage") == 1


def test_overlap_compute_is_not_coverage(tokenizer, policy):
    result = measure("ABCDEFGH", "XABCDEFGH", tokenizer, policy, overlap=2)
    assert value(result, "RER_compute") > 1
    assert value(result, "RER_coverage") == 1
    assert value(result, "UAF") == 8


def test_config_change_invalidates_vectors_without_text_edit(tokenizer, policy):
    result = measure(
        "ABCDEFGH",
        "ABCDEFGH",
        tokenizer,
        policy,
        new_config={**policy, "model_revision": "fixture-model-v2"},
    )
    assert value(result, "RER_compute") == 1
    assert result["metrics"]["UAF"]["na_reason"] == "config-only"
    assert result["propagation"]["recompute_new"]["codepoints"]["na_reason"] == (
        "change_without_edit_region"
    )


def test_title_payload_invalidates_cache_without_forging_source(tokenizer, policy):
    old, new = document("ABCDEFGH"), document("ABCDEFGH", "2")
    left = chunk_document(old, tokenizer, "fixed", 4, prefix="Title A: ")
    right = chunk_document(new, tokenizer, "fixed", 4, prefix="Title B: ")
    result = evaluate(old, new, left, right, align(old, new), tokenizer, policy)
    assert value(result, "RER_compute") == 26 / 8
    assert value(result, "RER_coverage") == 1
    assert result["metrics"]["UAF"]["na_reason"] == "payload-only"


@pytest.mark.parametrize("old,new", [("", ""), ("ABC", ""), ("", "ABC")])
def test_empty_documents_preserve_na_and_absolute_work(old, new, tokenizer, policy):
    result = measure(old, new, tokenizer, policy)
    assert value(result, "URBC_char") is None
    assert result["propagation"]["boundary_new"]["codepoints"]["value"] is None
    if not new:
        assert value(result, "RER_compute") is None
        assert result["counts"]["planned_embedding_tokens"] == 0
    if not old and not new:
        assert value(result, "ER") is None


def test_multiple_edits_use_nearest_region_not_hull(tokenizer):
    doc = document("0123456789ABCDEFGHIJ")
    result = propagation(
        [10], [Span(0, 1), Span(19, 20)], doc, SourceMass.build(doc.text, tokenizer)
    )
    assert result["codepoints"]["value"] == 9
    assert result["tokens"]["value"] == 9


def test_context_overflow_explicitly_fails(tokenizer, policy):
    with pytest.raises(ValueError, match="context"):
        measure("ABCDEFGH", "ABCDEFGHI", tokenizer, {**policy, "max_input_tokens": 3})


def test_cache_serialization_is_unambiguous_and_config_order_independent(policy):
    assert identity("ab", policy) == identity("ab", dict(reversed(list(policy.items()))))
    assert identity("ab", policy) != identity("a b", policy)
    assert identity("ab", policy) != identity("ab", {**policy, "pooling": "changed"})


def test_offset_failure_keeps_character_metrics_and_absolute_payload_count(policy):
    class IncompleteTokenizer:
        def offsets(self, text):
            return [(0, 3)]

        def count(self, text, *, special=False):
            return len(text)

    result = measure("abcd", "abce", IncompleteTokenizer(), policy)
    assert value(result, "ER") is None
    assert value(result, "ER_char") == 0.25
    assert value(result, "RER_compute") is None
    assert value(result, "UAF") is None
    assert result["counts"]["planned_embedding_tokens"] == 4


def test_whitespace_without_token_mass_is_format_only(policy):
    class NonWhitespaceTokenizer:
        def offsets(self, text):
            return [(i, i + 1) for i, c in enumerate(text) if not c.isspace()]

        def count(self, text, *, special=False):
            return len(self.offsets(text))

    result = measure("ab", "a b", NonWhitespaceTokenizer(), policy)
    assert value(result, "ER") == 0
    assert value(result, "ER_char") == 0.2
    assert result["metrics"]["UAF"]["na_reason"] == "format-only"
    assert result["counts"]["planned_embedding_tokens"] == 2
