#!/usr/bin/env python3
"""Derive a numbered refill plan without changing source gates or reusing tried pairs."""

from __future__ import annotations

import argparse
import copy
from collections import Counter
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run


def merge_pair_attempts(base: dict, attempted: list[dict]) -> dict[str, list[dict]]:
    """Keep every historical pair attempt while adding the latest run once."""
    merged: dict[str, list[dict]] = {}
    for language in ("zh", "en"):
        seen: set[tuple[int, int, int]] = set()
        items: list[dict] = []
        candidates = [*base.get(language, []), *(
            {
                "page_id": case["page_id"],
                "old_revision": case["old_revision"],
                "new_revision": case["new_revision"],
            }
            for case in attempted
            if case["language"] == language
        )]
        for item in candidates:
            key = (item["page_id"], item["old_revision"], item["new_revision"])
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
        merged[language] = items
    return merged


def build(
    base_path: Path,
    retained_run: Path,
    attempted_run: Path,
    output: Path,
    run_number: str,
) -> None:
    base = read_json(base_path)
    retained_manifest = verify_run(retained_run)
    attempted_manifest = verify_run(attempted_run)
    retained = read_json(retained_run / "cases.json")
    attempted = read_json(attempted_run / "cases.json")
    excluded = read_json(retained_run / "excluded.json")
    excluded_by_id = {item["case_id"]: item for item in excluded}

    plan = copy.deepcopy(base)
    plan.update(
        schema="revision_supplement_acquisition_refill_plan_v1",
        date="2026-09-12",
        parent_plan=str(base_path),
        parent_plan_sha256=digest(base_path.read_bytes()),
        retained_source_run=str(retained_run),
        retained_source_manifest_sha256=digest((retained_run / "manifest.json").read_bytes()),
        attempted_source_run=str(attempted_run),
        attempted_source_manifest_sha256=digest((attempted_run / "manifest.json").read_bytes()),
        raw_directory=f"data/raw/revision_supplement_{run_number}",
        output_directory=f"runs/revision_supplement_sources_{run_number}",
        target_documents=160 - len(retained),
        on_shortfall=(
            "Report remaining gaps after source re-audit; do not lower token, byte, adjacency, "
            "contamination, topic-isolation, or version-cutoff gates."
        ),
    )
    retained_counts = {
        language: Counter(case["size_band"] for case in retained if case["language"] == language)
        for language in ("zh", "en")
    }
    plan["target_per_language_map"] = {
        language: 80 - sum(retained_counts[language].values()) for language in ("zh", "en")
    }
    plan["target_per_language_band_map"] = {
        language: {band: max(0, 20 - retained_counts[language][band]) for band in plan["band_order"]}
        for language in ("zh", "en")
    }
    plan["excluded_document_ids"] = sorted(
        set(base["excluded_document_ids"]) | {case["document_id"] for case in retained}
    )
    plan["known_source_exclusions"] = dict(base.get("known_source_exclusions", {}))
    plan["known_source_exclusions"].update({
        case["id"]: (
            "prior_source_reaudit_" + excluded_by_id[case["id"]]["verdict"]
            if case["id"] in excluded_by_id
            else "previously_attempted_pair"
        )
        for case in attempted
    })
    plan["prior_pair_attempts"] = merge_pair_attempts(
        base.get("prior_pair_attempts", {}), attempted
    )
    plan["source_repair_context"] = {
        "retained_documents": retained_manifest["documents"],
        "excluded_or_uncertain_documents": retained_manifest.get(
            "excluded_or_uncertain_documents",
            attempted_manifest["attempted_pairs"] - retained_manifest["documents"],
        ),
        "prior_attempted_pairs": sum(
            len(items) for items in plan["prior_pair_attempts"].values()
        ),
        "method_results_used": False,
        "human_review": False,
    }
    write_json(output, plan)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--retained-run", type=Path, required=True)
    parser.add_argument("--attempted-run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-number", required=True)
    args = parser.parse_args()
    build(args.base, args.retained_run, args.attempted_run, args.output, args.run_number)
