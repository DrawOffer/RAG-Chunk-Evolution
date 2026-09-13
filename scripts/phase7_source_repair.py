#!/usr/bin/env python3
"""Build a new source-only cohort after re-audit and same-snapshot repairs."""

from __future__ import annotations

import argparse
import copy
from collections import Counter
from pathlib import Path
from typing import Any

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from revision_coverage import edit_profile, verify_run
from simplewiki_pilot import WIKI_END_SECTIONS, canonical
from tokenizers import Tokenizer


def parse_asset(case: dict[str, Any], revision: int) -> Path:
    matches = [Path(path) for path in case["assets_sha256"] if path.endswith(f"/{revision}-parse.json")]
    if len(matches) != 1:
        raise ValueError(f"Expected one parse asset for {case['id']} revision {revision}")
    path = matches[0]
    if digest(path.read_bytes()) != case["assets_sha256"][str(path)]:
        raise ValueError(f"Raw parse asset changed for {case['id']} revision {revision}")
    return path


def reextract_case(case: dict[str, Any], meter: TokenMeter) -> dict[str, Any]:
    repaired = copy.deepcopy(case)
    texts = []
    for revision in (case["old_revision"], case["new_revision"]):
        payload = read_json(parse_asset(case, revision))
        parsed = payload["parse"]
        if parsed["revid"] != revision or parsed["pageid"] != case["page_id"]:
            raise ValueError(f"Parse identity mismatch for {case['id']} revision {revision}")
        text, _ = canonical(parsed["text"], WIKI_END_SECTIONS)
        texts.append(text)
    repaired.update(
        old_text=texts[0],
        new_text=texts[1],
        source_tokens=[meter.count(text) for text in texts],
        source_sha256=[digest(text) for text in texts],
        source_repair={
            "type": "reextract_same_snapshots",
            "parser_scope": "visible prose excluding media, citation errors, and terminal sources",
        },
    )
    repaired.update(edit_profile(texts[0], texts[1]))
    return repaired


def run(plan_path: Path) -> dict[str, Any]:
    plan = read_json(plan_path)
    source = Path(plan["source_run"])
    verify_run(source)
    if digest((source / "manifest.json").read_bytes()) != plan["source_manifest_sha256"]:
        raise ValueError("Source manifest identity mismatch")
    adjudication_path = Path(plan["adjudication"])
    if digest(adjudication_path.read_bytes()) != plan["adjudication_sha256"]:
        raise ValueError("Adjudication identity mismatch")
    adjudication = read_json(adjudication_path)
    history = read_json(Path(plan["history_inspection"]))
    history_by_id = {item["case_id"]: item for item in history["items"]}
    if plan["history_overrides"] != {
        case_id: item["final_verdict"] for case_id, item in history_by_id.items()
    }:
        raise ValueError("History disposition mismatch")

    tokenizer = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    tokenizer_path = Path(tokenizer["path"])
    if digest(tokenizer_path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer identity mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))

    cases = read_json(source / "cases.json")
    decisions = {item["case_id"]: item for item in adjudication["items"]}
    reextract_ids = set(plan["reextract_same_snapshots"])
    selected: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for original in cases:
        decision = decisions[original["id"]]
        verdict = plan["history_overrides"].get(original["id"], decision["final_verdict"])
        case = reextract_case(original, meter) if original["id"] in reextract_ids else copy.deepcopy(original)
        reasons: list[str] = []
        if verdict not in {"accept", "revise"}:
            reasons.append(f"source_review_{verdict}")
        if verdict == "revise" and original["id"] not in reextract_ids:
            reasons.append("source_repair_not_completed")
        if min(case["source_tokens"]) < plan["minimum_source_tokens"]:
            reasons.append("below_minimum_tokens_after_reextraction")
        if max(case["source_tokens"]) > plan["maximum_source_tokens"]:
            reasons.append("above_maximum_tokens_after_reextraction")
        case["ai_source_review"] = "accepted" if not reasons else verdict
        case["human_source_review"] = "pending"
        case["source_reaudit_reason_zh"] = decision["reason_zh"]
        case["source_reaudit_evidence_signals"] = decision["evidence_signals"]
        if reasons:
            excluded.append({
                "document_id": case["document_id"],
                "case_id": case["id"],
                "verdict": verdict,
                "reasons": reasons,
                "source_sha256": case["source_sha256"],
            })
        else:
            selected.append(case)

    if len({case["document_id"] for case in selected}) != len(selected):
        raise ValueError("Selected cohort has duplicate documents")
    output = Path(plan["output_directory"])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", selected)
    write_json(output / "selected_ids.json", [case["id"] for case in selected])
    write_json(output / "excluded.json", excluded)
    write_json(output / "curation.json", {
        "schema": "phase7_source_repair_curation_v1",
        "selected_documents": len(selected),
        "excluded_or_uncertain_documents": len(excluded),
        "language_counts": dict(sorted(Counter(case["language"] for case in selected).items())),
        "size_band_counts": dict(sorted(Counter(case["size_band"] for case in selected).items())),
        "reextracted_documents": sorted(reextract_ids),
        "method_results_used": False,
        "human_review": False,
    })
    manifest = {
        "schema": "phase7_source_repair_v1",
        "status": "success",
        "plan_sha256": digest(plan_path.read_bytes()),
        "parent_manifest_sha256": digest((source / "manifest.json").read_bytes()),
        "adjudication_sha256": digest(adjudication_path.read_bytes()),
        "history_inspection_sha256": digest(Path(plan["history_inspection"]).read_bytes()),
        "code_sha256": {
            "scripts/phase7_source_repair.py": digest(Path(__file__).read_bytes()),
            "scripts/simplewiki_pilot.py": digest(Path("scripts/simplewiki_pilot.py").read_bytes()),
        },
        "documents": len(selected),
        "excluded_or_uncertain_documents": len(excluded),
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
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    run(args.plan)
