#!/usr/bin/env python3
"""Freeze a phase-7 experiment workflow directly from a validated delivery."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run


def run(source: Path, output: Path) -> dict:
    manifest = verify_run(source)
    summary = read_json(source / "summary.json")
    cohorts = read_json(source / "cohorts.json")["cohorts"]
    if summary["documents"] != sum(item["documents"] for item in cohorts.values()):
        raise ValueError("Delivery cohort counts do not cover the source")
    if output.exists():
        raise ValueError("Workflow output exists; use a new number")
    workflow = {
        "schema": "research_workflow_v1",
        "date": "2026-09-12",
        "stage": "phase7_ai_reviewed_input_frozen",
        "protocol_version": "0.9",
        "metric_version": "0.2",
        "manual_annotation_required": False,
        "manual_review_optional": True,
        "human_gold": False,
        "new_method_runs": 0,
        "label_provenance": "ai_reviewed_not_human_gold",
        "source_manifest_sha256": digest((source / "manifest.json").read_bytes()),
        "source_run": str(source),
        "source_selection_rule": (
            "Before method results: source-only curation plus independent question review. "
            "All source disagreements remain in a separate diagnostic cohort."
        ),
        "cohorts": cohorts,
        "retrieval_claim_scope": "exploratory_evidence_coverage_against_ai_labels",
        "unanswerable_scoring": "NA; excluded from evidence recall denominator",
        "natural_alignment_metrics": "remain_NA_until_independently_validated",
        "questions_frozen_without_method_feedback": True,
        "method_parameters": "retain frozen calibration; no retuning",
        "delivery_status": summary["status"],
        "delivery_plan_sha256": manifest["plan_sha256"],
    }
    write_json(output, workflow)
    return {
        "documents": summary["documents"],
        "questions": summary["questions"],
        "sha256": digest(output.read_bytes()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.source, args.output))
