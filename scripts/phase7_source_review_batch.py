#!/usr/bin/env python3
"""Materialize a traceable source-only review batch from explicit decisions."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import read_json, write_json
from phase7_source_reaudit import CHECK_NAMES
from revision_coverage import verify_run


def run(source_run: Path, decisions_path: Path, output: Path) -> dict:
    verify_run(source_run)
    selected_ids = read_json(source_run / "selected_ids.json")
    cases = {case["id"]: case for case in read_json(source_run / "cases.json")}
    plan = read_json(decisions_path)
    decisions = plan["decisions"]
    decision_ids = [item["case_id"] for item in decisions]
    if decision_ids != selected_ids:
        raise ValueError("Decision order or coverage does not match selected_ids.json")

    items = []
    for decision in decisions:
        case = cases[decision["case_id"]]
        statuses = decision.get("check_statuses", {})
        checks = {
            name: {
                "status": statuses.get(name, "pass"),
                "reason_zh": decision["reason_zh"],
            }
            for name in CHECK_NAMES
        }
        items.append({
            "document_id": case["document_id"],
            "case_id": case["id"],
            "verdict": decision["verdict"],
            "reason_zh": decision["reason_zh"],
            "checks": checks,
            "evidence_signals": decision["evidence_signals"],
            "repair_action": decision["repair_action"],
        })

    payload = {
        "schema": "source_reaudit_batch_v1",
        "batch": plan["batch"],
        "reviewer_model_actual": plan["reviewer_model_actual"],
        "method_results_used": False,
        "human_review": False,
        "items": items,
    }
    output.parent.mkdir(parents=True, exist_ok=False)
    write_json(output, payload)
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.sources, args.decisions, args.output)
