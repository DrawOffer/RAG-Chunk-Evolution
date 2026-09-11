"""Audit committed evidence; optionally restore exact inputs and run a frozen length grid.

This is a development diagnostic, not source approval, alignment validation, or a
retrieval experiment. Historical files are read-only and output directories are new.
"""

import argparse
import hashlib
import itertools
import json
import math
import random
import statistics
import time
import urllib.error
from collections import Counter
from pathlib import Path

METHODS = ("fixed", "recursive", "steadlith_projected")


def sha(data):
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


def unique(rows, key):
    indexed = {}
    for row in rows:
        identity = key(row)
        if identity in indexed:
            raise ValueError(f"Duplicate identity: {identity}")
        indexed[identity] = row
    return indexed


def number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Invalid numeric {name}")
    return value


def recompute(row):
    work = row["workload"]
    full = number(work["full_new_input_tokens_estimated"], "full input")
    miss = number(work["miss_input_tokens_estimated"], "miss input")
    if full <= 0 or miss < 0 or miss > full:
        raise ValueError("Invalid full-rebuild-relative workload")
    return miss / full


def paired(values, plan):
    n = len(values)
    if not n:
        return {"documents": 0, "mean_pp": None, "ci95_pp": None, "loo_range_pp": None}
    mean = statistics.mean(values)
    interval = None
    if n >= plan["minimum_ci_documents"]:
        rng = random.Random(plan["seed"])
        draws = sorted(statistics.mean(rng.choices(values, k=n))
                       for _ in range(plan["bootstrap_resamples"]))
        # Match the project's linear-interpolated percentile convention.
        def percentile(q):
            position = (len(draws) - 1) * q
            low = int(position)
            return draws[low] + (draws[min(low + 1, len(draws)-1)] - draws[low]) * (position-low)
        interval = [percentile(.025) * 100, percentile(.975) * 100]
    leave_one_out = [(sum(values)-value)/(n-1)*100 for value in values] if n > 1 else []
    return {"documents": n, "mean_pp": mean * 100, "ci95_pp": interval,
            "loo_range_pp": [min(leave_one_out), max(leave_one_out)] if leave_one_out else None}


def source_audit(source, workflow, curation, experiment):
    features = unique(source["source_features"], lambda r: r["document_id"])
    provenance = unique(source["provenance"], lambda r: r["document_id"])
    if set(features) != set(provenance):
        raise ValueError("Source feature/provenance identities differ")
    curated = {Path(r["source_file"]).stem for r in curation["cases"]}
    if len(curated) != len(curation["cases"]):
        raise ValueError("Duplicate curated case")
    if curated != {r["case_id"] for r in features.values()}:
        raise ValueError("Curated cases and source report differ")
    excluded = {r["case_id"] for r in curation["excluded_cases"]}
    if curated & excluded:
        raise ValueError("Excluded revision pair entered the current cohort")
    rows, seen = [], set()
    for cohort, group in workflow["cohorts"].items():
        ids = group["document_ids"]
        if len(ids) != len(set(ids)) or seen & set(ids):
            raise ValueError("Duplicate or overlapping source cohorts")
        if set(ids) != set(experiment["cohorts"][cohort]["full_document_ids"]):
            raise ValueError("Frozen workflow and experimental cohort differ")
        for did in ids:
            f, p = features[did], provenance[did]
            if f["case_id"] != p["case_id"] or f["source_urls"] != p["source_urls"]:
                raise ValueError("Revision identity or URL differs between records")
            wiki, page, old, new = f["case_id"].split("-")
            if f"{wiki}-{page}" != did or wiki != f["language"] + "wiki" or old == new:
                raise ValueError("Invalid pinned version identity")
            reserved = p["drafter_source_verdict"] != "accept" or p["source_disagreement"]
            if cohort == "primary_ai_consistent" and reserved:
                raise ValueError("Source reservation was silently promoted to primary")
            if len(p["source_sha256"]) != 2 or any(len(h) != 64 for h in p["source_sha256"]):
                raise ValueError("Missing source byte identities")
            rows.append({**f, "cohort": cohort, "wiki": wiki, "page_id": int(page),
                         "old_revision": int(old), "new_revision": int(new),
                         "source_sha256": p["source_sha256"],
                         "drafter_source_verdict": p["drafter_source_verdict"],
                         "source_disagreement": p["source_disagreement"],
                         "disposition": "retained_primary" if cohort == "primary_ai_consistent"
                         else "retained_uncertain_not_promoted"})
        seen.update(ids)
    if seen != set(features):
        raise ValueError("Frozen cohort omits source documents")
    counts = Counter((r["cohort"], r["language"], r["size_band"]) for r in rows)
    return {"status": "committed_metadata_consistent_not_source_approved", "documents": len(rows),
            "rows": rows, "coverage": [{"cohort": c, "language": lang, "size_band": band,
                                        "documents": n} for (c, lang, band), n in sorted(counts.items())],
            "raw_source_quality_verified": False, "human_gold": False,
            "new_source_approvals": 0, "excluded_pairs_checked": len(excluded)}


def length_audit(experiment, plan):
    output = []
    for cohort, group in experiment["cohorts"].items():
        indexed = unique(group["per_document"], lambda r: (r["document_id"], r["method"]))
        expected = {(did, method) for did in group["full_document_ids"] for method in METHODS}
        if set(indexed) != expected:
            raise ValueError("Missing/unexpected document-method records")
        for language in sorted(group["language_counts"]):
            ids = sorted({did for (did, _), row in indexed.items() if row["language"] == language})
            good = [did for did in ids if all(indexed[did, m]["status"] == "success" for m in METHODS)]
            ratios = {}
            for did in good:
                lengths = [number(indexed[did, m]["workload"]["new_chunk_tokens"]["p50"],
                                  "chunk median") for m in METHODS]
                if min(lengths) <= 0:
                    raise ValueError("Nonpositive chunk median")
                ratios[did] = max(lengths)/min(lengths)
            matched = [did for did in good if ratios[did] <= plan["length_ratio_limit"]]
            comparisons = []
            for subset_name, members in (("all_common", good), ("length_matched_posthoc", matched)):
                for baseline in ("fixed", "recursive"):
                    values = [recompute(indexed[did, "steadlith_projected"])
                              - recompute(indexed[did, baseline]) for did in members]
                    comparisons.append({"subset": subset_name, "comparison": f"CDC minus {baseline}",
                                        "document_ids": members, **paired(values, plan)})
            output.append({"cohort": cohort, "language": language, "full_documents": len(ids),
                           "common_documents": len(good), "length_matched_documents": len(matched),
                           "failed_document_ids": sorted(set(ids)-set(good)),
                           "document_length_ratios": ratios, "comparisons": comparisons})
    return {"status": "retrospective_diagnostic_not_new_chunking",
            "selection_warning": "Length matching selects articles after prior results; it is not a causal control.",
            "groups": output}


def verify_case(case, expected, meter):
    for key in ("document_id", "old_revision", "new_revision"):
        if case[key] != expected[key]:
            raise ValueError(f"Restored {key} differs")
    texts = [case[f"{side}_text"] for side in ("old", "new")]
    hashes = [sha(t) for t in texts]
    if hashes != expected["source_sha256"]:
        raise ValueError("canonical_body_hash_mismatch; new rendering not substituted")
    if [meter.count(t) for t in texts] != expected["source_tokens"]:
        raise ValueError("restored_token_count_mismatch")
    return {**case, "cohort": expected["cohort"], "language": expected["language"],
            "size_band": expected["size_band"], "title": expected["title"]}


def restore(root, rows, output, plan):
    from chunking_pilot import TokenMeter
    from dataset_pilot import fetch_asset
    from revision_coverage_sources import load_pair
    from tokenizers import Tokenizer
    from wikipedia_snapshot import fetch

    config = read(root / "configs/wikipedia_bilingual_001.json")
    fetch_asset(root, config["tokenizer"])
    meter = TokenMeter(Tokenizer.from_file(str(root / config["tokenizer"]["path"])))
    records, cases, blocked = [], [], {}
    raw = output / "raw_snapshots"

    def bounded_fetch(language, params, destination):
        if language in blocked:
            raise RuntimeError("transport_circuit_open: " + blocked[language])
        time.sleep(plan["network_interval_seconds"])
        try:
            return fetch(language, params, destination)
        except (urllib.error.URLError, TimeoutError) as exc:
            if not isinstance(exc, urllib.error.HTTPError) or exc.code in (403, 429, 502, 503, 504):
                blocked[language] = str(exc)
            raise

    # Probe reserved Chinese cases first; the frozen article membership never changes.
    ordered = sorted(rows, key=lambda r: (r["cohort"] != "source_uncertain_diagnostic", r["document_id"]))
    for expected in ordered:
        did, language = expected["document_id"], expected["language"]
        row = {"document_id": did, "cohort": expected["cohort"], "language": language,
               "expected_source_sha256": expected["source_sha256"]}
        if language in blocked:
            row.update(status="not_attempted_transport_blocked", error=blocked[language])
        else:
            try:
                case = load_pair(expected, raw / language, meter, 1024, fetcher=bounded_fetch)
                row["actual_source_sha256"] = case["source_sha256"]
                case = verify_case(case, expected, meter)
                cases.append(case)
                row.update(status="exact_canonical_body_restored", adjacent_versions_verified=True)
            except Exception as exc:
                row.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        records.append(row)
        print("RESTORE", did, row["status"], row.get("error", ""), flush=True)
    write(output / "restored_cases.json", {"note": "Local input; do not commit original texts.", "cases": cases})
    return cases, meter, {"attempted": True, "restored_documents": len(cases),
                          "expected_documents": len(rows), "rows": records,
                          "source_approval": False, "original_raw_snapshot_replay": False}


def grid(root, cases, meter, plan, historical, output):
    from chunking_pilot import compare_payloads
    from dataset_pilot import fetch_asset
    from length_calibration import settings_for, split_text

    for asset in read(root / "manifests/steadlith_runtime_001.json")["assets"]:
        fetch_asset(root, asset)
    rows = []
    hist = {r["document_id"]: {} for c in historical["cohorts"].values() for r in c["per_document"]}
    for c in historical["cohorts"].values():
        for r in c["per_document"]:
            hist[r["document_id"]][r["method"]] = r
    baseline_targets = {"fixed": 304, "recursive": 400, "steadlith_projected": 352}
    for case in cases:
        for method in METHODS:
            for target in plan["targets"]:
                settings = settings_for(method, target)
                row = {k: case[k] for k in ("document_id", "cohort", "language", "size_band")}
                row.update(method=method, target=target, settings=settings, ER=None, UAF=None)
                try:
                    old = split_text(case["old_text"], meter, method, settings, root)
                    new = split_text(case["new_text"], meter, method, settings, root)
                    again = split_text(case["old_text"], meter, method, settings, root)
                    if old != again or compare_payloads(old, again)["miss_input_tokens_estimated"] != 0:
                        raise ValueError("No-op determinism or zero-recompute contract failed")
                    row.update(status="success", workload=compare_payloads(old, new), no_op_zero=True,
                               old_chunk_p50=statistics.median(c["content_tokens"] for c in old))
                except Exception as exc:
                    row.update(status="failed", error_type=type(exc).__name__, error=str(exc))
                if target == baseline_targets[method]:
                    previous = hist[case["document_id"]][method]
                    same = row["status"] == previous["status"]
                    if same and row["status"] == "success":
                        same = row["workload"] == previous["workload"]
                    row["historical_baseline_compatible"] = same
                rows.append(row)
                print("GRID", case["document_id"], method, target, row["status"], flush=True)
    write(output / "grid_rows.json", rows)
    summaries = []
    indexed = unique(rows, lambda r: (r["document_id"], r["method"], r["target"]))
    for cohort, language in sorted({(r["cohort"], r["language"]) for r in rows}):
        ids = sorted({r["document_id"] for r in rows if (r["cohort"], r["language"]) == (cohort, language)})
        for targets in itertools.product(plan["targets"], repeat=len(METHODS)):
            good = [did for did in ids if all(indexed[did, m, t]["status"] == "success"
                                             for m, t in zip(METHODS, targets))]
            medians = {m: statistics.median(indexed[did, m, t]["workload"]["new_chunk_tokens"]["p50"]
                                           for did in good) if good else None
                       for m, t in zip(METHODS, targets)}
            ratio = max(medians.values())/min(medians.values()) if good else None
            summaries.append({"cohort": cohort, "language": language,
                              "targets": dict(zip(METHODS, targets)), "restored_documents": len(ids),
                              "common_documents": len(good), "common_document_ids": good,
                              "new_document_balanced_chunk_p50": medians, "length_ratio": ratio,
                              "length_gate_passed": ratio is not None and ratio <= plan["length_ratio_limit"],
                              "mean_recompute": {m: statistics.mean(recompute(indexed[did, m, t]) for did in good)
                                                 if good else None for m, t in zip(METHODS, targets)}})
    return {"status": "completed_on_restored_inputs", "documents": len(cases), "method_target_rows": len(rows),
            "successful_rows": sum(r["status"] == "success" for r in rows),
            "no_op_checks_passed": sum(r.get("no_op_zero", False) for r in rows),
            "baseline_mismatches": [r for r in rows if r.get("historical_baseline_compatible") is False],
            "combinations": summaries, "selected_best_configuration": None, "retrieval_rerun": False}


def run(root, plan_path, output, recover_sources=False):
    root, plan_path, output = Path(root), Path(plan_path), Path(output)
    plan = read(plan_path)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "basic_validation_run_v1", "status": "running", "plan_sha256": sha(plan_path.read_bytes()),
                "code_sha256": {p: sha((root/p).read_bytes()) for p in (
                    "scripts/basic_validation.py", "scripts/chunking_pilot.py",
                    "scripts/length_calibration.py", "scripts/steadlith_adapter.py",
                    "scripts/revision_coverage_sources.py", "scripts/simplewiki_pilot.py",
                    "scripts/wikipedia_snapshot.py", "scripts/dataset_pilot.py")},
                "protocol_version": plan["protocol_version"], "metric_version": plan["metric_version"],
                "base_commit": plan["base_commit"], "model_called": False, "human_gold": False,
                "formal_natural_ER": None, "formal_natural_UAF": None, "final_held_out_used": False}
    try:
        for path, expected in plan["input_sha256"].items():
            if sha((root/path).read_bytes()) != expected:
                raise ValueError(f"Frozen input hash mismatch: {path}")
        write(output/"plan.json", plan)
        experiment = read(root/plan["experiment_report"])
        audit = source_audit(read(root/plan["source_report"]), read(root/plan["workflow"]),
                             read(root/plan["curation"]), experiment)
        write(output/"source_audit.json", audit)
        write(output/"length_audit.json", length_audit(experiment, plan))
        recovery = {"attempted": False, "restored_documents": 0,
                    "reason": "Raw frozen source inputs are not tracked in Git"}
        grid_result = {"status": "not_run", "reason": "Exact frozen source inputs required"}
        if recover_sources:
            cases, meter, recovery = restore(root, audit["rows"], output, plan)
            write(output/"recovery.json", recovery)
            if cases:
                grid_result = grid(root, cases, meter, plan, experiment, output)
        else:
            write(output/"recovery.json", recovery)
        write(output/"grid_summary.json", grid_result)
        manifest.update(status="checks_completed", source_documents=audit["documents"],
                        natural_grid_status=grid_result["status"],
                        foundational_experiments_complete=False,
                        completion_limits=["Source reservations not independently resolved",
                                           "Natural alignment metrics remain NA",
                                           "New grid retrieval quality not evaluated"])
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: sha(p.read_bytes()) for p in output.glob("*.json")
                                     if p.name != "manifest.json"}
        write(output/"manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--recover-sources", action="store_true")
    args = parser.parse_args()
    result = run(Path(__file__).resolve().parents[1], args.plan, args.output, args.recover_sources)
    print(json.dumps(result, ensure_ascii=False, indent=2))
