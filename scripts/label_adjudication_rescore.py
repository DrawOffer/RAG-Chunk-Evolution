#!/usr/bin/env python3
"""Apply recorded label adjudications and rescore frozen packed retrieval results.

Historical question and retrieval files are read-only. The query, ranked chunks,
packing budget, and selected chunks do not change, so evidence coverage can be
recomputed exactly from the stored selected chunk spans without re-embedding.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
from collections import defaultdict
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import evidence_found
from revision_coverage import verify_run

SIDES = ("old", "new")


def text_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_evidence(case, version, label, expected_hashes):
    text = case[f"{version}_text"]
    hashes = []
    for alternative in label["evidence_sets"]:
        end = 0
        for start, stop in alternative:
            if not (type(start) is int and type(stop) is int and end <= start < stop <= len(text)):
                raise ValueError("Invalid adjudicated source span")
            hashes.append(text_digest(text[start:stop]))
            end = stop
    if hashes != expected_hashes:
        raise ValueError("Adjudicated evidence text hash mismatch")
    if label["answerable"] != bool(label["evidence_sets"]):
        raise ValueError("Adjudicated answerability/evidence mismatch")


def apply_decisions(questions_payload, cases, decisions, provenance):
    payload = copy.deepcopy(questions_payload)
    questions = {question["id"]: question for question in payload["questions"]}
    cases_by_id = {case["document_id"]: case for case in cases}
    changed = []
    for decision in decisions:
        question = questions.get(decision["question_id"])
        if question is None:
            raise ValueError(f"Adjudicated question not found: {decision['question_id']}")
        version = decision["version"]
        if version not in SIDES:
            raise ValueError(f"Invalid adjudicated version: {version}")
        source_index = SIDES.index(version)
        if question["source_sha256"][source_index] != decision["source_hash"]:
            raise ValueError("Adjudication source hash does not match frozen question")
        current = question["labels"][version]
        for field, expected in decision["expected_old_label"].items():
            if current.get(field) != expected:
                raise ValueError(f"Frozen label drift for {question['id']}:{version}:{field}")
        replacement = copy.deepcopy(decision["replacement_label"])
        case = cases_by_id[question["document_id"]]
        if case["source_sha256"][source_index] != decision["source_hash"]:
            raise ValueError("Adjudication source hash does not match frozen case")
        validate_evidence(case, version, replacement, decision["evidence_text_sha256"])
        question["labels"][version] = replacement
        question.update(decision.get("question_updates", {}))
        question["annotation_provenance"] = provenance
        question["human_review"] = "spot_check_disagreement_adjudicated"
        question["adjudication"] = {
            "plan_schema": "label_adjudication_plan_v1",
            "source_hash": decision["source_hash"],
            "version": version,
        }
        changed.append((question["id"], version))
    return payload, changed


def rescore_rows(results_payload, questions_payload, cases, changed):
    payload = copy.deepcopy(results_payload)
    questions = {question["id"]: question for question in questions_payload["questions"]}
    cases_by_document = {case["document_id"]: case for case in cases}
    changed_set = set(changed)
    changed_rows = []
    for row in payload["rows"]:
        key = (row["question_id"], row["side"])
        if key not in changed_set:
            continue
        label = questions[row["question_id"]]["labels"][row["side"]]
        row["answerable"] = label["answerable"]
        if row["status"] == "success":
            case = cases_by_document[row["document_id"]]
            found = evidence_found(
                row["retrieved"], label, row["document_id"], str(case[f"{row['side']}_revision"])
            )
            row["evidence_recall"] = int(found) if found is not None else None
            row["na_reason"] = None if found is not None else "adjudicated_unanswerable"
            row["auxiliary_top_k"] = None
            row["auxiliary_top_k_na_reason"] = "packed-selection-only adjudication rescore"
            row["rescored_from_frozen_selection"] = True
        changed_rows.append({
            "pool": row["pool"], "question_id": row["question_id"], "side": row["side"],
            "method": row["method"], "status": row["status"],
            "evidence_recall": row.get("evidence_recall"), "na_reason": row.get("na_reason"),
        })
    payload["schema"] = "adjudicated_retrieval_results_v1"
    payload["label_provenance"] = "ai_reviewed_with_human_spot_check_adjudication_not_human_gold"
    payload["adjudication_rescore"] = {
        "changed_labels": [list(key) for key in changed],
        "changed_rows": changed_rows,
        "ranking_and_packing_reused": True,
    }
    payload["summaries"] = build_summaries(payload["rows"])
    return payload


def build_summaries(rows):
    summaries = []
    pools = sorted({row["pool"] for row in rows})
    languages = sorted({row["language"] for row in rows})
    methods = sorted({row["method"] for row in rows})
    for pool in pools:
        for language in languages:
            for side in SIDES:
                for method in methods:
                    group = [row for row in rows if (row["pool"], row["language"], row["side"], row["method"])
                             == (pool, language, side, method)]
                    values = [row["evidence_recall"] for row in group if row.get("evidence_recall") is not None]
                    summaries.append({
                        "pool": pool, "language": language, "side": side, "method": method,
                        "questions": len(group), "answerable_scored": len(values), "found": sum(values),
                        "draft_evidence_recall": sum(values) / len(values) if values else None,
                        "failed": sum(row["status"] == "failed" for row in group),
                        "unanswerable": sum(not row["answerable"] for row in group),
                    })
    return summaries


def run_batch(root: Path, plan_path: Path, batch_name: str, batch, decisions, provenance, output_suffix=""):
    base = root / batch["base_retrieval"]
    cases_path = root / batch["cases"]
    output = root / f"{batch['output']}{output_suffix}"
    if output.exists():
        raise ValueError(f"Adjudicated output already exists: {output}")
    base_manifest = verify_run(base)
    questions = read_json(base / "questions.json")
    cases = read_json(cases_path)
    revised_questions, changed = apply_decisions(questions, cases, decisions, provenance)
    revised_results = rescore_rows(read_json(base / "results.json"), revised_questions, cases, changed)
    output.mkdir(parents=True)
    write_json(output / "questions.json", revised_questions)
    write_json(output / "results.json", revised_results)
    for name in ("runtime.json", "smoke.json"):
        (output / name).write_bytes((base / name).read_bytes())
    manifest = {
        "schema": "label_adjudication_rescore_run_v1", "status": "success", "human_gold": False,
        "label_provenance": provenance, "batch": batch_name,
        "base_retrieval": str(base.relative_to(root)),
        "base_manifest_sha256": digest((base / "manifest.json").read_bytes()),
        "base_question_file_sha256": base_manifest["question_file_sha256"],
        "code_sha256": digest(Path(__file__).read_bytes()),
        "cases": str(cases_path.relative_to(root)), "cases_sha256": digest(cases_path.read_bytes()),
        "adjudication_plan": str(plan_path.relative_to(root)),
        "adjudication_plan_sha256": digest(plan_path.read_bytes()),
        "question_file_sha256": digest((output / "questions.json").read_bytes()),
        "scoring": "Evidence-only rescore over frozen ranked and packed chunks; no embedding or retrieval change",
        "changed_labels": [list(key) for key in changed],
    }
    manifest["output_sha256"] = {
        path.name: digest(path.read_bytes()) for path in sorted(output.glob("*.json"))
    }
    write_json(output / "manifest.json", manifest)
    verify_run(output)
    return output


def run(root: Path, plan_path: Path, output_suffix=""):
    plan = read_json(plan_path)
    if plan.get("schema") != "label_adjudication_plan_v1":
        raise ValueError("Unsupported adjudication plan schema")
    by_batch = defaultdict(list)
    for decision in plan["decisions"]:
        if decision["batch"] not in plan["batches"]:
            raise ValueError(f"Unknown adjudication batch: {decision['batch']}")
        by_batch[decision["batch"]].append(decision)
    return [run_batch(root, plan_path, name, batch, by_batch[name], plan["label_provenance"], output_suffix)
            for name, batch in plan["batches"].items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--plan", type=Path, default=Path("configs/label_adjudication_001.json"))
    parser.add_argument("--output-suffix", default="", help="append to each planned output path, e.g. _replay")
    args = parser.parse_args()
    if args.output_suffix and ("/" in args.output_suffix or "\\" in args.output_suffix):
        parser.error("--output-suffix must not contain a path separator")
    outputs = run(args.root.resolve(), args.plan.resolve(), args.output_suffix)
    print("\n".join(str(path) for path in outputs))


if __name__ == "__main__":
    main()
