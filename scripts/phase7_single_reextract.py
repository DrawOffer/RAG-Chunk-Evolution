#!/usr/bin/env python3
"""Re-extract selected cases in an immutable source run into a new numbered run."""

from __future__ import annotations

import argparse
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from phase7_source_repair import reextract_case
from revision_coverage import verify_run
from tokenizers import Tokenizer


def run(source: Path, output: Path, case_ids: set[str]) -> dict:
    verify_run(source)
    tokenizer = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    tokenizer_path = Path(tokenizer["path"])
    if digest(tokenizer_path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))
    cases = read_json(source / "cases.json")
    if case_ids != {case["id"] for case in cases if case["id"] in case_ids}:
        raise ValueError("Unknown re-extraction case")
    repaired = [reextract_case(case, meter) if case["id"] in case_ids else case for case in cases]
    for case in repaired:
        if min(case["source_tokens"]) < 1024 or max(case["source_tokens"]) > 20000:
            raise ValueError(f"Re-extracted case violates token gate: {case['id']}")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", repaired)
    write_json(output / "selected_ids.json", [case["id"] for case in repaired])
    for name in ("excluded.json", "curation.json"):
        inherited = source / name
        if inherited.exists():
            write_json(output / name, read_json(inherited))
    manifest = {
        "schema": "phase7_single_reextract_v1",
        "status": "success",
        "parent_manifest_sha256": digest((source / "manifest.json").read_bytes()),
        "case_ids": sorted(case_ids),
        "documents": len(repaired),
        "code_sha256": {
            "scripts/phase7_single_reextract.py": digest(Path(__file__).read_bytes()),
            "scripts/phase7_source_repair.py": digest(Path("scripts/phase7_source_repair.py").read_bytes()),
            "scripts/simplewiki_pilot.py": digest(Path("scripts/simplewiki_pilot.py").read_bytes()),
        },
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
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case-id", action="append", required=True)
    args = parser.parse_args()
    run(args.source, args.output, set(args.case_id))
