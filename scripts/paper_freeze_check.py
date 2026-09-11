"""Verify the local run folders frozen for the paper (phase 0) and write a freeze record.

Checks each folder's own manifest (status + output hashes via verify_run) and, where the
repository manifest records the run manifest hash (comparison batch), that it still matches.
Nothing is modified; output is one JSON record.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from revision_coverage import verify_run  # noqa: E402

FROZEN = {
    "comparison_chunking": "runs/comparison_002",
    "comparison_retrieval": "runs/dense_retrieval_002",
    "controlled_edits": "runs/calibrated_coverage_001",
    "length_calibration": "runs/length_calibration_001",
    "supplement_inputs": "runs/supplement_experiment_inputs_001",
    "supplement_primary_chunking": "runs/supplement_comparison_001_primary_ai_consistent",
    "supplement_primary_retrieval": "runs/supplement_retrieval_001_primary_ai_consistent",
    "supplement_diagnostic_chunking": "runs/supplement_comparison_001_source_uncertain_diagnostic",
    "supplement_diagnostic_retrieval": "runs/supplement_retrieval_001_source_uncertain_diagnostic",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, required=True, help="new JSON file, must not exist")
    parser.add_argument("--extra", action="append", default=[], metavar="ROLE=PATH",
                        help="additional frozen run folders (third batch, external checks)")
    args = parser.parse_args()
    frozen = dict(FROZEN)
    for spec in args.extra:
        role, _, rel = spec.partition("=")
        if not role or not rel or role in frozen:
            raise SystemExit(f"Bad or duplicate --extra {spec!r}")
        frozen[role] = rel
    if args.output.exists():
        raise SystemExit(f"{args.output} exists; use a new name")
    recorded = read_json(args.root / "manifests/comparison_001.json")["run_manifests"]
    record, ok = {}, True
    for role, rel in frozen.items():
        folder = args.root / rel
        entry = {"folder": rel}
        try:
            verify_run(folder)
            actual = digest((folder / "manifest.json").read_bytes())
            entry.update(manifest_sha256=actual, self_check="passed")
            expected = recorded.get(f"{rel}/manifest.json")
            if expected is not None:
                entry["repository_record"] = "match" if expected == actual else "mismatch"
                ok &= expected == actual
            else:
                entry["repository_record"] = "not_recorded_in_manifests"
        except Exception as exc:  # missing folder or hash mismatch
            entry.update(self_check="failed", error=f"{type(exc).__name__}: {exc}")
            ok = False
        record[role] = entry
        print(role, rel, entry.get("self_check"), entry.get("repository_record", ""), entry.get("error", ""))
    write_json(args.output, {"schema": "paper_freeze_check_v1", "status": "passed" if ok else "failed",
                             "folders": record})
    print("overall:", "passed" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
