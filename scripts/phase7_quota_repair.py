#!/usr/bin/env python3
"""Append independently reviewed frozen quota alternatives to a repaired source run."""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from phase7_source_repair import reextract_case
from revision_coverage import verify_run
from tokenizers import Tokenizer


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    base, candidates = Path(plan["base_run"]), Path(plan["candidate_run"])
    verify_run(base)
    verify_run(candidates)
    if digest((base / "manifest.json").read_bytes()) != plan["base_manifest_sha256"]:
        raise ValueError("Base manifest mismatch")
    if digest((candidates / "manifest.json").read_bytes()) != plan["candidate_manifest_sha256"]:
        raise ValueError("Candidate manifest mismatch")
    review = read_json(Path(plan["review"]))
    verdicts = {item["case_id"]: item["final_verdict"] for item in review["items"]}
    requested = plan["accept"] + plan["reextract_same_snapshots"]
    if any(verdicts.get(case_id) not in {"accept", "revise"} for case_id in requested):
        raise ValueError("Requested quota case lacks accepting review")

    tokenizer = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    tokenizer_path = Path(tokenizer["path"])
    if digest(tokenizer_path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))
    by_id = {case["id"]: case for case in read_json(candidates / "cases.json")}
    additions = []
    for case_id in requested:
        case = copy.deepcopy(by_id[case_id])
        if case_id in plan["reextract_same_snapshots"]:
            case = reextract_case(case, meter)
        if not plan["minimum_source_tokens"] <= min(case["source_tokens"]):
            raise ValueError("Quota case below token minimum")
        if max(case["source_tokens"]) > plan["maximum_source_tokens"]:
            raise ValueError("Quota case above token maximum")
        case["ai_source_review"] = "accepted"
        case["human_source_review"] = "pending"
        case["quota_review_provenance"] = str(plan["review"])
        additions.append(case)

    cases = read_json(base / "cases.json") + additions
    if len({case["document_id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate document after quota repair")
    rejected = []
    for item in review["items"]:
        if item["case_id"] in requested:
            continue
        case = by_id[item["case_id"]]
        rejected.append({
            "document_id": case["document_id"],
            "case_id": case["id"],
            "verdict": item["final_verdict"],
            "reasons": ["quota_review_" + item["final_verdict"]],
            "source_sha256": case["source_sha256"],
        })

    output = Path(plan["output_directory"])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", cases)
    write_json(output / "selected_ids.json", [case["id"] for case in cases])
    write_json(output / "excluded.json", read_json(base / "excluded.json") + rejected)
    write_json(output / "curation.json", {
        "schema": "phase7_quota_repair_curation_v1",
        "base_documents": len(cases) - len(additions),
        "added_documents": len(additions),
        "selected_documents": len(cases),
        "quota_rejected_or_uncertain": len(rejected),
        "method_results_used": False,
        "human_review": False,
    })
    manifest = {
        "schema": "phase7_quota_repair_v1",
        "status": "success",
        "plan_sha256": digest(plan_path.read_bytes()),
        "base_manifest_sha256": digest((base / "manifest.json").read_bytes()),
        "candidate_manifest_sha256": digest((candidates / "manifest.json").read_bytes()),
        "review_sha256": digest(Path(plan["review"]).read_bytes()),
        "code_sha256": {
            "scripts/phase7_quota_repair.py": digest(Path(__file__).read_bytes()),
            "scripts/phase7_source_repair.py": digest(Path("scripts/phase7_source_repair.py").read_bytes()),
            "scripts/simplewiki_pilot.py": digest(Path("scripts/simplewiki_pilot.py").read_bytes()),
        },
        "documents": len(cases),
        "added_documents": len(additions),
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
    run(args.plan)
