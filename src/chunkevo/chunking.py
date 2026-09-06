"""Original deterministic baselines, not claimed replicas of framework chunkers."""

import re

from .model import Chunk, Document, Span, validate_chunks
from .tokenization import Tokenizer, token_cuts

SEPARATORS = [r"\n\n+", r"\n", r"(?<=[.!?]) +", r"\s+"]


def recursive_cores(text: str, tokenizer: Tokenizer, target: int) -> list[Span]:
    def split(start, end, level):
        value = text[start:end]
        if tokenizer.count(value) <= target:
            return [Span(start, end)] if start < end else []
        if level == len(SEPARATORS):
            cuts = token_cuts(value, tokenizer, target)
            result = []
            for a, b in zip(cuts, cuts[1:]):
                # Local retokenization may add a word-start token. Refine explicitly.
                cursor = a
                while cursor < b:
                    stop = b
                    while tokenizer.count(value[cursor:stop]) > target and stop > cursor:
                        stop -= 1
                    if stop == cursor:
                        raise ValueError("A single source code point exceeds target tokens")
                    result.append(Span(start + cursor, start + stop))
                    cursor = stop
            return result
        cuts = [
            start,
            *[
                start + m.end()
                for m in re.finditer(SEPARATORS[level], value)
                if m.end() < len(value)
            ],
            end,
        ]
        if len(cuts) == 2:
            return split(start, end, level + 1)
        result, pending_start, pending_end = [], None, None
        for a, b in zip(cuts, cuts[1:]):
            if tokenizer.count(text[a:b]) > target:
                if pending_start is not None:
                    result.append(Span(pending_start, pending_end))
                    pending_start = pending_end = None
                result.extend(split(a, b, level + 1))
            elif pending_start is None:
                pending_start, pending_end = a, b
            elif tokenizer.count(text[pending_start:b]) <= target:
                pending_end = b
            else:
                result.append(Span(pending_start, pending_end))
                pending_start, pending_end = a, b
        if pending_start is not None:
            result.append(Span(pending_start, pending_end))
        return result

    return split(0, len(text), 0)


def chunk_document(
    doc: Document,
    tokenizer: Tokenizer,
    method: str,
    target: int = 512,
    overlap: int = 0,
    prefix: str = "",
) -> list[Chunk]:
    if target < 1 or not 0 <= overlap < target:
        raise ValueError("Require target > 0 and 0 <= overlap < target")
    if method == "fixed":
        cuts = token_cuts(doc.text, tokenizer, target)
        cores = [Span(a, b) for a, b in zip(cuts, cuts[1:])]
    elif method == "recursive":
        cores = recursive_cores(doc.text, tokenizer, target)
    else:
        raise ValueError(f"Unknown method: {method}")
    result = []
    for i, core in enumerate(cores):
        source_start = core.start
        if overlap and i:
            previous = cores[i - 1]
            offsets = tokenizer.offsets(doc.text[previous.start : previous.end])
            if offsets:
                source_start = previous.start + offsets[max(0, len(offsets) - overlap)][0]
        source = Span(source_start, core.end)
        result.append(Chunk(core, source, prefix + doc.text[source.start : source.end], prefix))
    validate_chunks(doc, result)
    return result
