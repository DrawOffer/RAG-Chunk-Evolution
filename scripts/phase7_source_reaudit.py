#!/usr/bin/env python3
"""Consolidate source-only review with deterministic integrity checks.

This audit intentionally does not read questions, qrels, chunks, retrieval runs,
or method outputs.  It verifies the frozen source artifact and joins independent
source-review batches by document identity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

CHECK_NAMES = (
    "identity",
    "adjacency",
    "text_hash",
    "completeness",
    "contamination",
    "following_revert",
    "rendering_scope",
)
VERDICTS = {"accept", "revise", "uncertain", "exclude"}
REPAIR_ACTIONS = {
    "none",
    "refetch_same_revisions",
    "reextract_same_snapshots",
    "inspect_source_history",
    "exclude_pair",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_asset(path_text: str, repo: Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else repo / path


def revision_rows(payload: dict[str, Any]) -> tuple[int | None, list[dict[str, Any]]]:
    pages = payload.get("query", {}).get("pages", {})
    if isinstance(pages, list):
        page = pages[0] if pages else {}
    else:
        page = next(iter(pages.values()), {})
    return page.get("pageid"), page.get("revisions", [])


def check_case(case: dict[str, Any], repo: Path) -> list[str]:
    errors: list[str] = []
    case_id = case.get("id", "<missing-id>")
    old_revision = case.get("old_revision")
    new_revision = case.get("new_revision")

    expected_source_hashes = [
        sha256_text(case.get("old_text", "")),
        sha256_text(case.get("new_text", "")),
    ]
    if case.get("source_sha256") != expected_source_hashes:
        errors.append("source_text_hash_mismatch")
    if not all(isinstance(value, int) and value > 0 for value in case.get("source_tokens", [])):
        errors.append("invalid_source_tokens")
    expected_urls = [f"oldid={old_revision}", f"oldid={new_revision}"]
    urls = case.get("source_urls", [])
    if len(urls) != 2 or any(marker not in url for marker, url in zip(expected_urls, urls)):
        errors.append("source_url_revision_mismatch")

    revision_asset: Path | None = None
    for raw_path, expected_hash in case.get("assets_sha256", {}).items():
        asset = resolve_asset(raw_path, repo)
        if not asset.is_file():
            errors.append(f"missing_asset:{raw_path}")
            continue
        if sha256_bytes(asset.read_bytes()) != expected_hash:
            errors.append(f"asset_hash_mismatch:{raw_path}")
        if raw_path.endswith("-revisions.json"):
            revision_asset = asset

    if revision_asset is None:
        errors.append("missing_revision_asset_binding")
    elif revision_asset.is_file():
        page_id, revisions = revision_rows(load_json(revision_asset))
        by_id = {row.get("revid"): row for row in revisions}
        if page_id != case.get("page_id"):
            errors.append("page_identity_mismatch")
        if old_revision not in by_id or new_revision not in by_id:
            errors.append("revision_identity_mismatch")
        elif by_id[new_revision].get("parentid") != old_revision:
            errors.append("revisions_not_adjacent")

    following = case.get("following_revision_metadata")
    if following and following.get("parentid") != new_revision:
        errors.append("following_revision_not_child")
    return [f"{case_id}:{error}" for error in errors]


def load_reviews(review_dir: Path) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    items: list[dict[str, Any]] = []
    files: list[str] = []
    errors: list[str] = []
    for path in sorted(review_dir.glob("batch-*.json")):
        files.append(str(path))
        payload = load_json(path)
        if payload.get("schema") != "source_reaudit_batch_v1":
            errors.append(f"{path}:invalid_schema")
        if payload.get("method_results_used") is not False:
            errors.append(f"{path}:method_results_boundary_not_false")
        if payload.get("human_review") is not False:
            errors.append(f"{path}:human_review_boundary_not_false")
        batch_items = payload.get("items")
        if not isinstance(batch_items, list):
            errors.append(f"{path}:items_not_list")
            continue
        for item in batch_items:
            identity = item.get("document_id") or item.get("case_id") or "<missing-id>"
            if item.get("verdict") not in VERDICTS:
                errors.append(f"{path}:{identity}:invalid_verdict")
            if item.get("repair_action") not in REPAIR_ACTIONS:
                errors.append(f"{path}:{identity}:invalid_repair_action")
            checks = item.get("checks", {})
            for name in CHECK_NAMES:
                value = checks.get(name)
                if not isinstance(value, dict) or value.get("status") not in {"pass", "issue", "unsure"}:
                    errors.append(f"{path}:{identity}:invalid_check:{name}")
            items.append(item)
    return items, files, errors


def select_frozen_cases(
    all_cases: list[dict[str, Any]], selected_ids: list[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Resolve the frozen selection while preserving its recorded order."""
    errors: list[str] = []
    case_ids = [case.get("id") for case in all_cases]
    if len(case_ids) != len(set(case_ids)):
        errors.append("duplicate_case_ids")
    if len(selected_ids) != len(set(selected_ids)):
        errors.append("duplicate_selected_ids")
    by_id = {case.get("id"): case for case in all_cases}
    unknown = [case_id for case_id in selected_ids if case_id not in by_id]
    if unknown:
        errors.append(f"unknown_selected_ids:{','.join(unknown)}")
    return [by_id[case_id] for case_id in selected_ids if case_id in by_id], errors


def write_markdown(report: dict[str, Any], path: Path) -> None:
    counts = report["review_summary"]["verdict_counts"]
    lines = [
        "# 阶段 0/1 来源复审汇总（001）",
        "",
        f"状态：`{report['status']}`。本报告只检查来源，不读取问题、qrels、分块、检索或方法输出。",
        "",
        "## 结果",
        "",
        f"- 冻结来源：{report['source_summary']['documents']} 份",
        f"- 独立复审覆盖：{report['review_summary']['reviewed_documents']} 份",
        f"- 判定：accept {counts.get('accept', 0)}，revise {counts.get('revise', 0)}，uncertain {counts.get('uncertain', 0)}，exclude {counts.get('exclude', 0)}",
        f"- 程序化错误：{len(report['programmatic_checks']['errors'])} 项",
        f"- 复审格式/覆盖错误：{len(report['review_summary']['errors'])} 项",
        "",
        "## 后续动作",
        "",
    ]
    actions = report["review_summary"]["repair_action_counts"]
    for action in sorted(actions):
        lines.append(f"- `{action}`：{actions[action]} 份")
    lines.extend([
        "",
        "只有修复项、排除项和待确认项处理完，并生成新的编号化来源集合后，才能开始问题统一审计。",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--reviews-dir", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    repo = Path.cwd().resolve()
    cases_path = args.sources / "cases.json"
    selected_path = args.sources / "selected_ids.json"
    manifest_path = args.sources / "manifest.json"
    all_cases = load_json(cases_path)
    selected_ids = load_json(selected_path)
    manifest = load_json(manifest_path)

    cases, programmatic_errors = select_frozen_cases(all_cases, selected_ids)
    case_ids = [case.get("id") for case in cases]
    document_ids = [case.get("document_id") for case in cases]
    if len(document_ids) != len(set(document_ids)):
        programmatic_errors.append("duplicate_document_ids")
    expected_cases_hash = manifest.get("output_sha256", {}).get("cases.json")
    if expected_cases_hash != sha256_bytes(cases_path.read_bytes()):
        programmatic_errors.append("manifest_cases_hash_mismatch")
    expected_selected_hash = manifest.get("output_sha256", {}).get("selected_ids.json")
    if expected_selected_hash != sha256_bytes(selected_path.read_bytes()):
        programmatic_errors.append("manifest_selected_ids_hash_mismatch")
    for case in cases:
        programmatic_errors.extend(check_case(case, repo))

    reviews, review_files, review_errors = load_reviews(args.reviews_dir)
    review_ids = [item.get("case_id") for item in reviews]
    if len(review_ids) != len(set(review_ids)):
        review_errors.append("duplicate_review_case_ids")
    missing = sorted(set(case_ids) - set(review_ids))
    extra = sorted(set(review_ids) - set(case_ids))
    if missing:
        review_errors.append(f"missing_review_ids:{','.join(missing)}")
    if extra:
        review_errors.append(f"unknown_review_ids:{','.join(extra)}")

    verdict_counts = Counter(item.get("verdict") for item in reviews)
    action_counts = Counter(item.get("repair_action") for item in reviews)
    status = "pass" if not programmatic_errors and not review_errors else "fail"
    report = {
        "schema": "phase7_source_reaudit_v1",
        "status": status,
        "method_results_used": False,
        "human_review": False,
        "source_summary": {
            "path": str(args.sources),
            "documents": len(cases),
            "manifest_sha256": sha256_bytes(manifest_path.read_bytes()),
        },
        "programmatic_checks": {
            "checked_documents": len(cases),
            "errors": programmatic_errors,
        },
        "review_summary": {
            "files": review_files,
            "reviewed_documents": len(reviews),
            "verdict_counts": dict(sorted(verdict_counts.items())),
            "repair_action_counts": dict(sorted(action_counts.items())),
            "missing_case_ids": missing,
            "extra_case_ids": extra,
            "errors": review_errors,
        },
        "items": reviews,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(report, args.output_md)


if __name__ == "__main__":
    main()
