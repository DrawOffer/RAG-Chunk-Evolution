import hashlib
import json
from pathlib import Path

import pytest
from conftest import document

from chunkevo.chunking import chunk_document
from chunkevo.model import Chunk, Span, validate_chunks
from chunkevo.tokenization import HuggingFaceTokenizer, SourceMass


class OffsetTokenizer:
    def offsets(self, text):
        return [(0, 2), (1, 3)]


def test_fractional_mass_and_overlapping_offsets_conserve_token_mass():
    mass = SourceMass.build("abc", OffsetTokenizer())
    assert mass.valid
    assert mass.mass([True, True, True]) == 2
    assert mass.mass([False, True, False]) == 1
    assert mass.mass([True, False, False]) == 0.5
    assert mass.diagnostics["overlapping_characters"] == 1


def test_missing_nonwhitespace_marks_token_mass_unavailable():
    mass = SourceMass.build("abcd", OffsetTokenizer())
    assert not mass.valid
    assert mass.diagnostics["uncovered_nonwhitespace"] == 1


@pytest.mark.parametrize("method", ["fixed", "recursive"])
@pytest.mark.parametrize("text", ["", "ABCDEFGH", "A\n\nBCD EFGHIJK. LMNO", "你好🍵世界"])
def test_chunkers_preserve_exact_source(text, method, tokenizer):
    doc = document(text)
    chunks = chunk_document(doc, tokenizer, method, target=4, overlap=1)
    validate_chunks(doc, chunks)
    assert "".join(doc.text[c.core.start : c.core.end] for c in chunks) == text
    if method == "recursive":
        assert all(tokenizer.count(text[c.core.start : c.core.end]) <= 4 for c in chunks)


def test_recursive_prefers_paragraph_boundary(tokenizer):
    doc = document("AB\n\nCDE\n\nFG")
    chunks = chunk_document(doc, tokenizer, "recursive", target=6)
    assert [c.core.end for c in chunks] == [4, 9, 11]


def test_invalid_payload_or_derived_chunk_is_not_silently_scored():
    doc = document("abc")
    with pytest.raises(ValueError, match="preserve"):
        validate_chunks(doc, [Chunk(Span(0, 3), Span(0, 3), "ABC")])
    with pytest.raises(ValueError, match="source chunks"):
        validate_chunks(doc, [Chunk(Span(0, 3), Span(0, 3), "abc", role="derived")])


@pytest.mark.tokenizer
def test_pinned_real_tokenizer_unicode_and_specials():
    path = Path(".cache/tokenizers/bge-m3.json")
    if not path.exists():
        pytest.skip("Fetch pinned tokenizer assets to run this integration test")
    config = json.loads(Path("configs/diagnostic_001.json").read_text())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == config["tokenizer"]["sha256"]
    tokenizer = HuggingFaceTokenizer(path)
    doc = document("你好👩🏽\u200d💻 café ﬁ e\u0301\n\nhi")
    mass = SourceMass.build(doc.text, tokenizer)
    assert mass.diagnostics["overlapping_characters"] > 0
    assert mass.diagnostics["uncovered_nonwhitespace"] > 0
    assert not mass.valid
    assert tokenizer.count("abc", special=True) == tokenizer.count("abc") + 2
    for method in ["fixed", "recursive"]:
        chunks = chunk_document(doc, tokenizer, method, target=4)
        validate_chunks(doc, chunks)
        assert "".join(doc.text[c.core.start : c.core.end] for c in chunks) == doc.text
