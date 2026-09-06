import pytest
from conftest import document

from chunkevo.alignment import align
from chunkevo.chunking import chunk_document
from chunkevo.metrics import evaluate
from chunkevo.model import Document, Span, Unit


def test_exact_paragraph_move_and_seams(tokenizer, policy):
    old = document("AAAAA\n\nBBBBB\n\nCCCCC", structured=True)
    new = document("CCCCC\n\nAAAAA\n\nBBBBB", "2", structured=True)
    alignment = align(old, new)
    assert all(v is not None for v in alignment.old_to_new)
    assert alignment.moves
    assert len(alignment.comparable_gaps()) >= 12
    result = evaluate(
        old,
        new,
        chunk_document(old, tokenizer, "fixed", 7),
        chunk_document(new, tokenizer, "fixed", 7),
        alignment,
        tokenizer,
        policy,
    )
    assert result["counts"]["changed_tokens"] == 0
    assert result["metrics"]["UAF"]["na_reason"] == "pure-move"


def test_unresolved_duplicate_paragraphs_are_excluded():
    old = document("ABC\n\nABC", structured=True)
    new = document("ABC\n\nABC\n\nX", "2", structured=True)
    result = align(old, new)
    assert sum(len(s) for s in result.ambiguous_old) == 6
    assert sum(len(s) for s in result.ambiguous_new) == 6
    assert all(result.old_to_new[i] is None for i in [0, 1, 2, 5, 6, 7])


def test_unique_hint_resolves_duplicate_candidate_but_is_not_gold():
    old = document("ABC\n\nABC", structured=True)
    new = document("ABC\n\nABC\n\nX", "2", structured=True)
    hints = [(old.sentences[0].id, new.sentences[0].id), (old.sentences[1].id, new.sentences[1].id)]
    result = align(old, new, hints)
    assert not result.ambiguous_old
    assert result.diagnostics["auto_ground_truth"] is False


def test_many_to_many_is_group_candidate_not_character_mapping():
    old = Document("x", "1", "abc def", [Unit("a", Span(0, 7), 0)])
    new = Document("x", "2", "abc def!", [Unit("b", Span(0, 3), 0), Unit("c", Span(4, 8), 0)])
    result = align(old, new, [("a", "b"), ("a", "c")])
    assert result.old_to_new == list(range(7))
    assert result.new_to_old[-1] is None
    assert result.diagnostics["hint_groups"][0]["exact_text"] is False


def test_identical_text_sentence_split_does_not_create_edit():
    old = Document("x", "1", "abc def", [Unit("a", Span(0, 7), 0)])
    new = Document("x", "2", "abc def", [Unit("b", Span(0, 3), 0), Unit("c", Span(4, 7), 0)])
    assert align(old, new, [("a", "b"), ("a", "c")]).old_to_new == list(range(7))


def test_bad_hint_endpoint_rejected():
    with pytest.raises(ValueError, match="missing unit"):
        align(document("abc"), document("abcd", "2"), [("absent", "missing")])


def test_bounded_diff_retains_uncertainty(monkeypatch):
    monkeypatch.setattr("chunkevo.alignment.MAX_DIFF_PRODUCT", 4)
    result = align(document("abc"), document("abd", "2"))
    assert result.diagnostics["skipped_diff_regions"]
    assert sum(len(s) for s in result.ambiguous_old) == 3


def test_modified_hint_groups_bound_local_diff_without_asserting_equality(monkeypatch):
    monkeypatch.setattr("chunkevo.alignment.MAX_DIFF_PRODUCT", 20)
    old = Document("x", "1", "ABCDEFGH", [Unit("a", Span(0, 4), 0), Unit("b", Span(4, 8), 0)])
    new = Document("x", "2", "ABCXEFGY", [Unit("c", Span(0, 4), 0), Unit("d", Span(4, 8), 0)])
    result = align(old, new, [("a", "c"), ("b", "d")])
    assert sum(j is not None for j in result.old_to_new) == 6
    assert not result.diagnostics["skipped_diff_regions"]
    assert result.diagnostics["used_nonexact_hint_regions"] == 2
    assert align(old, new).diagnostics["skipped_diff_regions"]


@pytest.mark.parametrize(
    "a,b", [("xabcy", "abczz"), ("aaaaab", "baaaaa"), ("你好🍵", "好🍵你"), ("", "x"), ("x", "")]
)
def test_exact_injective_correspondence(a, b):
    result = align(document(a), document(b, "2"))
    mapped = [j for j in result.old_to_new if j is not None]
    assert len(mapped) == len(set(mapped))
    for i, j in enumerate(result.old_to_new):
        if j is not None:
            assert a[i] == b[j]
            assert result.new_to_old[j] == i
