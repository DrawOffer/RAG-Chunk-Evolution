#!/usr/bin/env python3
"""Validate a repaired question set against all independent review artifacts."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run
from supplement_review import validate_ai_reviews, validate_questions


def load_review_items(entries: list, expected: set[str]) -> tuple[list[dict], list[dict]]:
    """Load only the document-scoped reviews named by the immutable audit plan."""
    review_items = []
    provenance = []
    for entry in entries:
        path_text = entry if isinstance(entry, str) else entry["path"]
        path = Path(path_text)
        payload = read_json(path)
        included = set(entry.get("include_document_ids", [])) if isinstance(entry, dict) else set()
        excluded = set(entry.get("exclude_document_ids", [])) if isinstance(entry, dict) else set()
        scope_questions = entry.get("include_document_ids_from_questions") if isinstance(entry, dict) else None
        if scope_questions:
            scope_path = Path(scope_questions)
            scope_ids = {
                item["document_id"] for item in read_json(scope_path)["questions"]
            }
            included = included & scope_ids if included else scope_ids
        selected = []
        for item in payload["items"]:
            document_id = item["question_id"].split(":", 1)[0]
            if item["question_id"] not in expected or document_id in excluded:
                continue
            if included and document_id not in included:
                continue
            selected.append(item)
        review_items.extend(selected)
        provenance.append({
            "path": path_text,
            "sha256": digest(path.read_bytes()),
            "document_scope_questions": scope_questions,
            "document_scope_sha256": (
                digest(Path(scope_questions).read_bytes()) if scope_questions else None
            ),
            "selected_questions": len(selected),
            "reviewer_model": payload.get(
                "reviewer_model_actual",
                payload.get("reviewer_model_requested", payload.get("reviewer")),
            ),
        })
    return review_items, provenance


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    sources = Path(plan["source_run"])
    verify_run(sources)
    if digest((sources / "manifest.json").read_bytes()) != plan["source_manifest_sha256"]:
        raise ValueError("Source manifest mismatch")
    question_path = Path(plan["questions"])
    if digest(question_path.read_bytes()) != plan["questions_sha256"]:
        raise ValueError("Question artifact mismatch")
    cases = read_json(sources / "cases.json")
    questions = read_json(question_path)["questions"]
    validate_questions(questions, cases)
    expected = {question["id"] for question in questions}

    review_items, provenance = load_review_items(plan["review_files"], expected)
    ids = [item["question_id"] for item in review_items]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate AI review for a question")
    if set(ids) != expected:
        missing = sorted(expected - set(ids))
        extra = sorted(set(ids) - expected)
        raise ValueError(f"Review coverage mismatch: missing={missing}, extra={extra}")
    reviewed = validate_ai_reviews(questions, review_items)

    verdict_counts = Counter()
    source_scope_counts = Counter()
    rejected = []
    source_scope_flagged = []
    for question_id, item in reviewed.items():
        source_scope_counts[item["source_scope"]["verdict"]] += 1
        if item["source_scope"]["verdict"] != "accept":
            source_scope_flagged.append(question_id)
        checks = [item["answer_state"], item["edit_relatedness"], item["labels"]["old"], item["labels"]["new"]]
        for check in checks:
            verdict_counts[check["verdict"]] += 1
        if any(check["verdict"] != "accept" for check in checks):
            rejected.append(question_id)

    report = {
        "schema": "phase7_question_audit_v2",
        "status": (
            "needs_revision" if rejected
            else "pass_with_source_diagnostic" if source_scope_flagged
            else "pass"
        ),
        "method_results_used": False,
        "human_review": False,
        "documents": len({question["document_id"] for question in questions}),
        "questions": len(questions),
        "version_labels": len(questions) * 2,
        "review_provenance": provenance,
        "verdict_counts": dict(sorted(verdict_counts.items())),
        "source_scope_counts": dict(sorted(source_scope_counts.items())),
        "source_scope_questions_needing_review": sorted(source_scope_flagged),
        "source_scope_documents_needing_review": sorted({
            question_id.split(":", 1)[0] for question_id in source_scope_flagged
        }),
        "questions_needing_revision": sorted(rejected),
    }
    output = Path(plan["output"])
    write_json(output, report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
