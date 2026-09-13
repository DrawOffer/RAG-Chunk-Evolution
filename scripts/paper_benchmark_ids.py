"""Export the benchmark identity list: one row per revision pair, no article text.

Reads the frozen run directories used by the paper and writes a public list of
document ids, titles, revision ids, source URLs and content hashes so anyone can
re-fetch exactly the same texts from Wikipedia. Refuses to overwrite.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from revision_coverage import verify_run  # noqa: E402

ROLES = {
    "runs/comparison_002": "primary",
    "runs/supplement_comparison_001_primary_ai_consistent": "primary",
    "runs/supplement_comparison_001_source_uncertain_diagnostic": "diagnostic",
    "runs/supplement_comparison_005_primary_ai_consistent": "primary",
    "runs/supplement_comparison_005_source_uncertain_diagnostic": "diagnostic",
    "runs/length_calibration_001": "calibration",
}

CALIBRATION_SOURCES = "runs/calibration_sources_002"


def rows_from_cases(cases, role, batch):
    rows = []
    for c in cases:
        old_rev, new_rev = c.get("old_revision"), c.get("new_revision")
        urls = c.get("source_urls") or []
        rows.append({"document_id": c["document_id"], "language": c["language"], "title": c.get("title"),
                     "role": role, "batch": batch, "size_band": c.get("size_band"),
                     "old_revision": old_rev, "new_revision": new_rev,
                     "old_url": urls[0] if urls else None, "new_url": urls[1] if len(urls) > 1 else None,
                     "source_sha256": c.get("source_sha256"), "topic_group": c.get("topic_group")})
    return rows


def collect(root: Path, folders=ROLES):
    rows, manifests = [], {}
    for folder, role in folders.items():
        path = root / folder
        if not path.exists():
            continue
        verify_run(path)
        manifests[folder] = digest((path / "manifest.json").read_bytes())
        cases_path = path / "cases.json"
        if cases_path.exists():
            rows.extend(rows_from_cases(read_json(cases_path), role, folder))
        else:  # calibration results bind the separate frozen source run by hash
            calib = read_json(path / "calibration.json")
            source_path = root / CALIBRATION_SOURCES
            verify_run(source_path)
            expected = read_json(path / "manifest.json").get("source_manifest_sha256")
            actual = digest((source_path / "manifest.json").read_bytes())
            if expected != actual:
                raise ValueError("Calibration source manifest does not match the frozen calibration run")
            source_cases = {
                c["document_id"]: c for c in read_json(source_path / "cases.json")
                if c.get("selected_for_split")
            }
            ids = calib.get("source_document_ids", [])
            if set(ids) != set(source_cases):
                raise ValueError("Calibration source identities do not match the frozen calibration run")
            rows.extend(rows_from_cases([source_cases[d] for d in ids], role, folder))
            manifests[CALIBRATION_SOURCES] = digest((source_path / "manifest.json").read_bytes())
    seen = {}
    for r in rows:
        if r["document_id"] in seen and seen[r["document_id"]] != r["role"]:
            raise ValueError(f"Document in two roles: {r['document_id']}")
        seen[r["document_id"]] = r["role"]
    rows.sort(key=lambda r: (r["role"], r["language"] or "", r["document_id"]))
    return rows, manifests


def render(rows):
    lines = ["# 论文基准文章清单", "",
             "每行一个修订对：文档 id、标题、新旧 revision id、来源 URL 与冻结正文表示的内容哈希。不含文章正文；revision id 用于复取来源版本，哈希用于核对重建后的正文表示。",
             "筛选在任何分块器运行前完成，不参考方法输出。", "",
             "| 角色 | 语言 | 文档 | 标题 | 幅度 | 旧 revision | 新 revision |", "| --- | --- | --- | --- | --- | ---: | ---: |"]
    lines += [f"| {r['role']} | {r['language'] or ''} | `{r['document_id']}` | {r['title'] or ''} | {r['size_band'] or ''} | "
              f"{r['old_revision'] or ''} | {r['new_revision'] or ''} |" for r in rows]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("reports/paper_benchmark_ids_001"), help="stem")
    args = parser.parse_args()
    md, js = args.output.with_suffix(".md"), args.output.with_suffix(".json")
    if md.exists() or js.exists():
        raise SystemExit("Output exists; historical reports are not overwritten")
    rows, manifests = collect(args.root)
    write_json(js, {"schema": "paper_benchmark_ids_v1", "documents": len(rows), "run_manifests_sha256": manifests,
                    "article_text_included": False, "rows": rows})
    md.write_text(render(rows), encoding="utf-8")
    print(f"{len(rows)} documents -> {md}")


if __name__ == "__main__":
    main()
