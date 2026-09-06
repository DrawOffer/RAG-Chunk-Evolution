"""Read the released arXivEdits sentences; this does not recover original PDFs."""

import json
import re
from pathlib import Path

from .model import Document, Span, Unit

RECONSTRUCTION = "released_sentence_reconstruction_v1"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_release(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def parse_sentence_id(value: str) -> tuple[str, int, int, int]:
    try:
        doc, version, paragraph, sentence = value.rsplit("-", 3)
        numbers = tuple(int(x) for x in (version, paragraph, sentence))
        if not doc or min(numbers) < 0 or numbers[0] == 0:
            raise ValueError
        return (doc, *numbers)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Malformed sentence ID: {value!r}") from exc


def reconstruct(doc_id: str, version: int, record: dict) -> Document:
    rows = []
    seen = set()
    for sentence_id, raw in record[str(version)].items():
        doc, ver, paragraph, sentence = parse_sentence_id(sentence_id)
        if (doc, ver) != (doc_id, version) or (paragraph, sentence) in seen:
            raise ValueError(f"Inconsistent or duplicated coordinate: {sentence_id}")
        if not isinstance(raw, str):
            raise ValueError(f"Non-string sentence: {sentence_id}")
        seen.add((paragraph, sentence))
        rows.append(
            (paragraph, sentence, sentence_id, raw.replace("\r\n", "\n").replace("\r", "\n"))
        )
    rows.sort()
    text = ""
    units, paragraphs, separators = [], [], []
    current_paragraph, paragraph_start = None, 0
    for p, _, sentence_id, value in rows:
        if current_paragraph is not None:
            separator = " " if p == current_paragraph else "\n\n"
            if p != current_paragraph:
                paragraphs.append(Span(paragraph_start, len(text)))
            separators.append(Span(len(text), len(text) + len(separator)))
            text += separator
            if p != current_paragraph:
                paragraph_start = len(text)
        units.append(Unit(sentence_id, Span(len(text), len(text) + len(value)), p))
        text += value
        current_paragraph = p
    if rows:
        paragraphs.append(Span(paragraph_start, len(text)))
    placeholders = list(re.finditer(r"\[(?:MATH|EQUATION|REF|CITATION)\]", text))
    return Document(
        doc_id,
        str(version),
        text,
        units,
        paragraphs,
        {
            "reconstruction": RECONSTRUCTION,
            "generated_separator_spans": [vars(s) for s in separators],
            "license": record.get("license", {}).get(str(version)),
            "arxiv_link": record.get("arxiv_link"),
            "placeholder_count": len(placeholders),
            "placeholder_characters": sum(m.end() - m.start() for m in placeholders),
            "scope": "released extracted sentences; no PDF completeness guarantee",
        },
    )


def transition(release: dict, doc_id: str, old: int, new: int):
    if new != old + 1:
        raise ValueError("Diagnostic transitions must be numerically consecutive")
    record = release[doc_id]
    before, after = reconstruct(doc_id, old, record), reconstruct(doc_id, new, record)
    old_ids = {u.id for u in before.sentences}
    new_ids = {u.id for u in after.sentences}
    hints = set()
    for pair in record.get("alignment", []):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected sentence alignment pairs")
        a, b = pair
        da, va, _, _ = parse_sentence_id(a)
        db, vb, _, _ = parse_sentence_id(b)
        if da != doc_id or db != doc_id:
            raise ValueError("Cross-document alignment hint")
        if va == old and vb == new:
            if a not in old_ids or b not in new_ids:
                raise ValueError("Alignment endpoint absent from selected reconstruction")
            hints.add((a, b))
    return before, after, sorted(hints)
