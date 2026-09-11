"""Resume a frozen development grid from authenticated local artifacts.

Only transport and input recovery change. Source reservations, method parameters,
AI labels and historical experiment files remain untouched.
"""

import argparse
import math
import time
import urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from basic_validation import grid, read, run, sha, verify_case, write


def child(root, relative):
    """Reject absolute/traversing or symlink-escaped artifact paths."""
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unsafe artifact path")
    root = Path(root).resolve()
    result = (root / relative).resolve()
    if result == root or root not in result.parents:
        raise ValueError("Unsafe artifact path")
    return result


def seed_cache(previous, expected_manifest_sha, output):
    previous, output = Path(previous), Path(output)
    manifest_path = previous / "manifest.json"
    if sha(manifest_path.read_bytes()) != expected_manifest_sha:
        raise ValueError("Resume manifest hash mismatch")
    manifest = read(manifest_path)
    if manifest["status"] != "checks_completed":
        raise ValueError("Resume run did not finish its checks")
    for relative, expected in manifest["output_sha256"].items():
        if sha(child(previous, relative).read_bytes()) != expected:
            raise ValueError("Resume output hash mismatch")
    if "restored_cases.json" not in manifest["output_sha256"]:
        raise ValueError("Resume cases lack a manifest binding")
    copied = {}
    for case in read(previous / "restored_cases.json")["cases"]:
        for old_path, expected in case["assets_sha256"].items():
            parts = Path(old_path).parts
            if parts.count("raw_snapshots") != 1:
                raise ValueError("Unknown raw artifact layout")
            relative = Path(*parts[parts.index("raw_snapshots"):])
            source, destination = child(previous, relative), child(output, relative)
            data = source.read_bytes()
            if sha(data) != expected:
                raise ValueError("Resume raw snapshot hash mismatch")
            if str(relative) in copied:
                if copied[str(relative)] != expected:
                    raise ValueError("Conflicting raw snapshot identities")
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as handle:
                handle.write(data)
            copied[str(relative)] = expected
    return {"manifest_sha256": expected_manifest_sha, "verified_copied_assets": copied}


def retry_delay(header, fallback=120):
    """Interpret HTTP Retry-After without retrying before the requested time."""
    if header is None:
        return fallback
    try:
        value = float(header)
        if math.isfinite(value) and value >= 0:
            return max(fallback, math.ceil(value))
    except (ValueError, TypeError):
        pass
    try:
        date = parsedate_to_datetime(header)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(fallback, math.ceil((date-datetime.now(timezone.utc)).total_seconds()))
    except (ValueError, TypeError, OverflowError):
        return fallback


class PacedFetch:
    """One global, bounded retry budget; cached data never generates requests."""

    def __init__(self, fetcher, interval=8, retry_budget=1, max_retry_wait=180, sleeper=time.sleep):
        if interval < 1 or retry_budget < 0 or max_retry_wait < 0:
            raise ValueError("Invalid network policy")
        self.fetcher, self.sleeper = fetcher, sleeper
        self.interval, self.retry_budget = interval, retry_budget
        self.max_retry_wait = max_retry_wait
        self.blocked, self.events = None, []

    def __call__(self, language, params, destination):
        destination = Path(destination)
        if destination.exists():
            return read(destination)
        if self.blocked:
            raise RuntimeError("global_transport_circuit_open: " + self.blocked)
        while True:
            self.sleeper(self.interval)
            try:
                result = self.fetcher(language, params, destination)
                self.events.append({"language": language, "file": destination.name, "status": "success"})
                return result
            except (urllib.error.URLError, TimeoutError) as exc:
                code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
                header = exc.headers.get("Retry-After") if code and exc.headers else None
                delay = retry_delay(header)
                retryable = code in (429, 502, 503, 504) or code is None
                retry = retryable and self.retry_budget > 0 and delay <= self.max_retry_wait
                self.events.append({"language": language, "file": destination.name, "status": "error",
                                    "http_status": code, "retry_after": header, "will_retry": retry,
                                    "wait_seconds": delay if retry else None, "error": str(exc)})
                if retry:
                    self.retry_budget -= 1
                    print(f"Transport pause: {delay}s; {exc}", flush=True)
                    self.sleeper(delay)
                    continue
                if retryable or code == 403:
                    self.blocked = str(exc)
                raise


def execute(root, plan_path, previous, output):
    from chunking_pilot import TokenMeter
    from dataset_pilot import fetch_asset
    from revision_coverage_sources import load_pair
    from tokenizers import Tokenizer
    from wikipedia_snapshot import fetch

    root, output = Path(root), Path(output)
    plan = read(plan_path)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "basic_validation_resume_v1", "status": "running",
                "plan_sha256": sha(Path(plan_path).read_bytes()), "protocol_version": "0.9",
                "metric_version": "0.2", "embedding_model_called": False, "retrieval_rerun": False,
                "human_gold": False, "formal_natural_ER": None, "formal_natural_UAF": None,
                "foundational_experiments_complete": False,
                "code_sha256": {p: sha((root/p).read_bytes()) for p in (
                    "scripts/basic_validation.py", "scripts/resume_basic_validation.py")}}
    try:
        # This verifies all historical input hashes before source recovery starts.
        run(root, plan_path, output / "audit")
        rows = read(output / "audit/source_audit.json")["rows"]
        manifest["resume"] = seed_cache(previous, plan["resume_manifest_sha256"], output)
        config = read(root / "configs/wikipedia_bilingual_001.json")
        fetch_asset(root, config["tokenizer"])
        meter = TokenMeter(Tokenizer.from_file(str(root / config["tokenizer"]["path"])))
        paced = PacedFetch(fetch, plan["network_interval_seconds"], plan["network_retry_budget"],
                           plan["network_max_retry_wait_seconds"])
        cases, records = [], []
        ordered = sorted(rows, key=lambda r: (r["cohort"] != "source_uncertain_diagnostic", r["document_id"]))
        for expected in ordered:
            did, language = expected["document_id"], expected["language"]
            record = {"document_id": did, "cohort": expected["cohort"], "language": language}
            if paced.blocked:
                record.update(status="not_attempted_transport_blocked", error=paced.blocked)
            else:
                try:
                    case = load_pair(expected, output / "raw_snapshots" / language, meter, 1024, fetcher=paced)
                    record["actual_source_sha256"] = case["source_sha256"]
                    cases.append(verify_case(case, expected, meter))
                    record.update(status="exact_canonical_body_restored", adjacent_versions_verified=True)
                except Exception as exc:
                    record.update(status="failed", error_type=type(exc).__name__, error=str(exc))
            records.append(record)
            print("RESTORE", did, record["status"], record.get("error", ""), flush=True)
        write(output / "restored_cases.json", {"cases": cases, "note": "Private artifact; do not commit original text."})
        recovery = {"expected_documents": len(rows), "restored_documents": len(cases), "rows": records,
                    "requests": paced.events, "source_quality_approved": False}
        write(output / "recovery.json", recovery)
        result = grid(root, cases, meter, plan, read(root/plan["experiment_report"]), output) if cases else {
            "status": "not_run", "documents": 0, "method_target_rows": 0, "baseline_mismatches": []}
        if cases:
            # Aggregate matching may hide unequal lengths on individual documents.
            indexed = {(r["document_id"], r["method"], r["target"]): r
                       for r in read(output / "grid_rows.json")}
            for combo in result["combinations"]:
                ratios = {}
                for did in combo["common_document_ids"]:
                    lengths = [indexed[did, method, target]["workload"]["new_chunk_tokens"]["p50"]
                               for method, target in combo["targets"].items()]
                    ratios[did] = max(lengths) / min(lengths)
                combo["per_document_length_ratios"] = ratios
                combo["per_document_length_matched_count"] = sum(
                    ratio <= plan["length_ratio_limit"] for ratio in ratios.values())
        write(output / "grid_summary.json", result)
        manifest.update(status="grid_completed" if len(cases) == len(rows) else "partial_recovery",
                        expected_documents=len(rows), restored_documents=len(cases),
                        method_target_rows=result["method_target_rows"],
                        baseline_mismatch_count=len(result["baseline_mismatches"]),
                        all_source_reservations_preserved=True)
        if result["baseline_mismatches"]:
            raise ValueError("Historical baseline compatibility failed; investigate before interpreting grid")
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): sha(p.read_bytes())
                                     for p in sorted(output.rglob("*")) if p.is_file() and p != output/"manifest.json"}
        write(output / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = execute(Path(__file__).resolve().parents[1], args.plan, args.resume_from, args.output)
    print(result["status"], result.get("restored_documents"), result.get("method_target_rows"))
