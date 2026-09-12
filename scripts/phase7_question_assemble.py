#!/usr/bin/env python3
"""Assemble canonical questions from a batched delivery plan's current specs."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json
from revision_coverage import verify_run
from supplement_delivery import select_batch_specs
from supplement_review import freeze_questions


def run(plan_path: Path, output: Path) -> dict:
    plan = read_json(plan_path)
    source = Path(plan["source_run"])
    verify_run(source)
    cases = read_json(source / "cases.json")
    by_document = {case["document_id"]: case for case in cases}
    specs = [
        spec
        for entry in plan["review_batches"]
        for spec in select_batch_specs(entry, by_document)
    ]
    if len(specs) != len(cases) or {item["document_id"] for item in specs} != set(by_document):
        raise ValueError("Batched specifications must cover every source exactly once")
    questions = freeze_questions(cases, specs, output)
    return {
        "documents": len(cases),
        "questions": len(questions),
        "sha256": digest(output.read_bytes()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan, args.output))
