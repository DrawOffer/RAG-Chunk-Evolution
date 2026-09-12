#!/usr/bin/env python3
"""Freeze questions for newly appended source documents only."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json
from revision_coverage import verify_run
from supplement_review import freeze_questions


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    source = Path(plan["source_run"])
    base = Path(plan["base_source_run"])
    verify_run(source)
    verify_run(base)
    if digest((source / "manifest.json").read_bytes()) != plan["source_manifest_sha256"]:
        raise ValueError("Source manifest mismatch")
    if digest((base / "manifest.json").read_bytes()) != plan["base_source_manifest_sha256"]:
        raise ValueError("Base source manifest mismatch")
    base_ids = {case["id"] for case in read_json(base / "cases.json")}
    cases = [case for case in read_json(source / "cases.json") if case["id"] not in base_ids]
    if len(cases) != plan["expected_new_documents"]:
        raise ValueError("Unexpected new source document count")

    specs = []
    for entry in plan["spec_files"]:
        path = Path(entry["path"])
        if digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError("Question specification hash mismatch")
        specs.extend(read_json(path)["specs"])
    questions = freeze_questions(cases, specs, Path(plan["output"]))
    return {
        "documents": len(cases),
        "questions": len(questions),
        "version_labels": len(questions) * 2,
        "human_gold": False,
        "method_results_used": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
