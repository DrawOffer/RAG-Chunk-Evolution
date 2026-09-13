#!/usr/bin/env python3
"""Append audited refill cases to a repaired source cohort without touching prior runs."""

from __future__ import annotations

import argparse
import copy
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from phase7_source_repair import reextract_case
from revision_coverage import verify_run
from tokenizers import Tokenizer


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    base = Path(plan["base_run"])
    candidate = Path(plan["candidate_run"])
    verify_run(base)
    candidate_manifest = verify_run(candidate)
    if digest((base / "manifest.json").read_bytes()) != plan["base_manifest_sha256"]:
        raise ValueError("Base manifest mismatch")
    if digest((candidate / "manifest.json").read_bytes()) != plan["candidate_manifest_sha256"]:
        raise ValueError("Candidate manifest mismatch")

    audit_path = Path(plan["source_audit"])
    if digest(audit_path.read_bytes()) != plan["source_audit_sha256"]:
        raise ValueError("Source audit mismatch")
    audit = read_json(audit_path)
    if audit.get("status") != "pass" or audit.get("method_results_used") is not False:
        raise ValueError("Source audit is not an eligible source-only review")
    decisions = {item["case_id"]: item for item in audit["items"]}
    selected_ids = read_json(candidate / "selected_ids.json")
    if set(decisions) != set(selected_ids):
        raise ValueError("Source audit does not cover the frozen candidate selection")

    tokenizer = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    tokenizer_path = Path(tokenizer["path"])
    if digest(tokenizer_path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))

    by_id = {case["id"]: case for case in read_json(candidate / "cases.json")}
    reextract_ids = set(plan["reextract_same_snapshots"])
    additions = []
    rejected = []
    for case_id in selected_ids:
        decision = decisions[case_id]
        verdict = decision["verdict"]
        original = by_id[case_id]
        if verdict == "revise" and case_id not in reextract_ids:
            raise ValueError(f"Unrepaired revise decision: {case_id}")
        case = reextract_case(original, meter) if case_id in reextract_ids else copy.deepcopy(original)
        reasons = []
        if verdict not in {"accept", "revise"}:
            reasons.append("source_review_" + verdict)
        if min(case["source_tokens"]) < plan["minimum_source_tokens"]:
            reasons.append("below_minimum_tokens_after_reextraction")
        if max(case["source_tokens"]) > plan["maximum_source_tokens"]:
            reasons.append("above_maximum_tokens_after_reextraction")
        case["ai_source_review"] = "accepted" if not reasons else verdict
        case["human_source_review"] = "pending"
        case["source_reaudit_reason_zh"] = decision["reason_zh"]
        case["source_reaudit_evidence_signals"] = decision["evidence_signals"]
        if reasons:
            rejected.append({
                "document_id": case["document_id"],
                "case_id": case_id,
                "verdict": verdict,
                "reasons": reasons,
                "source_sha256": case["source_sha256"],
            })
        else:
            additions.append(case)

    cases = read_json(base / "cases.json") + additions
    if len({case["document_id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate document after refill")
    output = Path(plan["output_directory"])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", cases)
    write_json(output / "selected_ids.json", [case["id"] for case in cases])
    write_json(output / "excluded.json", read_json(base / "excluded.json") + rejected)
    write_json(output / "curation.json", {
        "schema": "phase7_refill_repair_curation_v1",
        "base_documents": len(cases) - len(additions),
        "added_documents": len(additions),
        "selected_documents": len(cases),
        "refill_rejected_or_uncertain": len(rejected),
        "language_counts": dict(sorted(Counter(case["language"] for case in cases).items())),
        "size_band_counts": dict(sorted(Counter(case["size_band"] for case in cases).items())),
        "reextracted_documents": sorted(reextract_ids),
        "method_results_used": False,
        "human_review": False,
    })
    manifest = {
        "schema": "phase7_refill_repair_v1",
        "status": "success",
        "plan_sha256": digest(plan_path.read_bytes()),
        "base_manifest_sha256": digest((base / "manifest.json").read_bytes()),
        "candidate_manifest_sha256": digest((candidate / "manifest.json").read_bytes()),
        "source_audit_sha256": digest(audit_path.read_bytes()),
        "documents": len(cases),
        "added_documents": len(additions),
        "excluded_or_uncertain_refill_documents": len(rejected),
        "candidate_attempted_pairs": candidate_manifest["attempted_pairs"],
        "candidate_fetch_failures": candidate_manifest["failures"],
        "method_results_used_for_selection": False,
        "human_reviews_generated": 0,
        "code_sha256": {
            "scripts/phase7_refill_repair.py": digest(Path(__file__).read_bytes()),
            "scripts/phase7_source_repair.py": digest(Path("scripts/phase7_source_repair.py").read_bytes()),
            "scripts/simplewiki_pilot.py": digest(Path("scripts/simplewiki_pilot.py").read_bytes()),
        },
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
    run(args.plan)
