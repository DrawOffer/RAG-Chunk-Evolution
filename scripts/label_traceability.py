#!/usr/bin/env python3
"""Compare final manual labels with the exact frozen retrieval inputs.

The comparison is deliberately field-level. Changing provenance metadata alone
cannot make an AI-reviewed scoring file human gold.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

VERSIONS = ("old", "new")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_scoring_inputs(
    paths: list[Path],
) -> tuple[dict[tuple[str, str], dict[str, Any]], list[dict[str, Any]]]:
    records: dict[tuple[str, str], dict[str, Any]] = {}
    inputs: list[dict[str, Any]] = []
    for path in paths:
        payload = json.loads(path.read_text())
        questions = payload["questions"]
        manifest_path = path.parent / "manifest.json"
        results_path = path.parent / "results.json"
        manifest = json.loads(manifest_path.read_text())
        question_hash = sha256(path)
        results_hash = sha256(results_path)
        if manifest["question_file_sha256"] != question_hash:
            raise ValueError(f"Question hash does not match retrieval manifest: {path}")
        if manifest["output_sha256"]["results.json"] != results_hash:
            raise ValueError(f"Result hash does not match retrieval manifest: {results_path}")
        provenance = Counter(question.get("annotation_provenance") for question in questions)
        human_review = Counter(question.get("human_review") for question in questions)
        inputs.append(
            {
                "path": str(path),
                "sha256": question_hash,
                "questions": len(questions),
                "version_labels": len(questions) * 2,
                "retrieval_manifest": {
                    "path": str(manifest_path),
                    "sha256": sha256(manifest_path),
                    "human_gold": manifest["human_gold"],
                    "question_hash_verified": True,
                },
                "retrieval_results": {
                    "path": str(results_path),
                    "sha256": results_hash,
                    "manifest_hash_verified": True,
                },
                "annotation_provenance": dict(
                    sorted(provenance.items(), key=lambda item: str(item[0]))
                ),
                "human_review": dict(sorted(human_review.items(), key=lambda item: str(item[0]))),
            }
        )
        for question in questions:
            source_hashes = question["source_sha256"]
            for index, version in enumerate(VERSIONS):
                key = (question["id"], version)
                if key in records:
                    raise ValueError(f"Duplicate scoring label: {key}")
                label = question["labels"][version]
                records[key] = {
                    "question_id": question["id"],
                    "version": version,
                    "source_hash": source_hashes[index],
                    "answerable": label["answerable"],
                    "evidence_sets": label["evidence_sets"],
                }
    return records, inputs


def load_manual_labels(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    payload = json.loads(path.read_text())
    if payload.get("schema") != "final_human_labels_v1":
        raise ValueError("Manual labels must use schema final_human_labels_v1")
    records: dict[tuple[str, str], dict[str, Any]] = {}
    required = {"question_id", "version", "source_hash", "answerable", "evidence_sets"}
    for record in payload["records"]:
        missing = required - record.keys()
        if missing:
            raise ValueError(f"Manual label is missing fields: {sorted(missing)}")
        key = (record["question_id"], record["version"])
        if record["version"] not in VERSIONS or key in records:
            raise ValueError(f"Invalid or duplicate manual label: {key}")
        records[key] = {field: record[field] for field in sorted(required)}
    return records


def compare(
    scoring: dict[tuple[str, str], dict[str, Any]],
    manual: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    scoring_keys = set(scoring)
    manual_keys = set(manual)
    mismatches = []
    for key in sorted(scoring_keys & manual_keys):
        fields = [
            field
            for field in ("source_hash", "answerable", "evidence_sets")
            if scoring[key][field] != manual[key][field]
        ]
        if fields:
            mismatches.append({"question_id": key[0], "version": key[1], "fields": fields})
    exact = not (scoring_keys - manual_keys or manual_keys - scoring_keys or mismatches)
    return {
        "status": "exact_match" if exact else "mismatch",
        "provenance_upgrade_allowed": exact,
        "matched_labels": len(scoring_keys & manual_keys) - len(mismatches),
        "missing_manual_labels": [list(key) for key in sorted(scoring_keys - manual_keys)],
        "unexpected_manual_labels": [list(key) for key in sorted(manual_keys - scoring_keys)],
        "field_mismatches": mismatches,
    }


def build_report(scoring_paths: list[Path], manual_path: Path | None) -> dict[str, Any]:
    scoring, inputs = load_scoring_inputs(scoring_paths)
    report: dict[str, Any] = {
        "schema": "label_traceability_report_v1",
        "comparison_fields": [
            "question_id",
            "version",
            "source_hash",
            "answerable",
            "evidence_sets",
        ],
        "scoring_inputs": inputs,
        "scoring_questions": sum(item["questions"] for item in inputs),
        "scoring_version_labels": len(scoring),
    }
    if manual_path is None:
        report["manual_labels"] = None
        report["comparison"] = {
            "status": "missing_final_human_labels",
            "provenance_upgrade_allowed": False,
            "reason": "No immutable item-level final manual label file was supplied for comparison.",
        }
    else:
        manual = load_manual_labels(manual_path)
        report["manual_labels"] = {
            "path": str(manual_path),
            "sha256": sha256(manual_path),
            "version_labels": len(manual),
        }
        report["comparison"] = compare(scoring, manual)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scoring", type=Path, action="append", required=True)
    parser.add_argument("--manual", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.scoring, args.manual)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if report["scoring_questions"] != 240 or report["scoring_version_labels"] != 480:
        raise SystemExit("Expected exactly 240 questions and 480 version labels")
    if args.manual is not None and report["comparison"]["status"] != "exact_match":
        raise SystemExit(
            "Final manual labels differ from frozen scoring inputs; rerun scoring and summary"
        )


if __name__ == "__main__":
    main()
