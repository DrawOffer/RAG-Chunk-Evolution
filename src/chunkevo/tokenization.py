"""Payload work and source token mass deliberately use separate measurements."""

from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .model import Span


class Tokenizer(Protocol):
    def offsets(self, text: str) -> list[tuple[int, int]]: ...
    def count(self, text: str, *, special: bool = False) -> int: ...


class HuggingFaceTokenizer:
    def __init__(self, path: Path):
        from tokenizers import Tokenizer as HFTokenizer

        self.backend = HFTokenizer.from_file(str(path))
        self.backend.no_padding()
        self.backend.no_truncation()

    def offsets(self, text):
        return self.backend.encode(text, add_special_tokens=False).offsets

    def count(self, text, *, special=False):
        return len(self.backend.encode(text, add_special_tokens=special).ids)


@dataclass
class SourceMass:
    weights: list[float]
    token_count: int
    valid: bool
    diagnostics: dict

    @classmethod
    def build(cls, text: str, tokenizer: Tokenizer):
        offsets = tokenizer.offsets(text)
        weights, coverage = [0.0] * len(text), [0] * len(text)
        invalid, zeros, count = [], 0, 0
        for a, b in offsets:
            if not 0 <= a <= b <= len(text):
                invalid.append([a, b])
                continue
            if a == b:
                zeros += 1
                continue
            count += 1
            for i in range(a, b):
                weights[i] += 1 / (b - a)
                coverage[i] += 1
        uncovered = [i for i, c in enumerate(coverage) if c == 0 and not text[i].isspace()]
        valid = not invalid and not uncovered and not zeros
        return cls(
            weights,
            count,
            valid,
            {
                "weight_policy": "each nonempty token distributes unit mass uniformly; overlaps add",
                "overlapping_characters": sum(c > 1 for c in coverage),
                "uncovered_whitespace": sum(
                    c == 0 and text[i].isspace() for i, c in enumerate(coverage)
                ),
                "uncovered_nonwhitespace": len(uncovered),
                "uncovered_nonwhitespace_positions": uncovered,
                "invalid_offsets": invalid,
                "zero_length_source_offsets": zeros,
                "source_tokens": count,
                "valid": valid,
                "na_reason": None if valid else "incomplete_or_invalid_source_offsets",
            },
        )

    def mass(self, mask: list[bool]) -> float:
        if len(mask) != len(self.weights):
            raise ValueError("Mask/source length mismatch")
        return sum(w for w, selected in zip(self.weights, mask, strict=True) if selected)

    def prefix(self) -> list[float]:
        result = [0.0]
        for weight in self.weights:
            result.append(result[-1] + weight)
        return result


def token_cuts(text: str, tokenizer: Tokenizer, target: int) -> list[int]:
    """Global token windows; preserve source bytes and do not bisect offset overlap."""
    if target < 1:
        raise ValueError("target must be positive")
    offsets = tokenizer.offsets(text)
    for a, b in offsets:
        if not 0 <= a < b <= len(text):
            raise ValueError("Invalid source offset for chunking")
    # Normalizers may emit several tokens for the same original character.
    prefix_end = [0]
    for _, end in offsets:
        prefix_end.append(max(prefix_end[-1], end))
    suffix_start = [len(text)] * (len(offsets) + 1)
    for i in range(len(offsets) - 1, -1, -1):
        suffix_start[i] = min(suffix_start[i + 1], offsets[i][0])
    cuts, index = [0], target
    while index < len(offsets):
        while index < len(offsets) and prefix_end[index] > suffix_start[index]:
            index += 1
        if index == len(offsets):
            break
        cut = suffix_start[index]
        if cuts[-1] < cut < len(text):
            cuts.append(cut)
        index += target
    if text:
        cuts.append(len(text))
    return cuts


def atomic_prefix(length: int, spans: list[Span]) -> list[float]:
    """Atomic distance counts crossed sentence starts (not semantic edit operations)."""
    starts = sorted(s.start for s in spans)
    return [float(bisect_right(starts, i)) for i in range(length + 1)]
