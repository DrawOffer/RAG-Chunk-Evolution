"""Replay exposed coverage cases with separately calibrated settings; no source reselection."""

import argparse
import copy
from pathlib import Path

from chunking_pilot import TokenMeter, compare_payloads
from dataset_pilot import digest, read_json, write_json
from length_calibration import split_text
from revision_coverage import verify_run
from tokenizers import Tokenizer


def run(root, original, calibration, output):
    verify_run(original)
    verify_run(calibration)
    selection = read_json(calibration / "calibration.json")["selection"]
    if selection["status"] != "passed":
        raise ValueError("Calibration must pass")
    config = read_json(root / "configs/wikipedia_bilingual_001.json")
    tok = root / config["tokenizer"]["path"]
    if digest(tok.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tok)))
    output.mkdir(parents=True, exist_ok=False)
    (output / "cases").mkdir()
    manifest = {"schema": "calibrated_coverage_run_v1", "status": "running",
                "original_manifest_sha256": digest((original / "manifest.json").read_bytes()),
                "calibration_manifest_sha256": digest((calibration / "manifest.json").read_bytes()),
                "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/calibrated_coverage.py", "scripts/length_calibration.py",
                    "scripts/steadlith_adapter.py", "scripts/chunking_pilot.py")},
                "human_reviews_generated": 0, "model_calls": 0}
    try:
        coverage = read_json(original / "coverage.json")
        coverage["configuration"]["methods"] = selection["chosen"]
        coverage["configuration"]["protocol_version"] = "v0.7"
        coverage["calibration_note"] = "Exposed development regression, not the new independent comparison cohort"
        cache, summaries = {}, []
        for i, previous in enumerate(coverage["cases"]):
            case = read_json(original / "cases" / f"{previous['id']}.json")
            rows = []
            for method, settings in selection["chosen"].items():
                stage = "old_version"
                try:
                    key = (method, digest(case["old_text"]))
                    if key not in cache:
                        try:
                            cache[key] = split_text(case["old_text"], meter, method, settings, root)
                        except Exception as exc:
                            cache[key] = exc
                    if isinstance(cache[key], Exception):
                        raise cache[key]
                    old = copy.deepcopy(cache[key])
                    stage = "new_version"
                    new = split_text(case["new_text"], meter, method, settings, root)
                    metrics = compare_payloads(old, new)
                    rows.append({"method": method, "status": "success", **metrics,
                                 "recompute_input_fraction": 1-metrics["saved_input_fraction"]
                                     if metrics["saved_input_fraction"] is not None else None,
                                 "new_chunk_details": [{k: v for k, v in c.items() if k != "payload"} for c in new]})
                except Exception as exc:
                    rows.append({"method": method, "status": "failed", "failure_stage": stage,
                                 "error_type": type(exc).__name__, "error": str(exc)})
            case["results"] = rows
            write_json(output / "cases" / f"{case['id']}.json", case)
            summaries.append({**previous, "results": [{k: v for k, v in r.items() if k != "new_chunk_details"}
                                                       for r in rows]})
            if i % 30 == 0:
                print(f"Coverage regression {i+1}/{len(coverage['cases'])}", flush=True)
        coverage["cases"] = summaries
        write_json(output / "coverage.json", coverage)
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                     for p in sorted(output.rglob("*.json")) if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], args.original, args.calibration, args.output)
