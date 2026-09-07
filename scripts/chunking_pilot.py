"""Split the frozen five-paper pilot and measure exact-payload reuse; no model calls."""

import argparse
import importlib.metadata
import json
import platform
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from dataset_pilot import (
    digest,
    read_json,
    validate_document,
    verified_asset,
    write_json,
    write_jsonl,
)
from tokenizers import Tokenizer

METHODS = ("fixed", "recursive")
SEPARATORS = (re.compile(r"\n\n+"), re.compile(r"\n"), re.compile(r"(?<=[.!?。！？])\s+"))


class TokenMeter:
    def __init__(self, tokenizer):
        self.tokenizer = tokenizer
        tokenizer.no_truncation()
        tokenizer.no_padding()

    def encode(self, text, special=False):
        return self.tokenizer.encode(text, add_special_tokens=special)

    def count(self, text, special=False):
        return len(self.encode(text, special).ids)


def fixed_spans(text, meter, target):
    """Greedy token windows, preserving original Unicode slices and all whitespace."""
    if target < 1:
        raise ValueError("Target must be positive")
    start, result = 0, []
    while start < len(text):
        remaining = text[start:]
        encoded = meter.encode(remaining)
        if len(encoded.ids) <= target:
            end = len(text)
        else:
            # Prefer the next token's start. Do not cut through overlapping offsets
            # (e.g. byte-fallback tokens representing one Unicode character).
            offsets = encoded.offsets
            boundaries, covered_end = [], 0
            for index, (a, b) in enumerate(offsets):
                if not 0 <= a <= b <= len(remaining):
                    raise ValueError("Invalid tokenizer offsets")
                if index and a >= covered_end and a > 0 and index <= target:
                    boundaries.append(a)
                covered_end = max(covered_end, b)
            cut = next(
                (a for a in reversed(boundaries) if meter.count(remaining[:a]) <= target), None
            )
            if cut is None:
                raise ValueError("No source-preserving token boundary fits target")
            end = start + cut
        result.append((start, end))
        start = end
    return result


def recursive_spans(text, meter, target):
    """Recursively split oversized units, then greedily pack contiguous units."""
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

    packed = []
    for start, end in units(0, len(text), 0):
        if packed and meter.count(text[packed[-1][0] : end]) <= target:
            packed[-1] = (packed[-1][0], end)
        else:
            packed.append((start, end))
    return packed


def chunk_text(text, meter, method, target):
    # The chunker receives text only: no old version, sentence labels, qrels or alignment.
    if method not in METHODS:
        raise ValueError("Unsupported method")
    spans = (fixed_spans if method == "fixed" else recursive_spans)(text, meter, target)
    chunks = []
    for index, (start, end) in enumerate(spans):
        payload = text[start:end]
        chunks.append(
            {
                "index": index,
                "source_spans": [[start, end]],
                "core_spans": [[start, end]],
                "role": "source",
                "payload": payload,
                "payload_sha256": digest(payload),
                "content_tokens": meter.count(payload),
                "input_tokens_with_special": meter.count(payload, special=True),
            }
        )
    validate_chunks(text, chunks, meter, target)
    return chunks


def validate_chunks(text, chunks, meter, target):
    cursor = 0
    for index, chunk in enumerate(chunks):
        ((start, end),) = chunk["source_spans"]
        if not (start == cursor < end <= len(text)) or chunk["index"] != index:
            raise ValueError("Chunks overlap, omit source characters or have invalid ordering")
        payload = text[start:end]
        if chunk["core_spans"] != [[start, end]] or chunk["payload"] != payload:
            raise ValueError("Chunk is not an exact source slice")
        if chunk["payload_sha256"] != digest(payload):
            raise ValueError("Payload hash mismatch")
        if chunk["content_tokens"] != meter.count(payload) or chunk["content_tokens"] > target:
            raise ValueError("Incorrect token count or oversized chunk")
        if chunk["input_tokens_with_special"] != meter.count(payload, special=True):
            raise ValueError("Incorrect complete-input token count")
        cursor = end
    if cursor != len(text):
        raise ValueError("Chunks omit the end of the source")


def compare_payloads(old, new):
    """Document-local, method-local previous-version cache, keyed by exact bytes.

    This is potential vector reuse under an unchanged future embedding configuration.
    It neither creates vectors nor matches index occurrences across versions.
    """
    cached = defaultdict(list)
    for chunk in old:
        cached[chunk["payload"].encode("utf-8")].append(chunk["index"])
    fresh = {}
    for chunk in new:
        key = chunk["payload"].encode("utf-8")
        chunk["old_matching_indices"] = cached.get(key, [])
        chunk["reuse_status"] = "reusable" if key in cached else "cache_miss"
        chunk["compute_once_here"] = key not in cached and key not in fresh
        if key not in cached:
            fresh.setdefault(key, chunk)
    unique_old = {c["payload"]: c for c in old}
    unique_new = {c["payload"]: c for c in new}
    full = sum(c["input_tokens_with_special"] for c in unique_new.values())
    miss = sum(c["input_tokens_with_special"] for c in fresh.values())
    lengths = sorted(c["content_tokens"] for c in new)

    def quantile(p):
        if not lengths:
            return None
        position = (len(lengths) - 1) * p
        lo = int(position)
        hi = min(lo + 1, len(lengths) - 1)
        return lengths[lo] + (lengths[hi] - lengths[lo]) * (position - lo)

    return {
        "old_chunks": len(old),
        "new_chunks": len(new),
        "old_unique_payloads": len(unique_old),
        "new_unique_payloads": len(unique_new),
        "reusable_new_occurrences": sum(c["reuse_status"] == "reusable" for c in new),
        "cache_miss_occurrences": sum(c["reuse_status"] == "cache_miss" for c in new),
        "unique_miss_payloads": len(fresh),
        "initial_input_tokens_estimated": sum(
            c["input_tokens_with_special"] for c in unique_old.values()
        ),
        "full_new_input_tokens_estimated": full,
        "miss_input_tokens_estimated": miss,
        "saved_input_fraction": (full - miss) / full if full else None,
        "saved_input_fraction_na_reason": None if full else "no_new_input_tokens",
        "new_chunk_tokens": {"p10": quantile(0.1), "p50": quantile(0.5), "p90": quantile(0.9)},
    }


def load_inputs(root, config, pack):
    if config["schema"] != "chunking_pilot_config_v1" or config["methods"] != list(METHODS):
        raise ValueError("Unsupported pilot configuration")
    if config["target_content_tokens"] != 512 or config["overlap_tokens"] != 0:
        raise ValueError("This frozen run requires 512 tokens and zero overlap")
    for name, expected in config["input_sha256"].items():
        if digest((pack / name).read_bytes()) != expected:
            raise ValueError(f"Frozen input hash mismatch: {name}")

    def rows(name):
        return [json.loads(line) for line in (pack / name).read_text().splitlines()]

    documents, pairs = rows("smoke_documents.jsonl"), rows("smoke_transitions.jsonl")
    keyed = {(d["document_id"], d["version_id"]): d for d in documents}
    if len(documents) != 10 or len(keyed) != 10:
        raise ValueError("Expected ten unique document versions")
    if [p["document_id"] for p in pairs] != config["document_ids"]:
        raise ValueError("Frozen cohort mismatch")
    for pair in pairs:
        if (pair["old_version"], pair["new_version"], pair["study_split"]) != (1, 2, "development"):
            raise ValueError("Unexpected split or version transition")
        for version in ("1", "2"):
            validate_document(keyed[pair["document_id"], version])
    meter = TokenMeter(Tokenizer.from_file(str(verified_asset(root, config["tokenizer"]))))
    return keyed, pairs, meter


def git_state(root):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args])

    status = git("status", "--porcelain")
    return {
        "git_sha": git("rev-parse", "HEAD").decode().strip(),
        "git_dirty": bool(status.strip()),
        "dirty_diff_sha256": digest(git("diff", "HEAD", "--binary")) if status.strip() else None,
        "working_tree_status_sha256": digest(status),
    }


def build(root, config_path, pack, output):
    from chunking_review import render

    config = read_json(config_path)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "chunking_pilot_manifest_v1",
        "config": config,
        "config_sha256": digest(config_path.read_bytes()),
        "code_sha256": {
            name: digest((root / name).read_bytes())
            for name in (
                "scripts/chunking_pilot.py",
                "scripts/chunking_review.py",
                "scripts/dataset_pilot.py",
            )
        },
        "dependency_lock_sha256": digest((root / "uv.lock").read_bytes()),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "tokenizers_version": importlib.metadata.version("tokenizers"),
        "execution": "estimated_workload; tokenization only; no model or index calls",
        **git_state(root),
    }
    try:
        keyed, pairs, meter = load_inputs(root, config, pack)
        records, summaries, failures = [], [], []
        for pair in pairs:
            for method in METHODS:
                identity = {"document_id": pair["document_id"], "method": method}
                try:
                    docs = [keyed[pair["document_id"], v] for v in ("1", "2")]
                    old, new = [
                        chunk_text(d["text"], meter, method, config["target_content_tokens"])
                        for d in docs
                    ]
                    comparison = compare_payloads(old, new)
                    summaries.append({**identity, **comparison, "status": "success"})
                    for doc, chunks in zip(docs, (old, new), strict=True):
                        records.append(
                            {
                                "schema": "source_chunk_partition_v1",
                                **identity,
                                "version_id": doc["version_id"],
                                "study_split": "development",
                                "source_url": doc["source_url"],
                                "text_sha256": doc["text_sha256"],
                                "source_tokens": doc["source_tokens"],
                                "chunks": chunks,
                                "source_coverage": 1.0,
                                "overlap_characters": 0,
                                "over_target_chunks": 0,
                            }
                        )
                except Exception as exc:
                    failures.append(
                        {**identity, "error_type": type(exc).__name__, "error": str(exc)}
                    )
        aggregates = {}
        for method in METHODS:
            rows = [s for s in summaries if s["method"] == method]
            aggregates[method] = {
                "successful_documents": len(rows),
                **{
                    name: sum(row[name] for row in rows)
                    for name in (
                        "old_chunks",
                        "new_chunks",
                        "reusable_new_occurrences",
                        "cache_miss_occurrences",
                        "unique_miss_payloads",
                        "full_new_input_tokens_estimated",
                        "miss_input_tokens_estimated",
                    )
                },
                "macro_saved_input_fraction": sum(r["saved_input_fraction"] for r in rows)
                / len(rows)
                if rows
                else None,
            }
        summary = {
            "schema": "chunking_pilot_summary_v1",
            "status": "partial" if failures else "success",
            "study_split": "development",
            "documents": len(pairs),
            "source_versions": len(keyed),
            "successful_partitions": len(records),
            "failed_comparisons": len(failures),
            "model_calls": 0,
            "vectors_created": 0,
            "retrieval_executed": False,
            "human_approved_documents": 0,
            "all_successful_partitions_preserve_every_character": True,
            "cache_scope": "previous_version; same_document_and_method; exact_utf8_payload",
            "reuse_assumption": "future embedding configuration and complete payload stay identical",
            "interpretation": "cache miss is not evidence that every character in a chunk was edited",
            "not_measured": {
                "ER_URBC_UAF_PR": "natural character alignment not audited or executed in this pilot",
                "retrieval_quality": "no embeddings or retrieval; questions remain unreviewed drafts",
                "physical_cost_and_index_writes": "no model or index execution",
            },
            "methods": aggregates,
            "comparisons": summaries,
            "failures": failures,
        }
        write_jsonl(output / "chunks.jsonl", records)
        write_json(output / "summary.json", summary)
        render(records, summary, output / "review.html")
        manifest["status"] = summary["status"]
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["outputs"] = {
            p.name: digest(p.read_bytes())
            for p in sorted(output.iterdir())
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--config", type=Path, default=Path("configs/chunking_pilot_001.json"))
    parser.add_argument("--pack", type=Path, default=Path("data/processed/pilot_001"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = build(args.root, args.config, args.pack, args.output)
    print(json.dumps({k: v for k, v in summary.items() if k != "comparisons"}, indent=2))
    if summary["status"] != "success":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
