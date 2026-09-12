"""Recursive splitting with content-anchored packing.

The chunker reuses the recursive unit splitter (paragraph, line, sentence, then
fixed windows for oversized units) and replaces the final greedy packing step:
a chunk is closed after a unit when the chunk holds at least ``min_tokens`` and
the unit's normalised content hash falls in the anchor class, or when the next
unit would exceed ``max_tokens``.  Boundaries therefore depend on local unit
content, not on accumulated length, so an edit moves only the boundaries near
it.  The chunker sees the current text and fixed settings only.
"""

import hashlib
import re

from chunking_pilot import SEPARATORS, digest, fixed_spans, validate_chunks

METHOD = "anchored"
SETTINGS_KEYS = ("max_tokens", "min_tokens", "mask_bits")
WHITESPACE = re.compile(r"\s+")


def recursive_units(text, meter, target):
    """Same unit decomposition as recursive_spans, before packing."""
    if target < 1:
        raise ValueError("Target must be positive")

    def units(start, end, level):
        if meter.count(text[start:end]) <= target:
            return [(start, end)] if start < end else []
        if level == len(SEPARATORS):
            return [(start + a, start + b) for a, b in fixed_spans(text[start:end], meter, target)]
        cuts = [start] + [m.end() for m in SEPARATORS[level].finditer(text, start, end)]
        if cuts[-1] != end:
            cuts.append(end)
        return [part for a, b in zip(cuts, cuts[1:]) for part in units(a, b, level + 1)]

    return units(0, len(text), 0)


def normalise(unit_text):
    return WHITESPACE.sub(" ", unit_text).strip()


def anchor_value(unit_text):
    """Stable 64-bit content hash of the normalised unit; empty units never anchor."""
    content = normalise(unit_text)
    if not content:
        return None
    return int.from_bytes(hashlib.blake2b(content.encode("utf-8"), digest_size=8).digest(), "big")


def is_anchor(unit_text, mask_bits):
    value = anchor_value(unit_text)
    return value is not None and value & ((1 << mask_bits) - 1) == 0


def check_settings(settings):
    if set(settings) != set(SETTINGS_KEYS):
        raise ValueError(f"Anchored settings need exactly {SETTINGS_KEYS}")
    maximum, minimum, bits = (settings[k] for k in SETTINGS_KEYS)
    if not (isinstance(maximum, int) and isinstance(minimum, int) and isinstance(bits, int)):
        raise ValueError("Anchored settings must be integers")
    if not (1 <= minimum <= maximum) or bits < 0:
        raise ValueError("Need 1 <= min_tokens <= max_tokens and mask_bits >= 0")
    return maximum, minimum, bits


def anchored_spans(text, meter, settings):
    maximum, minimum, bits = check_settings(settings)
    packed, open_chunk = [], False
    for start, end in recursive_units(text, meter, maximum):
        if open_chunk and meter.count(text[packed[-1][0]:end]) <= maximum:
            packed[-1] = (packed[-1][0], end)
        else:
            packed.append((start, end))
        open_chunk = True
        if meter.count(text[packed[-1][0]:end]) >= minimum and is_anchor(text[start:end], bits):
            open_chunk = False
    return packed


def chunk_anchored(text, meter, settings):
    """Chunk dictionaries in the same exact-slice format as chunk_text."""
    spans = anchored_spans(text, meter, settings)
    chunks = []
    for index, (start, end) in enumerate(spans):
        payload = text[start:end]
        chunks.append({"index": index, "source_spans": [[start, end]], "core_spans": [[start, end]],
                       "role": "source", "payload": payload, "payload_sha256": digest(payload),
                       "content_tokens": meter.count(payload),
                       "input_tokens_with_special": meter.count(payload, special=True)})
    validate_chunks(text, chunks, meter, settings["max_tokens"])
    return chunks


def settings_for_target(target, mask_bits, min_fraction=0.25):
    """Grid convenience: min_tokens as a fixed fraction of the target (calibration may choose otherwise)."""
    return {"max_tokens": int(target), "min_tokens": max(1, int(int(target) * min_fraction)), "mask_bits": int(mask_bits)}
