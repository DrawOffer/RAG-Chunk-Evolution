"""Summarize frozen development runs, paired uncertainty, and the small human handoff."""

import argparse
import random
import statistics
from collections import defaultdict
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from length_calibration import METHODS
from revision_coverage import verify_run


def paired_interval(values, seed=20260908):
    if not values:
        return {"documents": 0, "mean": None, "ci95": None}
    rng = random.Random(seed)
    sampled = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(2000))
    return {"documents": len(values), "mean": statistics.mean(values),
            "ci95": [sampled[49], sampled[1949]], "bootstrap_replicates": 2000,
            "seed": seed, "unit": "original_document_with_all_versions_and_questions",
            "scope": "exploratory_draft_not_significance_or_noninferiority_test"}


def summarize(root, comparison, retrieval, coverage, output):
    for folder in (comparison, retrieval, coverage):
        verify_run(folder)
    method_data = read_json(comparison / "summary.json")
    result = read_json(retrieval / "results.json")
    controls = read_json(coverage / "coverage.json")
    common = set(result["pool_document_ids"]["common_success"])
    work = {(r["document_id"], r["method"]): r for r in method_data["rows"] if r["status"] == "success"}
    quality = defaultdict(list)
    for row in result["rows"]:
        if row["pool"] == "common_success" and row["evidence_recall"] is not None:
            quality[(row["document_id"], row["method"])].append(row["evidence_recall"])
    quality = {k: statistics.mean(v) for k, v in quality.items()}
    table, differences = [], []
    for lang in ("zh", "en"):
        ids = sorted(d for d in common if work[(d, "fixed")]["language"] == lang)
        for method in METHODS:
            full = [r for r in method_data["rows"] if r["method"] == method and r["language"] == lang]
            table.append({"method": method, "language": lang, "documents": len(full),
                          "failures": sum(r["status"] != "success" for r in full), "common_documents": len(ids),
                          "saved_fraction": statistics.mean(work[(d, method)]["workload"]["saved_input_fraction"] for d in ids),
                          "draft_recall": statistics.mean(quality[(d, method)] for d in ids)})
        for baseline in ("fixed", "recursive"):
            for metric in ("saved_input_fraction", "draft_evidence_recall"):
                values = [(work[(d, "steadlith_projected")]["workload"][metric]-work[(d, baseline)]["workload"][metric])
                          if metric == "saved_input_fraction" else quality[(d, "steadlith_projected")]-quality[(d, baseline)]
                          for d in ids]
                differences.append({"language": lang, "contrast": f"CDC minus {baseline}", "metric": metric,
                                    "pool": "common_success", **paired_interval(values)})
    regression = [{"method": m, "success": sum(r["status"] == "success" for c in controls["cases"] for r in c["results"] if r["method"] == m),
                   "failed": sum(r["status"] != "success" for c in controls["cases"] for r in c["results"] if r["method"] == m)} for m in METHODS]
    length_ratios = {}
    for lang in ("zh", "en"):
        medians = [r["median_document_chunk_p50"] for r in method_data["summaries"] if r["language"] == lang]
        length_ratios[lang] = {"max_min": max(medians)/min(medians), "within_15_percent": max(medians)/min(medians) <= 1.15}
    value = {"schema": "comparison_delivery_v1", "scope": "development_only_not_human_gold",
             "sources": {"documents": method_data["documents"], "zh": method_data["language_counts"]["zh"],
                         "en": method_data["language_counts"]["en"], "topic_groups": method_data["topic_groups"],
                         "calibration_documents": 6, "bands": method_data["source_band_counts"]},
             "coverage": {"cases": len(controls["cases"]), "independent_documents": controls["independent_documents"], "methods": regression},
             "retrieval": {"status": "completed", "questions": result["questions"], "common_documents": len(common),
                           "note": f"已用固定模型找答案依据。完整语料保留失败，三种方法在共同的 {len(common)} 篇文章上另作对照。"},
             "comparisons": table, "paired_differences": differences, "comparison_length_ratios": length_ratios,
             "findings": ["以前的切块超限已处理；但所测 CDC 仍无法处理部分没有空格的中文长段落。",
                          "新文章已实际运行切分和检索。较少重算不等于已经证明检索效果不下降。",
                          "你不需要核对所有测试案例。先确认下面这批问题与原文的关系，再继续下一批。"],
             "limitations": ["完成 52 个问题的逐版人工核验；当前 6 项只是第一小批，不能代表全部审核完成。",
                             "完成自然修订的独立对齐抽查，解决中文位置计量限制；正式编辑量和更新放大率仍保留 NA。",
                             "校准集上块长接近，但新文章上仍有约 17%–19% 的中位块长差异，不能直接解释为算法优势。",
                             "当前问题多为容易定位的局部事实，中文结果接近满分；仍缺答案改变、消失等更难情况的充分验证。",
                             "真实大改动样本仍少、特大改动未补齐，图片、表格和公式不在本轮正文范围。",
                             "KARA 已做接入探查，原生分块不直接满足共同原文与计量要求，尚未完成可比适配或质量比较。"],
             "human_reviews_generated": 0, "human_batch": "configs/comparison_review_001.json"}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "summary.json", value)
    write_json(output / "manifest.json", {"schema": "comparison_delivery_build_v1", "status": "success",
        "input_manifests": {str(f): digest((f / "manifest.json").read_bytes()) for f in (comparison, retrieval, coverage)},
        "code_sha256": {"scripts/comparison_delivery.py": digest(Path(__file__).read_bytes())},
        "output_sha256": {"summary.json": digest((output / "summary.json").read_bytes())}, "human_reviews_generated": 0})
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--retrieval", type=Path, required=True)
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summarize(Path(__file__).resolve().parents[1], args.comparison, args.retrieval, args.coverage, args.output)
