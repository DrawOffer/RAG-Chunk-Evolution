#!/usr/bin/env python3
"""Append validated refill question drafts without upgrading their review status."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import validate_questions
from revision_coverage import verify_run


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    sources = Path(plan["source_run"])
    verify_run(sources)
    if digest((sources / "manifest.json").read_bytes()) != plan["source_manifest_sha256"]:
        raise ValueError("Source manifest mismatch")

    artifacts = []
    questions = []
    for entry in plan["question_artifacts"]:
        path = Path(entry["path"])
        if digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError("Question artifact hash mismatch")
        payload = read_json(path)
        if payload.get("human_gold") is not False:
            raise ValueError("Question drafts cannot be upgraded to human gold")
        items = payload["questions"]
        artifacts.append({"path": str(path), "sha256": entry["sha256"], "questions": len(items)})
        questions.extend(items)
    if len({question["id"] for question in questions}) != len(questions):
        raise ValueError("Question artifacts overlap")

    cases = read_json(sources / "cases.json")
    validate_questions(questions, cases)
    if {question["document_id"] for question in questions} != {case["document_id"] for case in cases}:
        raise ValueError("Combined questions do not cover the complete source cohort")
    output = Path(plan["output"])
    if output.exists():
        raise ValueError("Freeze a new combined question artifact")
    write_json(output, {
        "schema": "phase7_combined_question_drafts_v1",
        "questions": questions,
        "source_manifest_sha256": plan["source_manifest_sha256"],
        "question_artifacts": artifacts,
        "source_method_results_used": False,
        "human_gold": False,
        "review_status": "refill_independent_ai_review_pending",
    })
    return {
        "documents": len(cases), "questions": len(questions),
        "version_labels": len(questions) * 2,
        "review_status": "refill_independent_ai_review_pending",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
