#!/usr/bin/env python3
"""Merge still-bound questions with newly frozen questions after source repair."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run
from supplement_review import validate_questions


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    source = Path(plan["source_run"])
    verify_run(source)
    if digest((source / "manifest.json").read_bytes()) != plan["source_manifest_sha256"]:
        raise ValueError("Source manifest mismatch")
    cases = read_json(source / "cases.json")
    by_id = {case["id"]: case for case in cases}

    prior_path = Path(plan["prior_questions"])
    new_path = Path(plan["new_questions"])
    if digest(prior_path.read_bytes()) != plan["prior_questions_sha256"]:
        raise ValueError("Prior question artifact mismatch")
    if digest(new_path.read_bytes()) != plan["new_questions_sha256"]:
        raise ValueError("New question artifact mismatch")
    prior = read_json(prior_path)["questions"]
    new = read_json(new_path)["questions"]
    replace_documents = set(plan.get("replace_document_ids", []))

    preserved = [
        question for question in prior
        if question["case_id"] in by_id
        and question["document_id"] not in replace_documents
        and question["source_sha256"] == by_id[question["case_id"]]["source_sha256"]
    ]
    preserved_docs = {question["document_id"] for question in preserved}
    new_docs = {question["document_id"] for question in new}
    if new_docs != replace_documents:
        raise ValueError("New question documents must match replace_document_ids exactly")
    if preserved_docs & new_docs:
        raise ValueError("New questions overlap preserved questions")
    questions = preserved + new
    counts = Counter(question["document_id"] for question in questions)
    if set(counts) != {case["document_id"] for case in cases} or set(counts.values()) != {2}:
        raise ValueError("Every selected source must have exactly two questions")
    if len({question["id"] for question in questions}) != len(questions):
        raise ValueError("Duplicate question IDs")
    validate_questions(questions, cases)

    output = Path(plan["output"])
    write_json(output, {
        "schema": "supplement_question_drafts_v2",
        "questions": questions,
        "source_method_results_used": False,
        "human_gold": False,
        "repair_provenance": {
            "source_manifest_sha256": plan["source_manifest_sha256"],
            "prior_questions": str(prior_path),
            "prior_questions_sha256": plan["prior_questions_sha256"],
            "preserved_questions": len(preserved),
            "new_questions": str(new_path),
            "new_questions_sha256": plan["new_questions_sha256"],
            "redrafted_questions": len(new),
        },
    })
    return {
        "documents": len(cases),
        "questions": len(questions),
        "preserved": len(preserved),
        "redrafted": len(new),
        "output_sha256": digest(output.read_bytes()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
