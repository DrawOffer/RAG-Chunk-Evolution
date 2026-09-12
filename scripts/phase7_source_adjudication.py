#!/usr/bin/env python3
"""Merge a second-pass adjudication of all non-accepted source cases."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

VERDICTS = {"accept", "revise", "uncertain", "exclude"}
ACTION_FOR_VERDICT = {
    "accept": {"none"},
    "revise": {"refetch_same_revisions", "reextract_same_snapshots", "inspect_source_history"},
    "uncertain": {"inspect_source_history"},
    "exclude": {"exclude_pair"},
}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_batch(payload: dict[str, Any], path: Path) -> list[str]:
    errors: list[str] = []
    if payload.get("schema") != "source_reaudit_adjudication_batch_v1":
        errors.append(f"{path}:invalid_schema")
    if payload.get("method_results_used") is not False:
        errors.append(f"{path}:method_results_boundary_not_false")
    if payload.get("human_review") is not False:
        errors.append(f"{path}:human_review_boundary_not_false")
    for item in payload.get("items", []):
        case_id = item.get("case_id", "<missing-id>")
        initial = item.get("initial_verdict")
        final = item.get("final_verdict")
        action = item.get("repair_action")
        if initial not in VERDICTS - {"accept"}:
            errors.append(f"{path}:{case_id}:invalid_initial_verdict")
        if final not in VERDICTS:
            errors.append(f"{path}:{case_id}:invalid_final_verdict")
        elif action not in ACTION_FOR_VERDICT[final]:
            errors.append(f"{path}:{case_id}:action_verdict_mismatch")
        if item.get("agrees_with_initial") is not (initial == final):
            errors.append(f"{path}:{case_id}:invalid_agreement_flag")
        if not str(item.get("reason_zh", "")).strip():
            errors.append(f"{path}:{case_id}:empty_reason")
        if not isinstance(item.get("evidence_signals"), list) or not item["evidence_signals"]:
            errors.append(f"{path}:{case_id}:empty_evidence")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reaudit", type=Path, required=True)
    parser.add_argument("--adjudication-dir", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    reaudit = load(args.reaudit)
    first_items = sorted(reaudit["items"], key=lambda item: item["document_id"])
    expected = [item for item in first_items if item["verdict"] != "accept"]
    adjudicated: list[dict[str, Any]] = []
    errors: list[str] = []
    files: list[str] = []
    for path in sorted(args.adjudication_dir.glob("batch-*.json")):
        files.append(str(path))
        payload = load(path)
        errors.extend(validate_batch(payload, path))
        adjudicated.extend(payload.get("items", []))

    expected_ids = [item["case_id"] for item in expected]
    actual_ids = [item.get("case_id") for item in adjudicated]
    if actual_ids != expected_ids:
        errors.append("adjudication_order_or_coverage_mismatch")
    if len(actual_ids) != len(set(actual_ids)):
        errors.append("duplicate_adjudication_case_ids")
    initial_by_id = {item["case_id"]: item["verdict"] for item in expected}
    for item in adjudicated:
        if initial_by_id.get(item.get("case_id")) != item.get("initial_verdict"):
            errors.append(f"{item.get('case_id')}:initial_verdict_mismatch")

    final_by_id = {item["case_id"]: item for item in adjudicated}
    final_items: list[dict[str, Any]] = []
    for first in first_items:
        second = final_by_id.get(first["case_id"])
        final_items.append({
            "document_id": first["document_id"],
            "case_id": first["case_id"],
            "initial_verdict": first["verdict"],
            "final_verdict": second["final_verdict"] if second else "accept",
            "repair_action": second["repair_action"] if second else "none",
            "adjudicated": second is not None,
            "reason_zh": second["reason_zh"] if second else first["reason_zh"],
            "evidence_signals": second["evidence_signals"] if second else first["evidence_signals"],
        })

    initial_counts = Counter(item["initial_verdict"] for item in final_items)
    final_counts = Counter(item["final_verdict"] for item in final_items)
    action_counts = Counter(item["repair_action"] for item in final_items)
    changed = [item for item in adjudicated if not item["agrees_with_initial"]]
    report = {
        "schema": "phase7_source_adjudication_v1",
        "status": "pass" if not errors else "fail",
        "method_results_used": False,
        "human_review": False,
        "source_reaudit": str(args.reaudit),
        "adjudication_files": files,
        "expected_adjudications": len(expected),
        "completed_adjudications": len(adjudicated),
        "initial_verdict_counts": dict(sorted(initial_counts.items())),
        "final_verdict_counts": dict(sorted(final_counts.items())),
        "repair_action_counts": dict(sorted(action_counts.items())),
        "changed_verdicts": len(changed),
        "errors": errors,
        "items": final_items,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# 阶段 0/1 来源二次裁决（001）", "",
        f"状态：`{report['status']}`。二次裁决覆盖全部 {len(expected)} 个首轮非 accept 项。", "",
        "## 判定变化", "",
        f"- 首轮：{dict(sorted(initial_counts.items()))}",
        f"- 二次裁决后：{dict(sorted(final_counts.items()))}",
        f"- 改判：{len(changed)} 项", "",
        "## 修复动作", "",
    ]
    lines.extend(f"- `{key}`：{value}" for key, value in sorted(action_counts.items()))
    lines.extend(["", "该结果仍是 AI 复核，不冒充人工金标准；uncertain 项必须保留待人工或来源历史核查。", ""])
    args.output_md.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
