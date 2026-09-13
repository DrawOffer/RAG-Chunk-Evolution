#!/usr/bin/env python3
"""Create a new curated run after a later independent source-scope audit."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    base = Path(plan["base_run"])
    verify_run(base)
    if digest((base / "manifest.json").read_bytes()) != plan["base_manifest_sha256"]:
        raise ValueError("Base manifest mismatch")
    audit = Path(plan["question_audit"])
    if digest(audit.read_bytes()) != plan["question_audit_sha256"]:
        raise ValueError("Question audit mismatch")
    flagged = set(read_json(audit)["source_scope_documents_needing_review"])
    decisions = {item["document_id"]: item for item in plan["decisions"]}
    if set(decisions) != flagged:
        raise ValueError("Prune decisions must cover the flagged document set exactly")

    retained = []
    removed = []
    for case in read_json(base / "cases.json"):
        decision = decisions.get(case["document_id"])
        if decision is None:
            retained.append(case)
            continue
        removed.append({
            "document_id": case["document_id"],
            "case_id": case["id"],
            "verdict": decision["verdict"],
            "reasons": ["later_independent_source_scope_" + decision["verdict"]],
            "reason_zh": decision["reason_zh"],
            "source_sha256": case["source_sha256"],
        })

    output = Path(plan["output_directory"])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", retained)
    write_json(output / "selected_ids.json", [case["id"] for case in retained])
    write_json(output / "excluded.json", read_json(base / "excluded.json") + removed)
    write_json(output / "curation.json", {
        "schema": "phase7_curated_prune_v1",
        "base_documents": len(retained) + len(removed),
        "removed_documents": len(removed),
        "selected_documents": len(retained),
        "language_counts": dict(sorted(Counter(c["language"] for c in retained).items())),
        "size_band_counts": dict(sorted(Counter(c["size_band"] for c in retained).items())),
        "method_results_used": False,
        "human_review": False,
    })
    manifest = {
        "schema": "phase7_curated_prune_v1",
        "status": "success",
        "plan_sha256": digest(plan_path.read_bytes()),
        "base_manifest_sha256": digest((base / "manifest.json").read_bytes()),
        "question_audit_sha256": digest(audit.read_bytes()),
        "documents": len(retained),
        "removed_documents": len(removed),
        "method_results_used_for_selection": False,
        "human_reviews_generated": 0,
        "output_sha256": {
            path.name: digest(path.read_bytes()) for path in sorted(output.glob("*.json"))
        },
    }
    write_json(output / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
