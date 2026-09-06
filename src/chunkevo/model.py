"""Canonical coordinates are Python Unicode code points, never UTF-8 bytes."""

from dataclasses import dataclass, field


@dataclass(frozen=True, order=True)
class Span:
    start: int
    end: int

    def __post_init__(self):
        if not 0 <= self.start <= self.end:
            raise ValueError(f"Invalid half-open span: {self}")

    def __len__(self):
        return self.end - self.start


@dataclass(frozen=True)
class Unit:
    id: str
    span: Span
    paragraph: int


@dataclass
class Document:
    id: str
    version: str
    text: str
    sentences: list[Unit] = field(default_factory=list)
    paragraphs: list[Span] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    core: Span
    source: Span
    payload: str
    prefix: str = ""
    role: str = "source"


def mask_spans(mask: list[bool]) -> list[Span]:
    """Maximal contiguous true intervals, also valid for an empty mask."""
    result = []
    start = None
    for i, value in enumerate([*mask, False]):
        if value and start is None:
            start = i
        elif not value and start is not None:
            result.append(Span(start, i))
            start = None
    return result


def union_mask(length: int, spans: list[Span]) -> list[bool]:
    result = [False] * length
    for span in spans:
        if span.end > length:
            raise ValueError("Source span outside document")
        result[span.start : span.end] = [True] * len(span)
    return result


def validate_chunks(doc: Document, chunks: list[Chunk]) -> None:
    cursor = 0
    for chunk in chunks:
        if chunk.role != "source":
            raise ValueError("This diagnostic supports lossless source chunks only")
        if chunk.core.start != cursor or not len(chunk.core):
            raise ValueError("Cores must partition the document in order, without gaps")
        if not 0 <= chunk.source.start <= chunk.core.start < chunk.core.end <= chunk.source.end:
            raise ValueError("Core must be contained in source")
        if chunk.source.end > len(doc.text):
            raise ValueError("Source outside canonical text")
        if chunk.payload != chunk.prefix + doc.text[chunk.source.start : chunk.source.end]:
            raise ValueError("Payload does not preserve its declared source")
        cursor = chunk.core.end
    if cursor != len(doc.text):
        raise ValueError("Incomplete source coverage")
