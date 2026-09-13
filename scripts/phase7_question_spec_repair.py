#!/usr/bin/env python3
"""Create a new source-bound spec artifact with exact, asserted field repairs."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json


def run(plan_path: Path) -> dict:
    plan = read_json(plan_path)
    source = Path(plan["input_spec"])
    if digest(source.read_bytes()) != plan["input_spec_sha256"]:
        raise ValueError("Input spec SHA mismatch")
    payload = read_json(source)
    specs = [item for item in payload["specs"] if item["document_id"] == plan["document_id"]]
    if len(specs) != 1:
        raise ValueError("Repair document must occur exactly once")
    spec = specs[0]
    questions = [item for item in spec["questions"] if item["query_text"] == plan["query_text"]]
    if len(questions) != 1:
        raise ValueError("Repair question must occur exactly once")
    question = questions[0]
    for repair in plan["repairs"]:
        target = question["labels"][repair["side"]]
        field = repair["field"]
        if target.get(field) != repair["expected"]:
            raise ValueError(f"Unexpected prior value for {repair['side']}.{field}")
        target[field] = repair["replacement"]
    output = Path(plan["output"])
    if output.exists():
        raise ValueError("Output exists; use a new numbered artifact")
    output.parent.mkdir(parents=True, exist_ok=False)
    write_json(output, {"schema": payload["schema"], "specs": [spec]})
    return {"documents": 1, "questions": len(spec["questions"]), "sha256": digest(output.read_bytes())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.plan))
