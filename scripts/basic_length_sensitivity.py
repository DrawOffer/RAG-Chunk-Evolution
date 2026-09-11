"""Run all predeclared lengths on a frozen source recheck, without qrels or models."""

import argparse
import itertools
import random
import statistics
from pathlib import Path

from basic_source_recheck import ROOT, read, sha, write

METHODS = ("fixed", "recursive", "steadlith_projected")


def interval(values, seed, repetitions=2000):
    if len(values) < 3:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(repetitions))
    return [means[int((repetitions-1)*.025)], means[int((repetitions-1)*.975)]]


def present_but_uncached(old_text, old_chunks, new_chunks):
    """Exact presence evidence only; not a one-to-one alignment or avoidable-cost oracle."""
    cached = {c["payload"] for c in old_chunks}
    unique, occurrences = {}, []
    for chunk in new_chunks:
        text = chunk["payload"]
        location = old_text.find(text)
        if text not in cached and location >= 0:
            unique.setdefault(text, chunk["input_tokens_with_special"])
            occurrences.append({"new_span": chunk["source_spans"][0],
                                "one_old_occurrence": [location, location+len(text)],
                                "payload_sha256": chunk["payload_sha256"]})
    return {"unique_input_tokens": sum(unique.values()), "occurrences": occurrences,
            "alignment_claim": False, "theoretically_avoidable_claim": False}


def measure(case, method, target, root=ROOT, meter=None):
    from chunking_pilot import TokenMeter, compare_payloads
    from core_metrics import SourceMass
    from length_calibration import settings_for, split_text
    from tokenizers import Tokenizer

    if meter is None:
        tokenizer = read(root / "configs/dataset_pilot_001.json")["tokenizer"]
        path = root / tokenizer["path"]
        if sha(path.read_bytes()) != tokenizer["sha256"]:
            raise ValueError("Tokenizer hash mismatch")
        meter = TokenMeter(Tokenizer.from_file(str(path)))
    config = settings_for(method, target)
    row = {"document_id": case["document_id"], "case_id": case["case_id"],
           "language": case["language"], "cohort": case["cohort"],
           "method": method, "target": target, "settings": config,
           "source_sha256": case["source_sha256"], "ER": None, "UAF": None,
           "formal_metrics_na_reason": "natural_alignment_not_independently_validated"}
    try:
        chunks = [split_text(case[f"{side}_text"], meter, method, config, root) for side in ("old", "new")]
        if any(c["content_tokens"] > 512 for group in chunks for c in group):
            raise ValueError("Common content ceiling exceeded")
        replay = split_text(case["old_text"], meter, method, config, root)
        if replay != chunks[0] or compare_payloads(chunks[0], replay)["miss_input_tokens_estimated"] != 0:
            raise ValueError("No-edit control failed")
        cost = compare_payloads(*chunks)
        if cost["full_new_input_tokens_estimated"] <= 0:
            raise ValueError("Empty new embedding input")
        row.update(status="success", workload=cost,
                   recompute_fraction=cost["miss_input_tokens_estimated"]/cost["full_new_input_tokens_estimated"],
                   chunk_lengths={side: [c["content_tokens"] for c in group]
                                  for side, group in zip(("old", "new"), chunks)},
                   no_op_miss_tokens=0,
                   exact_presence=present_but_uncached(case["old_text"], *chunks),
                   offset_diagnostics={side: SourceMass(case[f"{side}_text"], meter, side).reason
                                       for side in ("old", "new")})
    except Exception as exc:
        row.update(status="failed", error=f"{type(exc).__name__}: {exc}", no_op_miss_tokens=None)
    return row


def group_stats(rows):
    good = [r for r in rows if r["status"] == "success"]
    if not good:
        return {"documents": 0, "mean_recompute_fraction": None, "new_chunk_p50": None}
    return {"documents": len(good),
            "mean_recompute_fraction": statistics.mean(r["recompute_fraction"] for r in good),
            "new_chunk_p50": statistics.median(statistics.median(r["chunk_lengths"]["new"]) for r in good),
            "old_chunk_p50": statistics.median(statistics.median(r["chunk_lengths"]["old"]) for r in good),
            "miss_input_tokens": sum(r["workload"]["miss_input_tokens_estimated"] for r in good),
            "full_new_input_tokens": sum(r["workload"]["full_new_input_tokens_estimated"] for r in good)}


def comparison_summary(rows, plan, cohort, language):
    group = [r for r in rows if r["cohort"] == cohort and r["language"] == language]
    targets = plan["sensitivity"]["targets"]
    indexed = {(r["document_id"], r["method"], r["target"]): r for r in group}
    docs = sorted({r["document_id"] for r in group})
    # Fixed membership for the entire sweep; a failure is never treated as a zero.
    common = [did for did in docs if all(indexed.get((did, m, t), {}).get("status") == "success"
                                        for m in METHODS for t in targets)]
    per_setting = []
    for method in METHODS:
        for target in targets:
            selected = [indexed[did, method, target] for did in common]
            per_setting.append({"method": method, "target": target, **group_stats(selected)})
    lookup = {(r["method"], r["target"]): r for r in per_setting}
    triples = []
    for combination in itertools.product(targets, repeat=3):
        stats = [lookup[m, t] for m, t in zip(METHODS, combination)]
        lengths = [r["new_chunk_p50"] for r in stats]
        old_lengths = [r.get("old_chunk_p50") for r in stats]
        if not common or any(v is None or v <= 0 for v in lengths+old_lengths):
            continue
        ratio = max(lengths)/min(lengths)
        old_ratio = max(old_lengths)/min(old_lengths)
        triples.append({"targets": dict(zip(METHODS, combination)),
                        "new_length_ratio": ratio, "old_length_ratio": old_ratio,
                        "length_matched_both_versions": max(ratio, old_ratio) <= plan["sensitivity"]["length_ratio_gate"],
                        "mean_recompute_fraction": {m: r["mean_recompute_fraction"] for m, r in zip(METHODS, stats)},
                        "cdc_minus_recursive": stats[2]["mean_recompute_fraction"]-stats[1]["mean_recompute_fraction"],
                        "cdc_minus_fixed": stats[2]["mean_recompute_fraction"]-stats[0]["mean_recompute_fraction"]})
    matched = [r for r in triples if r["length_matched_both_versions"]]
    return {"cohort": cohort, "language": language, "attempted_document_ids": docs,
            "sweep_common_document_ids": common, "sweep_excluded_document_ids": sorted(set(docs)-set(common)),
            "per_setting": per_setting, "all_triples": triples, "matched_triples": len(matched),
            "matched_cdc_minus_recursive_range": [min(r["cdc_minus_recursive"] for r in matched),
                                                   max(r["cdc_minus_recursive"] for r in matched)] if matched else None,
            "interpretation": "Repeated configurations are sensitivity conditions, not independent samples or significance tests."}


def run(plan_path, sources, output):
    plan = read(plan_path)
    manifest = read(sources / "manifest.json")
    if manifest["plan_sha256"] != sha(plan_path.read_bytes()):
        raise ValueError("Source acquisition used another plan")
    for relative, expected in manifest["output_sha256"].items():
        if sha((sources / relative).read_bytes()) != expected:
            raise ValueError(f"Frozen source file changed: {relative}")
    for relative, expected in plan["input_sha256"].items():
        if sha((ROOT / relative).read_bytes()) != expected:
            raise ValueError(f"Frozen experiment dependency changed: {relative}")
    cases = read(sources / "sources.json")
    for case in cases:
        if [sha(case[f"{s}_text"]) for s in ("old", "new")] != case["source_sha256"]:
            raise ValueError("Canonical source hash mismatch")
    output.mkdir(parents=True, exist_ok=False)
    record = {"schema": "basic_length_sensitivity_run_v1", "status": "running",
              "plan_sha256": sha(plan_path.read_bytes()), "source_manifest_sha256": sha((sources/"manifest.json").read_bytes()),
              "code_sha256": sha(Path(__file__).read_bytes()), "model_called": False,
              "human_gold": False, "final_held_out_used": False}
    try:
        from chunking_pilot import TokenMeter
        from tokenizers import Tokenizer

        token_asset = read(ROOT / "configs/dataset_pilot_001.json")["tokenizer"]
        token_path = ROOT / token_asset["path"]
        if sha(token_path.read_bytes()) != token_asset["sha256"]:
            raise ValueError("Tokenizer hash mismatch")
        meter = TokenMeter(Tokenizer.from_file(str(token_path)))
        rows = []
        for case in cases:
            if not case["eligible_for_cost_diagnostic"]:
                continue
            for method in METHODS:
                for target in plan["sensitivity"]["targets"]:
                    row = measure(case, method, target, meter=meter)
                    rows.append(row)
                    write(output / "rows" / f"{case['document_id']}--{method}--{target}.json", row)
                    print(case["document_id"], method, target, row["status"], flush=True)
        groups = [comparison_summary(rows, plan, cohort, language)
                  for cohort, language in sorted({(c["cohort"], c["language"]) for c in cases})]
        frozen_targets = {"fixed": 304, "recursive": 400, "steadlith_projected": 352}
        baseline = []
        for cohort, language in sorted({(c["cohort"], c["language"]) for c in cases}):
            group = [r for r in rows if r["cohort"] == cohort and r["language"] == language
                     and r["target"] == frozen_targets[r["method"]]]
            docs = sorted({r["document_id"] for r in group})
            common = [did for did in docs if sum(r["document_id"] == did and r["status"] == "success" for r in group) == 3]
            stats = {m: group_stats([r for r in group if r["method"] == m and r["document_id"] in common]) for m in METHODS}
            paired = []
            lookup = {(r["document_id"], r["method"]): r for r in group}
            for reference in ("fixed", "recursive"):
                values = [lookup[did, "steadlith_projected"]["recompute_fraction"]
                          - lookup[did, reference]["recompute_fraction"] for did in common]
                paired.append({"contrast": "cdc_minus_"+reference,
                               "documents": len(values),
                               "mean": statistics.mean(values) if values else None,
                               "bootstrap_95_interval": interval(values, plan["sensitivity"]["bootstrap_seed"],
                                                                 plan["sensitivity"]["bootstrap_replicates"])})
            baseline.append({"cohort": cohort, "language": language, "common_document_ids": common,
                             "methods": stats, "paired_differences": paired})
        result = {"schema": "basic_length_sensitivity_result_v1", "groups": groups,
                  "frozen_parameter_baseline_on_new_rendering": baseline,
                  "source_documents_requested": plan["expected_documents"], "source_documents_fetched": len(cases),
                  "source_documents_eligible": sum(c["eligible_for_cost_diagnostic"] for c in cases),
                  "rows": len(rows), "successes": sum(r["status"] == "success" for r in rows),
                  "failures": sum(r["status"] == "failed" for r in rows),
                  "no_op_successes": sum(r.get("no_op_miss_tokens") == 0 for r in rows),
                  "retrieval": "not_run_no_rebound_labels", "formal_natural_ER_UAF": None,
                  "source_clearance": "original_concerns_preserved"}
        write(output / "summary.json", result)
        record["status"] = "completed" if rows else "blocked_no_eligible_sources"
    except BaseException as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        record["output_sha256"] = {str(p.relative_to(output)): sha(p.read_bytes())
                                   for p in sorted(output.rglob("*.json")) if p.name != "manifest.json"}
        write(output / "manifest.json", record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.plan, args.sources, args.output)
