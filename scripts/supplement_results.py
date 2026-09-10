"""Document-balanced supplement results; source cohorts, failures and NA stay explicit."""

import argparse
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import evidence_found
from length_calibration import METHODS
from revision_coverage import verify_run

NAMES = {"fixed": "固定长度", "recursive": "优先按段落", "steadlith_projected": "按附近内容选切点（CDC）"}
LANGUAGES = {"zh": "中文", "en": "英文"}
BANDS = {"small": "小", "medium": "中", "large": "大", "extreme": "特大"}


def mean(values):
    return statistics.mean(values) if values else None


def document_scores(rows):
    """NA and failures never become zero; each article has the same weight."""
    grouped = defaultdict(list)
    for row in rows:
        if row["status"] == "success" and row["evidence_recall"] is not None:
            grouped[row["document_id"]].append(row["evidence_recall"])
    return {doc: statistics.mean(values) for doc, values in grouped.items()}


def interval(values, settings):
    value = {"documents": len(values), "mean": mean(values), "ci95": None,
             "unit": "original_document", "bootstrap_replicates": 0}
    if len(values) >= settings["minimum_documents_for_interval"]:
        rng = random.Random(settings["seed"])
        samples = sorted(statistics.mean(rng.choices(values, k=len(values)))
                         for _ in range(settings["bootstrap_replicates"]))
        value.update(ci95=[samples[49], samples[1949]], bootstrap_replicates=len(samples), seed=settings["seed"])
    else:
        value["ci_na_reason"] = "fewer_than_three_independent_documents"
    return value


def method_table(cases, work, retrieval, pool, language, band=None):
    ids = {c["document_id"] for c in cases if c["language"] == language and (band is None or c["size_band"] == band)}
    pool_ids = set(retrieval["pool_document_ids"][pool]) & ids
    out = []
    for method in METHODS:
        wr = [r for r in work if r["document_id"] in pool_ids and r["method"] == method and r["status"] == "success"]
        all_wr = [r for r in work if r["document_id"] in ids and r["method"] == method]
        qr = [r for r in retrieval["rows"] if r["pool"] == pool and r["method"] == method and r["document_id"] in ids]
        scores = document_scores(qr)
        initial = sum(r["workload"]["initial_input_tokens_estimated"] for r in wr)
        full = sum(r["workload"]["full_new_input_tokens_estimated"] for r in wr)
        miss = sum(r["workload"]["miss_input_tokens_estimated"] for r in wr)
        out.append({"pool": pool, "language": language, "size_band": band, "method": method,
                    "source_documents": len(ids), "pool_documents": len(pool_ids),
                    "chunk_failures_in_full_cohort": sum(r["status"] != "success" for r in all_wr),
                    "workload_documents": len(wr), "initial_input_tokens": initial if wr else None,
                    "full_new_input_tokens": full if wr else None, "update_miss_input_tokens": miss if wr else None,
                    "macro_recompute_fraction": mean([1-r["workload"]["saved_input_fraction"] for r in wr]),
                    "token_weighted_recompute_fraction": miss/full if full else None,
                    "new_document_balanced_chunk_p50": statistics.median([r["workload"]["new_chunk_tokens"]["p50"] for r in wr]) if wr else None,
                    "quality_documents": len(scores), "question_version_labels": len(qr),
                    "answerable_scored": sum(r["evidence_recall"] is not None for r in qr),
                    "found": sum(r["evidence_recall"] or 0 for r in qr),
                    "unanswerable_na": sum(not r["answerable"] for r in qr),
                    "retrieval_failed": sum(r["status"] != "success" for r in qr),
                    "macro_ai_evidence_recall": mean(list(scores.values())),
                    "incomplete_corpus": any(r["status"] != "success" for r in qr)})
    return out


def audit_retrieval(comparison, results, questions):
    cases = read_json(comparison / "cases.json")
    by_doc = {c["document_id"]: c for c in cases}
    qs = {q["id"]: q for q in questions}
    chunks, checks, misses = {}, 0, []
    for c in cases:
        for method in METHODS:
            data = read_json(comparison / "chunks" / f"{c['id']}--{method}.json")
            if data["row"]["status"] != "success":
                continue
            for side, parts in data["chunks"].items():
                if "".join(p["payload"] for p in parts) != c[side + "_text"]:
                    raise ValueError("Method does not cover the complete original text")
                for p in parts:
                    p.update(document_id=c["document_id"], version_id=str(c[side + "_revision"]),
                             retrieval_id=f"{c['id']}:{side}:{method}:{p['index']}")
                    if p["payload_sha256"] != digest(p["payload"]):
                        raise ValueError("Chunk payload hash mismatch")
                chunks[(c["document_id"], method, side)] = parts
            old_payloads = {p["payload"] for p in data["chunks"]["old"]}
            new_unique = {p["payload"]: p for p in data["chunks"]["new"]}
            miss = sum(p["input_tokens_with_special"] for payload, p in new_unique.items() if payload not in old_payloads)
            if miss != data["row"]["workload"]["miss_input_tokens_estimated"]:
                raise ValueError("Independent previous-version cache count disagrees")
    for row in results["rows"]:
        pool = set(results["pool_document_ids"][row["pool"]])
        if row["status"] != "success":
            if not row.get("missing_case_ids") or row["evidence_recall"] is not None:
                raise ValueError("Failed corpus must retain missing IDs and NA")
            continue
        c = by_doc[row["document_id"]]
        q = qs[row["question_id"]]
        side, method = row["side"], row["method"]
        selected = row["retrieved"]
        used = sum(p["input_tokens_with_special"] for p in selected)
        if used != row["tokens_used"] or used > 2048 or row["pool_documents"] != len(pool):
            raise ValueError("Retrieval token budget or corpus size mismatch")
        if len({p["retrieval_id"] for p in selected}) != len(selected):
            raise ValueError("Duplicate retrieved chunk")
        for p in selected:
            doc = p["document_id"]
            if doc not in pool:
                raise ValueError("Retrieved document outside frozen cohort pool")
            version_side = side if doc == c["document_id"] else "old"
            source = next((x for x in chunks[(doc, method, version_side)] if x["retrieval_id"] == p["retrieval_id"]), None)
            if source is None or any(source[k] != p[k] for k in p):
                raise ValueError("Retrieved span/version does not match actual chunk")
        found = evidence_found(selected, q["labels"][side], c["document_id"], str(c[side + "_revision"]))
        if (int(found) if found is not None else None) != row["evidence_recall"]:
            raise ValueError("Evidence result does not match retrieved original spans")
        checks += 1
        if row["pool"] == "common_success" and found is False:
            alternatives = []
            for evidence in q["labels"][side]["evidence_sets"]:
                required = [p for p in chunks[(c["document_id"], method, side)]
                            if any(max(a, x) < min(b, y) for a, b in evidence for x, y in p["source_spans"])]
                if not evidence_found(required, {"answerable": True, "evidence_sets": [evidence]}, c["document_id"], str(c[side + "_revision"])):
                    raise ValueError("Evidence cannot be covered by all matching source chunks")
                alternatives.append(sum(p["input_tokens_with_special"] for p in required))
            minimum = min(alternatives)
            misses.append({"document_id": c["document_id"], "title": c["title"], "language": c["language"],
                           "question_id": q["id"], "side": side, "method": method, "size_band": c["size_band"],
                           "answer_state": q["answer_state"], "direct_edit_related": q["direct_edit_related"],
                           "minimum_supporting_chunk_tokens": minimum, "budget_tokens": 2048,
                           "diagnosis": "required_chunks_exceed_budget" if minimum > 2048 else "supporting_chunks_not_selected_within_budget"})
    return {"checked_success_rows": checks, "budget_and_original_span_checks": "passed",
            "independent_workload_check": "passed", "misses": misses}


def summarize(plan_path, output):
    plan = read_json(plan_path)
    inputs = Path(plan["input_output"])
    verify_run(inputs)
    if digest(plan_path.read_bytes()) != read_json(inputs / "manifest.json")["plan_sha256"]:
        raise ValueError("Experiment plan changed after input freeze")
    workflow = read_json(inputs / "workflow.json")
    cohorts, manifests = {}, {}
    for name in workflow["cohorts"]:
        comparison = Path(plan["comparison_output_prefix"] + "_" + name)
        retrieval_path = Path(plan["retrieval_output_prefix"] + "_" + name)
        for folder in (comparison, retrieval_path):
            verify_run(folder)
            manifests[str(folder)] = digest((folder / "manifest.json").read_bytes())
        comp_manifest = read_json(comparison / "manifest.json")
        ret_manifest = read_json(retrieval_path / "manifest.json")
        if comp_manifest["settings"] != plan["method_settings"]:
            raise ValueError("Method parameters changed")
        if ret_manifest["comparison_manifest_sha256"] != manifests[str(comparison)]:
            raise ValueError("Retrieval evaluated a different comparison")
        questions = read_json(inputs / name / "questions.json")["questions"]
        if read_json(retrieval_path / "questions.json")["questions"] != questions:
            raise ValueError("Question labels changed")
        cases = read_json(comparison / "cases.json")
        if cases != read_json(inputs / name / "cases.json"):
            raise ValueError("Original input cases changed")
        work = read_json(comparison / "summary.json")["rows"]
        retrieval = read_json(retrieval_path / "results.json")
        table, by_size, paired, quality_strata, per_document, lengths = [], [], [], [], [], []
        common = set(retrieval["pool_document_ids"]["common_success"])
        for language in ("zh", "en"):
            if not any(c["language"] == language for c in cases):
                continue
            for pool in ("full", "common_success"):
                table.extend(method_table(cases, work, retrieval, pool, language))
            for band in BANDS:
                by_size.extend(method_table(cases, work, retrieval, "common_success", language, band))
            ids = sorted(c["document_id"] for c in cases if c["document_id"] in common and c["language"] == language)
            score = {m: document_scores([r for r in retrieval["rows"] if r["pool"] == "common_success"
                                        and r["language"] == language and r["method"] == m]) for m in METHODS}
            wr = {(r["document_id"], r["method"]): r for r in work if r["status"] == "success"}
            for baseline in ("fixed", "recursive"):
                for metric in ("recompute_input_fraction", "ai_evidence_recall"):
                    paired_ids = ids if metric == "recompute_input_fraction" else [d for d in ids if d in score[baseline] and d in score["steadlith_projected"]]
                    values = [(wr[(d, baseline)]["workload"]["saved_input_fraction"] - wr[(d, "steadlith_projected")]["workload"]["saved_input_fraction"])
                              if metric == "recompute_input_fraction" else score["steadlith_projected"][d] - score[baseline][d] for d in paired_ids]
                    paired.append({"language": language, "contrast": f"CDC minus {baseline}", "metric": metric,
                                   "pool": "common_success", "document_ids": paired_ids, **interval(values, plan["statistics"])})
            medians = [r["new_document_balanced_chunk_p50"] for r in table if r["pool"] == "common_success" and r["language"] == language]
            ratio = max(medians)/min(medians) if medians and all(medians) else None
            lengths.append({"language": language, "common_documents": len(ids), "new_chunk_median_max_min": ratio,
                            "within_15_percent": ratio <= 1.15 if ratio else None})
            qmap = {q["id"]: q for q in questions}
            for dimension, levels in (("answer_state", ("stable", "changed", "introduced", "removed")),
                                      ("direct_edit_related", (True, False))):
                for level in levels:
                    for method in METHODS:
                        rows = [r for r in retrieval["rows"] if r["pool"] == "common_success" and r["method"] == method
                                and r["language"] == language and qmap[r["question_id"]][dimension] == level]
                        scores = document_scores(rows)
                        quality_strata.append({"language": language, "method": method, "dimension": dimension, "level": level,
                                               "documents": len(scores), "labels": len(rows), "scored": sum(r["evidence_recall"] is not None for r in rows),
                                               "unanswerable_na": sum(not r["answerable"] for r in rows), "macro_recall": mean(list(scores.values()))})
        for c in cases:
            for method in METHODS:
                w = next(r for r in work if r["document_id"] == c["document_id"] and r["method"] == method)
                rows = [r for r in retrieval["rows"] if r["pool"] == "common_success" and r["method"] == method and r["document_id"] == c["document_id"]]
                per_document.append({"document_id": c["document_id"], "title": c["title"], "language": c["language"],
                                     "size_band": c["size_band"], "source_change_proxy": c["atom_edit_fraction"],
                                     "method": method, "status": w["status"], "error": w.get("error"),
                                     "common_success": c["document_id"] in common, "workload": w.get("workload"),
                                     "ai_recall": document_scores(rows).get(c["document_id"]),
                                     "ER": None, "UAF": None})
        cohorts[name] = {"documents": len(cases), "questions": len(questions), "version_labels": len(questions)*2,
                         "language_counts": dict(Counter(c["language"] for c in cases)), "common_documents": len(common),
                         "full_document_ids": [c["document_id"] for c in cases], "common_document_ids": sorted(common),
                         "tables": table, "by_size": by_size, "paired_differences": paired,
                         "quality_strata": quality_strata, "length_checks": lengths, "per_document": per_document,
                         "no_op_success_zero_miss": sum(r["no_op"]["status"] == "success" and r["no_op"]["miss_input_tokens_estimated"] == 0 for r in work),
                         "chunk_failures": [r for r in work if r["status"] != "success"],
                         "encoding": retrieval["encoding"], "retrieval_audit": audit_retrieval(comparison, retrieval, questions)}
    value = {"schema": "supplement_experiment_results_v1", "date": plan["date"], "protocol_version": "0.9", "metric_version": "0.2",
             "status": "exploratory_experiments_completed", "label_provenance": "ai_reviewed_not_human_gold", "human_gold": False,
             "human_reviews_generated": 0, "final_held_out_used": False, "method_settings": plan["method_settings"],
             "pool_policy": plan["pool_policy"], "cohorts": cohorts,
             "limitations": ["AI 标签未经完整人工验证；只测证据找回，不测生成回答质量。", "本批单独报告，不能将不同文档池的分数与旧批次或疑点组直接比较。",
                             "完整语料池保留 CDC 失败；共同成功子集不能代表失败文章。", "实际块长不一定匹配；不能据此宣布方法优劣。",
                             "自然文字对齐和中文位置问题未解决，正式 ER/UAF 保持 NA。", "仍缺原句搬移、更多答案改变及特大修改；百科之外和 KARA 未完成。",
                             "输入量节省不是实测更新耗时，向量缓存仅用于工程复跑。", "目的性开发样本与文档抽样区间只用于探索；不是最终留出集或确认性检验。"]}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "summary.json", value)
    write_json(output / "manifest.json", {"schema": "supplement_experiment_report_v1", "status": "success",
               "plan_sha256": digest(plan_path.read_bytes()), "input_manifests": manifests,
               "code_sha256": {"scripts/supplement_results.py": digest(Path(__file__).read_bytes())},
               "output_sha256": {"summary.json": digest((output / "summary.json").read_bytes())}})
    print({name: {"documents": c["documents"], "failures": len(c["chunk_failures"]),
                 "common_documents": c["common_documents"], "retrieval_misses": len(c["retrieval_audit"]["misses"])} for name, c in cohorts.items()})
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summarize(args.plan, args.output)
