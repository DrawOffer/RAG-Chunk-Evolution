#!/usr/bin/env python3
"""Clone a frozen supplement plan to new output paths after a preserved failed run."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json


def run(source: Path, expected_sha256: str, output: Path, suffix: str) -> dict:
    if digest(source.read_bytes()) != expected_sha256:
        raise ValueError("Source experiment plan SHA mismatch")
    if output.exists():
        raise ValueError("Retry plan exists; use a new number")
    plan = read_json(source)
    replacements = {
        "input_output": f"runs/supplement_experiment_inputs_{suffix}",
        "comparison_output_prefix": f"runs/supplement_comparison_{suffix}",
        "retrieval_output_prefix": f"runs/supplement_retrieval_{suffix}",
        "report_output": f"runs/supplement_experiment_results_{suffix}",
    }
    plan.update(replacements)
    plan["retry_of"] = str(source)
    plan["retry_reason"] = "embedding dependency absent in the first runtime; failed manifest preserved"
    write_json(output, plan)
    return {"output": str(output), "sha256": digest(output.read_bytes()), **replacements}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--suffix", required=True)
    args = parser.parse_args()
    print(run(args.source, args.source_sha256, args.output, args.suffix))
