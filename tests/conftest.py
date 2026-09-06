import pytest

from chunkevo.model import Document, Span, Unit


class CharacterTokenizer:
    def offsets(self, text):
        return [(i, i + 1) for i in range(len(text))]

    def count(self, text, *, special=False):
        return len(text)


def document(text, version="1", structured=False):
    doc = Document("fixture", version, text)
    if structured:
        cursor = 0
        for p, value in enumerate(text.split("\n\n")):
            span = Span(cursor, cursor + len(value))
            doc.paragraphs.append(span)
            doc.sentences.append(Unit(f"fixture-{version}-{p}-0", span, p))
            cursor += len(value) + 2
    return doc


@pytest.fixture
def tokenizer():
    return CharacterTokenizer()


@pytest.fixture
def policy():
    return {
        "model_revision": "fixture-model-v1",
        "tokenizer_revision": "character-v1",
        "pooling": "none",
        "normalization": "none",
        "precision_policy": "fixture",
        "truncation": "forbidden",
        "instruction_template_version": "none",
        "max_input_tokens": 8192,
    }
