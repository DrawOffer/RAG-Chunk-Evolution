"""Summarize every frozen grid condition on a constant cross-configuration pool.

Applicability failures are retained separately. No configuration is selected by
its workload, and no ranking statement is a confirmatory statistical result.
"""

import argparse
import itertools
import statistics
from collections import Counter
from pathlib import Path

from basic_validation import METHODS, read, recompute, sha, unique, write


def summarize(rows, targets, ratio_limit=1.15):
    indexed = unique(rows, lambda r: (r["document_id"], r["method"], r["target"]))
    by_document = {}
    for row in rows:
        did = row["document_id"]
        group = row["cohort"], row["language"]
        if did in by_document and by_document[did] != group:
            raise ValueError("Document changes source cohort/language across configurations")
        by_document[did] = group
    expected = {(did, method, target) for did in by_document for method in METHODS for target in targets}
    if set(indexed) != expected:
        raise ValueError("Missing or unexpected grid conditions")
    if any(r["status"] not in {"success", "failed"} for r in rows):
        raise ValueError("Unknown method outcome")
    groups = []
    for cohort, language in sorted(set(by_document.values())):
        ids = sorted(did for did, group in by_document.items() if group == (cohort, language))
        common = [did for did in ids if all(indexed[did, m, t]["status"] == "success"
                                            for m in METHODS for t in targets)]
        failures = [{"document_id": did, "method": m, "target": t,
                     "error": indexed[did, m, t].get("error", "")}
                    for did in ids for m in METHODS for t in targets if indexed[did, m, t]["status"] == "failed"]
        conditions = []
        for choice in itertools.product(targets, repeat=len(METHODS)):
            selected = dict(zip(METHODS, choice))
            variable_ids = [did for did in ids if all(indexed[did, m, t]["status"] == "success"
                                                     for m, t in selected.items())]
            condition = {"targets": selected, "available_documents": len(variable_ids),
                         "constant_pool_documents": len(common)}
            if common:
                per_document_ratios = {}
                means = {m: statistics.mean(recompute(indexed[did, m, t]) for did in common)
                         for m, t in selected.items()}
                medians = {m: statistics.median(indexed[did, m, t]["workload"]["new_chunk_tokens"]["p50"]
                                               for did in common) for m, t in selected.items()}
                for did in common:
                    sizes = [indexed[did, m, t]["workload"]["new_chunk_tokens"]["p50"] for m, t in selected.items()]
                    if min(sizes) <= 0:
                        raise ValueError("Invalid actual chunk size")
                    per_document_ratios[did] = max(sizes)/min(sizes)
                ratio = max(medians.values())/min(medians.values())
                condition.update(mean_recompute=means, document_balanced_chunk_p50=medians,
                                 aggregate_length_ratio=ratio, aggregate_length_pass=ratio <= ratio_limit,
                                 max_document_length_ratio=max(per_document_ratios.values()),
                                 matched_documents=sum(v <= ratio_limit for v in per_document_ratios.values()),
                                 all_documents_length_pass=all(v <= ratio_limit for v in per_document_ratios.values()),
                                 CDC_minus_fixed_pp=100*(means["steadlith_projected"]-means["fixed"]),
                                 CDC_minus_recursive_pp=100*(means["steadlith_projected"]-means["recursive"]))
            conditions.append(condition)
        ranges = []
        for name, subset in (("all_conditions", conditions),
                             ("aggregate_length_pass", [c for c in conditions if c.get("aggregate_length_pass")]),
                             ("all_documents_length_pass", [c for c in conditions if c.get("all_documents_length_pass")])):
            scored = [c for c in subset if "mean_recompute" in c]
            ranges.append({"condition_filter": name, "conditions": len(scored),
                           "CDC_minus_fixed_range_pp": [min(c["CDC_minus_fixed_pp"] for c in scored),
                                                        max(c["CDC_minus_fixed_pp"] for c in scored)] if scored else None,
                           "CDC_minus_recursive_range_pp": [min(c["CDC_minus_recursive_pp"] for c in scored),
                                                            max(c["CDC_minus_recursive_pp"] for c in scored)] if scored else None})
        groups.append({"cohort": cohort, "language": language, "recovered_documents": len(ids),
                       "constant_pool_document_ids": common, "constant_pool_documents": len(common),
                       "excluded_from_constant_pool": sorted(set(ids)-set(common)),
                       "applicability_failures": failures, "ranges": ranges, "conditions": conditions})
    return {"schema": "constant_pool_grid_summary_v1", "parameter_targets": targets,
            "length_ratio_limit": ratio_limit, "group_count": len(groups),
            "method_rows": len(rows), "status_counts": dict(Counter(r["status"] for r in rows)),
            "selected_configuration": None, "retrieval_rerun": False, "formal_natural_UAF": None,
            "interpretation": "Exploratory conditional workload sensitivity; applicability exclusions and per-document length mismatch remain limitations.",
            "groups": groups}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    result = summarize(read(args.rows), plan["targets"], plan["length_ratio_limit"])
    result["input_sha256"] = {"grid_rows": sha(args.rows.read_bytes()), "plan": sha(args.plan.read_bytes())}
    write(args.output, result)
