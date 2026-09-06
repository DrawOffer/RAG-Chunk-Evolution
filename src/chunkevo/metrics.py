"""Diagnostic metric contract v0.3; no embedding or index service is called."""

import bisect
import hashlib
import json
from collections import defaultdict

from .alignment import Alignment
from .model import Document, Span, mask_spans, union_mask, validate_chunks
from .tokenization import SourceMass, atomic_prefix

METRIC_VERSION = "0.3-diagnostic"
CACHE_SCHEMA = "exact_payload_config_v1"


def canonical_json(value) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def identity(payload: str, config: dict):
    serialized = canonical_json({"schema": CACHE_SCHEMA, "payload": payload, "config": config})
    return hashlib.sha256(serialized).hexdigest(), serialized


def ratio(numerator, denominator, unit="ratio", reason=None):
    valid = numerator is not None and denominator is not None and denominator > 0 and not reason
    return {
        "value": numerator / denominator if valid else None,
        "numerator": numerator,
        "denominator": denominator,
        "unit": unit,
        "na_reason": None if valid else reason or "zero_denominator",
    }


def _regions(mapping, opposite, own_moves, opposite_moves):
    regions = mask_spans([v is None for v in mapping]) + list(own_moves)
    projected = mask_spans([v is None for v in opposite]) + list(opposite_moves)
    for span in projected:
        left, right = span.start - 1, span.end
        while left >= 0 and opposite[left] is None:
            left -= 1
        while right < len(opposite) and opposite[right] is None:
            right += 1
        if left >= 0:
            gap = opposite[left] + 1
            regions.append(Span(gap, gap))
        if right < len(opposite):
            gap = opposite[right]
            regions.append(Span(gap, gap))
        if left < 0 and right == len(opposite):
            regions.append(Span(0, 0))
    merged = []
    for span in sorted(set(regions)):
        if merged and span.start <= merged[-1].end:
            merged[-1] = Span(merged[-1].start, max(merged[-1].end, span.end))
        else:
            merged.append(span)
    return merged


def propagation(
    points: list[int], regions: list[Span], doc: Document, mass: SourceMass, *, unavailable=None
):
    """Supremum over affected character endpoints or boundary gaps.

    Each point uses its nearest edit, never the hull of separate edits.
    Token distances use source-mass prefix differences. Atomic distance counts
    sentence-start coordinates crossed. Empty measurable impact has radius zero.
    """
    reason = unavailable or ("change_without_edit_region" if points and not regions else None)
    result = {}
    starts = [s.start for s in regions]
    axes = {
        "codepoints": list(range(len(doc.text) + 1)),
        "tokens": mass.prefix(),
        "sentence_starts": atomic_prefix(len(doc.text), [u.span for u in doc.sentences]),
    }
    for unit, axis in axes.items():
        unit_reason = reason or (mass.diagnostics["na_reason"] if unit == "tokens" else None)
        if unit == "sentence_starts" and not doc.sentences:
            unit_reason = unit_reason or "no_sentence_units"
        radius = 0
        if not unit_reason:
            for point in points:
                index = bisect.bisect_right(starts, point) - 1
                if index >= 0 and point <= regions[index].end:
                    continue
                distances = []
                if index >= 0:
                    distances.append(axis[point] - axis[regions[index].end])
                if index + 1 < len(regions):
                    distances.append(axis[regions[index + 1].start] - axis[point])
                radius = max(radius, min(distances))
        result[unit] = ratio(None if unit_reason else radius, 1, unit, unit_reason)
    result["document_fraction"] = ratio(
        result["codepoints"]["value"], len(doc.text), reason=result["codepoints"]["na_reason"]
    )
    return result


def _distribution(values):
    ordered = sorted(values)

    def percentile(p):
        if not ordered:
            return None
        x = p * (len(ordered) - 1)
        low = int(x)
        return ordered[low] + (ordered[min(low + 1, len(ordered) - 1)] - ordered[low]) * (x - low)

    return {
        "count": len(values),
        "min": min(values) if values else None,
        "p10": percentile(0.1),
        "p50": percentile(0.5),
        "p90": percentile(0.9),
        "max": max(values) if values else None,
        "sum": sum(values),
    }


def _index_work(old, new, old_chunks, new_chunks, alignment, old_keys, new_keys):
    remaining = set(range(len(old_chunks)))
    pairs, used_new = [], set()
    # Prefer exact source correspondence among identical vector identities.
    for j, target in enumerate(new_chunks):
        for i in sorted(remaining):
            source = old_chunks[i]
            mapping = alignment.old_to_new[source.source.start : source.source.end]
            if (
                old_keys[i] == new_keys[j]
                and len(source.source) == len(target.source)
                and mapping == list(range(target.source.start, target.source.end))
            ):
                pairs.append((i, j, "exact_source"))
                remaining.remove(i)
                used_new.add(j)
                break
    by_key = defaultdict(list)
    for i in sorted(remaining, reverse=True):
        by_key[old_keys[i]].append(i)
    for j, key in enumerate(new_keys):
        if j not in used_new and by_key[key]:
            i = by_key[key].pop()
            pairs.append((i, j, "payload_fifo"))
            remaining.remove(i)
            used_new.add(j)
    updates = sum(
        (old.id, old.version, old_chunks[i].source, old_chunks[i].core)
        != (new.id, new.version, new_chunks[j].source, new_chunks[j].core)
        for i, j, _ in pairs
    )
    deletes, inserts = len(remaining), len(new_chunks) - len(used_new)
    return {
        "policy": "exact_source_then_payload_fifo_v1",
        "metadata_schema": ["document_id", "version_id", "source_span", "core_span"],
        "deletes": deletes,
        "inserts": inserts,
        "metadata_updates": updates,
        "write_ratio": ratio(deletes + inserts + updates, len(old_chunks) + len(new_chunks)),
        "pairs": [{"old": i, "new": j, "rule": rule} for i, j, rule in sorted(pairs)],
        "deleted_occurrences": sorted(remaining),
        "inserted_occurrences": sorted(set(range(len(new_chunks))) - used_new),
        "physical_io_measured": False,
    }


def evaluate(
    old: Document,
    new: Document,
    old_chunks,
    new_chunks,
    alignment: Alignment,
    tokenizer,
    config: dict,
    new_config: dict | None = None,
    target: int = 512,
):
    validate_chunks(old, old_chunks)
    validate_chunks(new, new_chunks)
    if old.id != new.id:
        raise ValueError("Previous-version cache requires the same document ID")
    new_config = config if new_config is None else new_config
    if len(alignment.old_to_new) != len(old.text) or len(alignment.new_to_old) != len(new.text):
        raise ValueError("Alignment/document mismatch")
    old_mass, new_mass = (
        SourceMass.build(old.text, tokenizer),
        SourceMass.build(new.text, tokenizer),
    )
    old_changed = [j is None for j in alignment.old_to_new]
    new_changed = [i is None for i in alignment.new_to_old]
    token_reason = old_mass.diagnostics["na_reason"] or new_mass.diagnostics["na_reason"]
    changed_tokens = (
        None if token_reason else old_mass.mass(old_changed) + new_mass.mass(new_changed)
    )
    changed_chars = sum(old_changed) + sum(new_changed)

    old_identities = [identity(c.payload, config) for c in old_chunks]
    new_identities = [identity(c.payload, new_config) for c in new_chunks]
    cache, all_identities = {}, {}
    for key, value in [*old_identities, *new_identities]:
        if key in all_identities and all_identities[key] != value:
            raise ValueError("Cache hash collision")
        all_identities[key] = value
    for key, value in old_identities:
        cache[key] = value
    old_keys, new_keys = [k for k, _ in old_identities], [k for k, _ in new_identities]
    missing = set(new_keys) - cache.keys()
    miss_occurrences = [i for i, key in enumerate(new_keys) if key in missing]
    payload_counts = [tokenizer.count(c.payload, special=True) for c in new_chunks]
    old_counts = [tokenizer.count(c.payload, special=True) for c in old_chunks]
    for counts, policy in [(old_counts, config), (payload_counts, new_config)]:
        if any(n > policy.get("max_input_tokens", 8192) for n in counts):
            raise ValueError("Complete payload exceeds model context; truncation is forbidden")
    unique_miss_counts = {new_keys[i]: payload_counts[i] for i in miss_occurrences}
    fresh = union_mask(len(new.text), [new_chunks[i].source for i in miss_occurrences])
    reprocessed = [f and not c for f, c in zip(fresh, new_changed, strict=True)]
    unchanged_work = None if not new_mass.valid else new_mass.mass(reprocessed)
    gaps = alignment.comparable_gaps()
    old_boundaries = {c.core.end for c in old_chunks[:-1]}
    new_boundaries = {c.core.end for c in new_chunks[:-1]}
    flips = [(i, j) for i, j in gaps if (i in old_boundaries) != (j in new_boundaries)]
    boundary_union = sum(i in old_boundaries or j in new_boundaries for i, j in gaps)
    if changed_chars:
        kind = "format-only" if changed_tokens == 0 else "content-change"
    elif alignment.moves:
        kind = "pure-move"
    elif config != new_config:
        kind = "config-only"
    elif missing:
        kind = "payload-only"
    else:
        kind = "noop"
    uaf_reason = token_reason or (kind if changed_tokens == 0 else None)

    old_regions = _regions(
        alignment.old_to_new,
        alignment.new_to_old,
        [a.old for a in alignment.moves],
        [a.new for a in alignment.moves],
    )
    new_regions = _regions(
        alignment.new_to_old,
        alignment.old_to_new,
        [a.new for a in alignment.moves],
        [a.old for a in alignment.moves],
    )
    fresh_points = sorted({p for i, yes in enumerate(reprocessed) if yes for p in (i, i + 1)})
    prior_points = sorted(
        {
            p
            for j, yes in enumerate(reprocessed)
            if yes
            for p in (alignment.new_to_old[j], alignment.new_to_old[j] + 1)
        }
    )
    no_gaps = "no_comparable_gaps" if not gaps else None
    metrics = {
        "ER": ratio(
            changed_tokens, old_mass.token_count + new_mass.token_count, reason=token_reason
        ),
        "ER_char": ratio(changed_chars, len(old.text) + len(new.text)),
        "URBC_char": ratio(len(flips), len(gaps), reason=no_gaps),
        "BCR": ratio(len(flips), boundary_union),
        "boundary_flips_per_1000_gaps": ratio(
            1000 * len(flips), len(gaps), "flips/1000_gaps", no_gaps
        ),
        "comparable_gap_coverage": ratio(len(gaps), max(0, min(len(old.text), len(new.text)) - 1)),
        "old_boundary_mappable": ratio(
            sum(i in old_boundaries for i, _ in gaps), len(old_boundaries)
        ),
        "new_boundary_mappable": ratio(
            sum(j in new_boundaries for _, j in gaps), len(new_boundaries)
        ),
        "RER_compute": ratio(
            sum(unique_miss_counts.values()),
            new_mass.token_count,
            reason=new_mass.diagnostics["na_reason"],
        ),
        "RER_coverage": ratio(
            new_mass.mass(fresh) if new_mass.valid else None,
            new_mass.token_count,
            reason=new_mass.diagnostics["na_reason"],
        ),
        "UAF": ratio(unchanged_work, changed_tokens, reason=uaf_reason),
    }
    for side, doc, chunks in [("old", old, old_chunks), ("new", new, new_chunks)]:
        metrics[f"{side}_source_coverage"] = ratio(
            sum(union_mask(len(doc.text), [c.source for c in chunks])), len(doc.text)
        )
        metrics[f"{side}_core_coverage"] = ratio(
            sum(union_mask(len(doc.text), [c.core for c in chunks])), len(doc.text)
        )
    seen = set(cache)
    chunks_trace = []
    for i, chunk in enumerate(new_chunks):
        key = new_keys[i]
        decision = (
            "previous_version_hit"
            if key in cache
            else ("new_version_deduplicated" if key in seen else "unique_miss")
        )
        seen.add(key)
        chunks_trace.append(
            {
                "occurrence": i,
                "core": vars(chunk.core),
                "source": vars(chunk.source),
                "payload": chunk.payload,
                "payload_sha256": hashlib.sha256(chunk.payload.encode()).hexdigest(),
                "cache_key": key,
                "cache_decision": decision,
                "input_tokens": payload_counts[i],
            }
        )
    source_occurrence_work = (
        sum(
            new_mass.mass(union_mask(len(new.text), [new_chunks[i].source]))
            for i in miss_occurrences
        )
        if new_mass.valid
        else None
    )
    return {
        "metric_version": METRIC_VERSION,
        "document_id": old.id,
        "old_version": old.version,
        "new_version": new.version,
        "measurement": "estimated_workload",
        "transition_kind": kind,
        "metrics": metrics,
        "counts": {
            "old_characters": len(old.text),
            "new_characters": len(new.text),
            "old_source_tokens": old_mass.token_count,
            "new_source_tokens": new_mass.token_count,
            "changed_characters": changed_chars,
            "changed_tokens": changed_tokens,
            "old_changed_characters": sum(old_changed),
            "new_changed_characters": sum(new_changed),
            "old_changed_tokens": old_mass.mass(old_changed) if old_mass.valid else None,
            "new_changed_tokens": new_mass.mass(new_changed) if new_mass.valid else None,
            "unchanged_reprocessed_tokens": unchanged_work,
            "miss_source_tokens_before_occurrence_dedup": source_occurrence_work,
            "old_occurrences": len(old_chunks),
            "new_occurrences": len(new_chunks),
            "old_unique_vectors": len(set(old_keys)),
            "new_unique_vectors": len(set(new_keys)),
            "unique_vector_misses": len(missing),
            "miss_occurrences": len(miss_occurrences),
            "previous_version_hit_occurrences": len(new_chunks) - len(miss_occurrences),
            "within_new_version_deduplicated_misses": len(miss_occurrences) - len(missing),
            "planned_embedding_tokens": sum(unique_miss_counts.values()),
            "full_reembed_payload_tokens": sum(payload_counts),
            "full_reembed_unique_payload_tokens": sum(dict(zip(new_keys, payload_counts)).values()),
            "initial_build_unique_payload_tokens": sum(dict(zip(old_keys, old_counts)).values()),
            "actual_embedding_requests": 0,
            "actual_embedding_tokens": 0,
            "physical_index_writes": None,
            "moved_old_characters": sum(len(a.old) for a in alignment.moves),
            "moved_new_characters": sum(len(a.new) for a in alignment.moves),
            "moved_new_token_mass": new_mass.mass(
                union_mask(len(new.text), [a.new for a in alignment.moves])
            )
            if new_mass.valid
            else None,
        },
        "alignment_quality": {
            "human_audited": False,
            "ambiguous_old_characters": sum(len(s) for s in alignment.ambiguous_old),
            "ambiguous_new_characters": sum(len(s) for s in alignment.ambiguous_new),
            "skipped_diff_regions": len(alignment.diagnostics["skipped_diff_regions"]),
            "source_offset_diagnostics": {"old": old_mass.diagnostics, "new": new_mass.diagnostics},
        },
        "propagation": {
            "boundary_new": propagation(
                [j for _, j in flips], new_regions, new, new_mass, unavailable=no_gaps
            ),
            "boundary_old": propagation(
                [i for i, _ in flips], old_regions, old, old_mass, unavailable=no_gaps
            ),
            "recompute_new": propagation(fresh_points, new_regions, new, new_mass),
            "recompute_old": propagation(prior_points, old_regions, old, old_mass),
        },
        "chunk_statistics": {
            "old_payload_tokens": _distribution(old_counts),
            "new_payload_tokens": _distribution(payload_counts),
            "new_core_tokens": _distribution(
                [tokenizer.count(new.text[c.core.start : c.core.end]) for c in new_chunks]
            ),
            "core_over_target": sum(
                tokenizer.count(new.text[c.core.start : c.core.end]) > target for c in new_chunks
            ),
        },
        "index": _index_work(old, new, old_chunks, new_chunks, alignment, old_keys, new_keys),
        "trace": {
            "cache_scope": "same_document_previous_version",
            "old_config": config,
            "new_config": new_config,
            "flipped_gaps": [{"old": i, "new": j} for i, j in flips],
            "edit_regions_old": [vars(s) for s in old_regions],
            "edit_regions_new": [vars(s) for s in new_regions],
            "old_chunks": [
                {
                    "core": vars(c.core),
                    "source": vars(c.source),
                    "payload": c.payload,
                    "cache_key": key,
                }
                for c, key in zip(old_chunks, old_keys, strict=True)
            ],
            "new_chunks": chunks_trace,
        },
    }
