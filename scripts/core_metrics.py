"""v0.2 core metrics on supplied exact alignment and lossless source partitions.

This module measures given outputs. It does not align documents, select chunks,
run embeddings, or certify that a supplied mapping reflects author revisions.
"""

import hashlib
import json
from fractions import Fraction

METRIC_VERSION = "v0.2"
IMPLEMENTATION_VERSION = "core_source_metrics_v1"
CONFIG_FIELDS = (
    "model_revision",
    "tokenizer_revision",
    "pooling",
    "normalization",
    "precision_policy",
    "truncation",
    "instruction_template_version",
)
_UNSET = object()


def span(pair, length):
    if len(pair) != 2 or any(type(v) is not int for v in pair):
        raise ValueError("Span must contain two integer code-point offsets")
    a, b = pair
    if not 0 <= a < b <= length:
        raise ValueError("Invalid source span")
    return a, b


def union(spans):
    result = []
    for a, b in sorted(spans):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(b, result[-1][1]))
        else:
            result.append((a, b))
    return result


def intersection(left, right):
    left, right = union(left), union(right)
    i, j, result = 0, 0, []
    while i < len(left) and j < len(right):
        a, b = left[i]
        c, d = right[j]
        if max(a, c) < min(b, d):
            result.append((max(a, c), min(b, d)))
        if b <= d:
            i += 1
        else:
            j += 1
    return result


def complement(spans, length):
    cursor, result = 0, []
    for a, b in union(spans):
        if cursor < a:
            result.append((cursor, a))
        cursor = b
    if cursor < length:
        result.append((cursor, length))
    return result


def size(spans):
    return sum(b - a for a, b in union(spans))


def validate_alignment(old, new, matches, moved_indices=()):
    moved = set(moved_indices)
    if any(type(i) is not int or not 0 <= i < len(matches) for i in moved):
        raise ValueError("Invalid moved match index")
    olds, news, stationary = [], [], []
    for i, match in enumerate(matches):
        if len(match) != 4:
            raise ValueError("Expected old and new exact spans")
        a, b = span(match[:2], len(old))
        c, d = span(match[2:], len(new))
        if old[a:b] != new[c:d]:
            raise ValueError("Alignment maps unequal source text")
        olds.append((a, b))
        news.append((c, d))
        if i not in moved:
            stationary.append((a, c))
    for spans in (olds, news):
        ordered = sorted(spans)
        if any(b > c for (_, b), (c, _) in zip(ordered, ordered[1:])):
            raise ValueError("Alignment must be one-to-one, without overlapping matches")
    positions = [c for _, c in sorted(stationary)]
    if positions != sorted(positions):
        raise ValueError("Nonmonotonic alignment requires explicit move annotations")
    return olds, news


def configuration_bytes(config):
    if any(not isinstance(config.get(k), str) or not config[k] for k in CONFIG_FIELDS):
        raise ValueError("Missing explicit embedding configuration")
    if config["truncation"] != "reject":
        raise ValueError("Core source metrics require explicit overflow rejection")
    return json.dumps(
        config, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def cache_identity(payload, config):
    identity = (payload.encode("utf-8"), configuration_bytes(config))
    serialized = json.dumps(
        {
            "schema": "full_payload_config_v1",
            "payload_utf8_hex": identity[0].hex(),
            "embedding_config_utf8_hex": identity[1].hex(),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest(), identity


def source_chunks(text, payloads):
    """Fixture/adapter helper; validates rather than searching for payload locations."""
    cursor, result = 0, []
    for payload in payloads:
        end = cursor + len(payload)
        result.append(
            {
                "payload": payload,
                "source_spans": [[cursor, end]],
                "core_spans": [[cursor, end]],
                "role": "source",
            }
        )
        cursor = end
    validate_partition(text, result)
    return result


def validate_partition(text, chunks):
    cursor = 0
    for chunk in chunks:
        if chunk.get("role") != "source" or len(chunk["source_spans"]) != 1:
            raise ValueError("Only single-span source chunks are supported")
        a, b = span(chunk["source_spans"][0], len(text))
        if a != cursor or chunk["core_spans"] != [[a, b]]:
            raise ValueError("Source partition has a gap, overlap, or incompatible core")
        if chunk["payload"] != text[a:b]:
            raise ValueError("Payload must be the exact source slice")
        if (
            "payload_sha256" in chunk
            and chunk["payload_sha256"]
            != hashlib.sha256(chunk["payload"].encode("utf-8")).hexdigest()
        ):
            raise ValueError("Supplied payload hash mismatch")
        cursor = b
    if cursor != len(text):
        raise ValueError("Source partition omits text")


class SourceMass:
    """Fractional token attribution. Unsupported/missing offsets remain NA."""

    def __init__(self, text, meter, side, offsets_override=_UNSET):
        encoded = meter.encode(text, special=False)
        offsets = (
            getattr(encoded, "offsets", None) if offsets_override is _UNSET else offsets_override
        )
        self.offsets = []
        self.reason = None
        self.raw_token_count = len(encoded.ids)
        self.uncovered_whitespace_chars = None
        if offsets is None:
            self.reason = "missing_offsets"
        elif len(offsets) != len(encoded.ids):
            self.reason = "offset_count_mismatch"
        else:
            try:
                self.offsets = [span(p, len(text)) for p in offsets]
            except (ValueError, TypeError):
                self.reason = "invalid_offsets"
            if self.reason is None:
                cursor = 0
                for a, b in self.offsets:
                    if a < cursor:
                        self.reason = "overlapping_or_unordered_offsets"
                        break
                    cursor = b
            if self.reason is None:
                uncovered = complement(self.offsets, len(text))
                if any(not char.isspace() for a, b in uncovered for char in text[a:b]):
                    self.reason = "unmapped_nonwhitespace"
                else:
                    self.uncovered_whitespace_chars = size(uncovered)
        if self.reason:
            self.reason = f"{side}:{self.reason}"

    def weight(self, spans):
        if self.reason:
            return None
        spans = union(spans)
        i, j, total = 0, 0, Fraction(0)
        while i < len(self.offsets) and j < len(spans):
            a, b = self.offsets[i]
            c, d = spans[j]
            total += Fraction(max(0, min(b, d) - max(a, c)), b - a)
            if b <= d:
                i += 1
            else:
                j += 1
        return total


def metric(numerator, denominator=1, *, unit="source_token_mass", reason=None):
    if numerator is None or denominator is None:
        if not reason:
            raise ValueError("Missing quantities require an explicit NA reason")
    elif denominator == 0:
        if not reason:
            raise ValueError("Zero denominator requires an explicit NA reason")
    else:
        reason = None
    value = None if reason else Fraction(numerator) / Fraction(denominator)
    return {
        "value": None if value is None else float(value),
        "exact": None if value is None else str(value),
        "numerator": None if numerator is None else str(numerator),
        "denominator": None if denominator is None else str(denominator),
        "unit": unit,
        "metric_version": METRIC_VERSION,
        "na_reason": reason,
    }


def evaluate_pair(
    old,
    new,
    old_chunks,
    new_chunks,
    matches,
    meter,
    old_config,
    new_config,
    *,
    document_id,
    method_namespace,
    alignment_provenance,
    moved_indices=(),
    source_offsets_override=None,
    max_input_tokens=8192,
):
    """Measure one document/method previous-version cache, with supplied exact mappings.

    Both source versions use the same supplied attribution tokenizer. The old cache
    records carry their original embedding config. Inputs are never mutated.
    """
    if not document_id or not method_namespace or not alignment_provenance:
        raise ValueError("Scope and alignment provenance are required")
    validate_partition(old, old_chunks)
    validate_partition(new, new_chunks)
    olds, news = validate_alignment(old, new, matches, moved_indices)
    old_cfg, new_cfg = configuration_bytes(old_config), configuration_bytes(new_config)
    overrides = source_offsets_override or {}
    om = SourceMass(old, meter, "old", overrides.get("old", _UNSET))
    nm = SourceMass(new, meter, "new", overrides.get("new", _UNSET))
    eold, enew = complement(olds, len(old)), complement(news, len(new))
    cached = {}
    for i, chunk in enumerate(old_chunks):
        key, identity = cache_identity(chunk["payload"], old_config)
        if key in cached and cached[key][0] != identity:
            raise ValueError("Cache identity collision")
        cached.setdefault(key, (identity, []))[1].append(i)
    seen, rows, miss_spans = {}, [], []
    miss_input = full_input = 0
    for i, chunk in enumerate(new_chunks):
        key, identity = cache_identity(chunk["payload"], new_config)
        for existing in (cached, seen):
            if key in existing and existing[key][0] != identity:
                raise ValueError("Cache identity collision")
        tokens = meter.count(chunk["payload"], special=True)
        if type(tokens) is not int or tokens < 0 or tokens > max_input_tokens:
            raise ValueError("Invalid or overflowing complete payload token count")
        hit = key in cached
        first = key not in seen
        if first:
            full_input += tokens
        if not hit:
            miss_spans.extend(chunk["source_spans"])
            if first:
                miss_input += tokens
        if not first and seen[key][1] != tokens:
            raise ValueError("Nondeterministic payload token count")
        seen[key] = (identity, tokens)
        rows.append(
            {
                "new_index": i,
                "source_span": chunk["source_spans"][0],
                "payload_sha256": hashlib.sha256(identity[0]).hexdigest(),
                "cache_key": key,
                "old_matching_indices": cached[key][1] if hit else [],
                "reuse_status": "reusable" if hit else "cache_miss",
                "compute_once_here": not hit and first,
                "input_tokens": tokens,
            }
        )
    fnew = union(miss_spans)
    unchanged = intersection(fnew, news)
    nold = om.weight([(0, len(old))] if old else [])
    nnew = nm.weight([(0, len(new))] if new else [])
    changed_old, changed_new = om.weight(eold), nm.weight(enew)
    changed = None if changed_old is None or changed_new is None else changed_old + changed_new
    total = None if nold is None or nnew is None else nold + nnew
    offset_reason = om.reason or nm.reason
    char_edit = size(eold) + size(enew)
    moved_spans = [news[i] for i in moved_indices]
    if old == new and old_cfg != new_cfg:
        zero_edit_reason = "config_only"
    elif not char_edit and moved_spans:
        zero_edit_reason = "pure_move"
    elif char_edit:
        zero_edit_reason = "format_only"
    else:
        zero_edit_reason = "noop"
    metrics = {
        "n_old": metric(nold, reason=om.reason),
        "n_new": metric(nnew, reason=nm.reason),
        "changed_old": metric(changed_old, reason=om.reason),
        "changed_new": metric(changed_new, reason=nm.reason),
        "changed_tokens": metric(changed, reason=offset_reason),
        "miss_input_tokens": metric(miss_input, unit="payload_tokens_including_special"),
        "full_new_input_tokens": metric(full_input, unit="payload_tokens_including_special"),
        "reprocessed_source": metric(nm.weight(fnew), reason=nm.reason),
        "unchanged_reprocessed": metric(nm.weight(unchanged), reason=nm.reason),
        "er": metric(changed, total, unit="ratio", reason=offset_reason or "empty_documents"),
        "er_char": metric(char_edit, len(old) + len(new), unit="ratio", reason="empty_documents"),
        "rer_compute": metric(
            miss_input, nnew, unit="ratio", reason=nm.reason or "empty_new_source"
        ),
        "rer_coverage": metric(
            nm.weight(fnew), nnew, unit="ratio", reason=nm.reason or "empty_new_source"
        ),
        "uaf": metric(
            nm.weight(unchanged), changed, unit="ratio", reason=offset_reason or zero_edit_reason
        ),
        "source_coverage_old": metric(len(old), len(old), unit="ratio", reason="empty_old_source"),
        "source_coverage_new": metric(len(new), len(new), unit="ratio", reason="empty_new_source"),
    }
    return {
        "schema": IMPLEMENTATION_VERSION,
        "metric_version": METRIC_VERSION,
        "measurement_mode": "estimated_workload",
        "embedding_executed": False,
        "scope": {
            "document_id": document_id,
            "method_namespace": method_namespace,
            "cache_policy": "same_document_previous_version",
        },
        "alignment": {
            "provenance": alignment_provenance,
            "validation": "exact_one_to_one_only",
            "human_audit_certified": False,
            "matches": matches,
            "moved_match_indices": list(moved_indices),
        },
        "source_tokenizer_policy": "same_supplied_meter_for_both_source_versions",
        "offset_audit": {
            side: {
                "reason": mass.reason,
                "raw_token_count": mass.raw_token_count,
                "uncovered_whitespace_chars": mass.uncovered_whitespace_chars,
            }
            for side, mass in (("old", om), ("new", nm))
        },
        "counts": {
            "reusable_occurrences": sum(r["reuse_status"] == "reusable" for r in rows),
            "miss_occurrences": sum(r["reuse_status"] == "cache_miss" for r in rows),
            "unique_misses": sum(r["compute_once_here"] for r in rows),
        },
        "character_counts": {
            "changed_old": size(eold),
            "changed_new": size(enew),
            "reprocessed_source": size(fnew),
            "unchanged_reprocessed": size(unchanged),
            "moved_new": size(moved_spans),
        },
        "source_sets": {
            "changed_old": eold,
            "changed_new": enew,
            "reprocessed_new": fnew,
            "unchanged_reprocessed_new": unchanged,
        },
        "metrics": metrics,
        "chunks": rows,
    }
