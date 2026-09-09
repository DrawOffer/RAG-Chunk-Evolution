"""Freeze agent source-quality decisions, retaining original candidates and exclusions."""

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run


def curate(folders, decisions_path, output):
    decisions = read_json(decisions_path)
    cases, failures = [], []
    for folder in folders:
        verify_run(folder)
        cases.extend(read_json(folder / "cases.json"))
        failures.extend(read_json(folder / "failures.json"))
    by_id = {c["id"]: c for c in cases}
    selected = {c["id"] for c in cases if c["selected_for_split"]}
    if len(by_id) != len(cases):
        raise ValueError("Duplicate candidate identities")
    for old, replacement in decisions["replacements"].items():
        if old not in selected or replacement["case_id"] not in by_id:
            raise ValueError("Invalid source-only replacement")
        new = by_id[replacement["case_id"]]
        if new["document_id"] != by_id[old]["document_id"] or not new["eligible_for_development"]:
            raise ValueError("Replacement must be a previously eligible pair of the same article")
        if by_id[old]["source_sha256"] != replacement["excluded_source_sha256"] or new["source_sha256"] != replacement["replacement_source_sha256"]:
            raise ValueError("Curation source identity mismatch")
        selected.remove(old)
        selected.add(new["id"])
    for case in cases:
        case["initially_selected"] = case["selected_for_split"]
        case["selected_for_split"] = case["id"] in selected
        if case["id"] in decisions["replacements"]:
            case["agent_source_exclusion"] = decisions["replacements"][case["id"]]["reason"]
        case["agent_source_notes"] = decisions["notes"].get(case["document_id"], [])
        case["human_source_review"] = "pending"
    if len({by_id[i]["document_id"] for i in selected}) != len(selected):
        raise ValueError("Multiple selected pairs per article")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", cases)
    write_json(output / "selected_ids.json", sorted(selected))
    write_json(output / "failures.json", failures)
    write_json(output / "curation.json", decisions)
    write_json(output / "manifest.json", {"schema": "source_curation_v1", "status": "success", "split": "comparison",
        "source_manifests": {str(f): digest((f / "manifest.json").read_bytes()) for f in folders},
        "code_sha256": {"scripts/curate_comparison_sources.py": digest(Path(__file__).read_bytes())},
        "decision_sha256": digest(decisions_path.read_bytes()), "method_results_used_for_selection": False,
        "human_reviews_generated": 0, "selected_documents": len(selected),
        "output_sha256": {p.name: digest(p.read_bytes()) for p in output.glob("*.json")}})
    print(f"Frozen source-curated comparison cohort: {len(selected)} documents")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, action="append", required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    curate(args.sources, args.decisions, args.output)
