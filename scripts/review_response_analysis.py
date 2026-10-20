"""Reviewer-requested sensitivity checks on the frozen paper results; no model calls or reruns.

Reads the frozen per-article summary (paper_summary_002) and the label spot checks. When given, it
also reads the hash-bound length-grid summary of basic_experiments_001 (Actions artifact) and the
archived source snapshots of the same run. It adds no labels, changes no frozen number, keeps NA
as NA and never overwrites an existing report.
"""
import argparse
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from paper_summary import CDC, DEFAULT_SEED, LANGUAGES, SIZE_BANDS, bootstrap_interval  # noqa: E402

METHODS = ("fixed", "recursive", CDC)
CONTRASTS = (("CDC minus fixed", CDC, "fixed"), ("CDC minus recursive", CDC, "recursive"),
             ("recursive minus fixed", "recursive", "fixed"))
LENGTH_LIMITS = (1.15, 1.10, 1.05)
TERMINATOR = re.compile(r"[.!?。！？]")


def pp(value):
    return None if value is None else round(100 * value, 2)


def interval_pp(values, seed):
    out = bootstrap_interval(values, seed)
    return {"documents": out["documents"], "mean_pp": pp(out["mean"]),
            "ci95_pp": [pp(v) for v in out["ci95"]] if out["ci95"] else None}


def primary_documents(summary):
    by_doc = defaultdict(dict)
    for row in summary["per_document"]:
        if row["role"] == "primary":
            by_doc[row["document_id"]][row["method"]] = row
    if any(set(rows) != set(METHODS) for rows in by_doc.values()):
        raise ValueError("Every primary article needs one row per method")
    return by_doc


def success_rates(summary):
    """Successful chunking runs out of attempted articles, per cohort, language and method."""
    out = {}
    for cohort, table in (("primary", summary["primary"]["table1_full"]),
                          ("diagnostic", summary["diagnostic"]["table_full"])):
        for t in table:
            out.setdefault(cohort, {}).setdefault(t["language"], {})[t["method"]] = {
                "attempted": t["documents"], "succeeded": t["documents"] - t["chunk_failures"],
                "failed": t["chunk_failures"]}
    return out


def cdc_failure_imputation(summary, seed):
    """Chinese CDC failures under several fill-in rules; 'exclude' must reproduce the frozen table."""
    by_doc = primary_documents(summary)
    ids = sorted(d for d, rows in by_doc.items() if rows["fixed"]["language"] == "zh")
    failed = [d for d in ids if by_doc[d][CDC]["status"] != "success"]
    ok = [d for d in ids if d not in failed]
    if any(by_doc[d][m]["status"] != "success" for d in ids for m in ("fixed", "recursive")):
        raise ValueError("Imputation assumes the two baselines succeeded on every Chinese article")
    value = {d: {m: by_doc[d][m]["recompute_fraction"] for m in METHODS} for d in ids}
    successful = [value[d][CDC] for d in ok]
    band_mean = {}
    for band in SIZE_BANDS:
        values = [value[d][CDC] for d in ok if by_doc[d][CDC]["size_band"] == band]
        if values:
            band_mean[band] = statistics.mean(values)
    rules = {
        "exclude_failures": None,
        "full_recomputation": lambda d: 1.0,
        "mean_of_successful_chinese_cdc": lambda d: statistics.mean(successful),
        "size_band_mean_of_successful_chinese_cdc": lambda d: band_mean[by_doc[d][CDC]["size_band"]],
        "same_article_recursive": lambda d: value[d]["recursive"],
        "same_article_fixed": lambda d: value[d]["fixed"],
        "same_article_max_of_baselines": lambda d: max(value[d]["fixed"], value[d]["recursive"]),
    }
    results = []
    for name, fill in rules.items():
        docs = ok if fill is None else ids
        filled = {d: {**value[d], CDC: value[d][CDC] if d in ok else fill(d)} for d in docs}
        results.append({
            "rule": name, "documents": len(docs),
            "mean_recompute_pp": {m: pp(statistics.mean(filled[d][m] for d in docs)) for m in METHODS},
            "paired_pp": {c: interval_pp([filled[d][a] - filled[d][b] for d in docs], seed)
                          for c, a, b in CONTRASTS if CDC in (a, b)}})
    frozen = {(t["contrast"]): t for t in summary["primary"]["table2_paired"]
              if t["language"] == "zh" and t["metric"] == "recompute_fraction"}
    for contrast, row in results[0]["paired_pp"].items():
        expected = frozen[contrast]
        if row["mean_pp"] != pp(expected["mean"]) or row["ci95_pp"] != [pp(v) for v in expected["ci95"]]:
            raise ValueError("Excluding failures must reproduce the frozen paired table")
    return {
        "language": "zh", "failed_documents": failed, "seed": seed,
        "failed_document_baselines_pp": {
            m: pp(statistics.mean(value[d][m] for d in failed)) for m in ("fixed", "recursive")},
        "successful_document_baselines_pp": {
            m: pp(statistics.mean(value[d][m] for d in ok)) for m in ("fixed", "recursive")},
        "failed_document_baseline_recall": {
            m: [by_doc[d][m]["evidence_recall_full"] for d in failed] for m in ("fixed", "recursive")},
        "size_band_means_pp": {b: pp(v) for b, v in band_mean.items()},
        "rules": results,
        "note": "Imputed values are sensitivity scenarios, not measurements; CDC recall stays NA."}


def per_article_length_matching(summary, seed):
    """Post-hoc subsets by per-article new-version median chunk length; selection ignores outcomes."""
    by_doc = primary_documents(summary)
    out = {}
    for language in LANGUAGES:
        ids = sorted(d for d, rows in by_doc.items()
                     if rows["fixed"]["language"] == language and rows["fixed"]["common_success"])
        p50 = {d: {m: by_doc[d][m]["chunk_p50"] for m in METHODS} for d in ids}
        ratio = {d: max(p50[d].values()) / min(p50[d].values()) for d in ids}
        subsets = []
        for limit in (None, *LENGTH_LIMITS):
            docs = [d for d in ids if limit is None or ratio[d] <= limit]
            row = {"max_min_ratio_limit": limit, "documents": len(docs)}
            if docs:
                row["mean_recompute_pp"] = {
                    m: pp(statistics.mean(by_doc[d][m]["recompute_fraction"] for d in docs)) for m in METHODS}
                row["paired_pp"] = {c: interval_pp([by_doc[d][a]["recompute_fraction"]
                                                    - by_doc[d][b]["recompute_fraction"] for d in docs], seed)
                                    for c, a, b in CONTRASTS}
            subsets.append(row)
        out[language] = {
            "documents": len(ids),
            "ratio_quartiles": [round(q, 3) for q in statistics.quantiles(ratio.values(), n=4)],
            "longest_method": dict(Counter(max(METHODS, key=lambda m: p50[d][m]) for d in ids)),
            "shortest_method": dict(Counter(min(METHODS, key=lambda m: p50[d][m]) for d in ids)),
            "subsets": subsets}
    return out


def grid_length_matching(grid_summary_path, expected_sha256):
    """Stricter length gates on the frozen 6x6x6 grid (12 English, 5 Chinese primary articles)."""
    if digest(grid_summary_path.read_bytes()) != expected_sha256:
        raise ValueError("Grid summary does not match the hash recorded in basic_experiments_001")
    grid = read_json(grid_summary_path)
    out = []
    for group in grid["groups"]:
        triples = group["all_triples"]
        if sum(t["length_matched_both_versions"] for t in triples) != group["matched_triples"]:
            raise ValueError("Recorded 1.15 gate does not match the triples")
        by_target = defaultdict(dict)
        for t in triples:
            for m in METHODS:
                by_target[m][t["targets"][m]] = t["mean_recompute_fraction"][m]
        gates = []
        for limit in LENGTH_LIMITS:
            chosen = [t for t in triples if max(t["old_length_ratio"], t["new_length_ratio"]) <= limit]
            rec = [t["mean_recompute_fraction"] for t in chosen]
            gates.append({
                "max_min_ratio_limit": limit, "conditions": len(chosen),
                "targets": [[t["targets"][m] for m in METHODS] for t in chosen],
                "cdc_minus_fixed_pp": [pp(min(r[CDC] - r["fixed"] for r in rec)),
                                       pp(max(r[CDC] - r["fixed"] for r in rec))] if rec else None,
                "recursive_minus_fixed_pp": [pp(min(r["recursive"] - r["fixed"] for r in rec)),
                                             pp(max(r["recursive"] - r["fixed"] for r in rec))] if rec else None,
                "fixed_highest": sum(max(r, key=r.get) == "fixed" for r in rec),
                "fixed_above_recursive": sum(r["fixed"] > r["recursive"] for r in rec),
                "fixed_above_cdc": sum(r["fixed"] > r[CDC] for r in rec)})
        span = {m: [pp(min(v.values())), pp(max(v.values()))] for m, v in by_target.items()}
        out.append({
            "cohort": group["cohort"], "language": group["language"],
            "documents": len(group["sweep_common_document_ids"]), "conditions": len(triples),
            "recompute_range_over_targets_pp": span,
            "by_target_pp": {m: {str(k): pp(v) for k, v in sorted(by_target[m].items())} for m in METHODS},
            "fixed_minimum_above_maximum": {m: span["fixed"][0] > span[m][1] for m in ("recursive", CDC)},
            "gates": gates,
            "interpretation": "Grid settings are sensitivity conditions, not independent samples."})
    return out


def recursive_rule_profile(sources, tokenizer_path, tokenizer_sha256, target=400):
    """How often each recursive level fires on the archived snapshots of the grid articles."""
    from chunking_pilot import TokenMeter, recursive_spans
    from simplewiki_pilot import WIKI_END_SECTIONS, canonical
    from tokenizers import Tokenizer

    if digest(tokenizer_path.read_bytes()) != tokenizer_sha256:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))
    stats = {language: Counter() for language in LANGUAGES}
    for path in sorted((sources / "source_rows").glob("*.json")):
        row = read_json(path)
        folder, = (sources / "raw").glob(row["document_id"] + "-*")
        old_id, new_id = folder.name.split("-")[-2:]
        texts = [canonical(read_json(folder / f"{rid}-parse.json")["parse"]["text"], WIKI_END_SECTIONS)[0]
                 for rid in (old_id, new_id)]
        s = stats[row["language"]]
        s["documents"] += 1
        s["versions_matching_frozen_hash"] += sum(digest(t) == h for t, h in zip(texts, row["source_sha256"]))
        for text in texts:
            s["versions"] += 1
            s["single_newlines"] += len(re.findall(r"(?<!\n)\n(?!\n)", text))
            for m in TERMINATOR.finditer(text):
                following = text[m.end():m.end() + 1]
                if following and following != "\n":
                    s["terminators_inside_blocks"] += 1
                    s["terminators_followed_by_whitespace"] += following.isspace()
            blocks = text.split("\n\n")
            s["blocks"] += len(blocks)
            s["blocks_over_target"] += sum(meter.count(b) > target for b in blocks)
            spans = recursive_spans(text, meter, target)
            s["chunks"] += len(spans)
            s["chunks_ending_at_block_boundary"] += sum(end == len(text) or text[end - 2:end] == "\n\n"
                                                        for _, end in spans)
    return {"target": target, "by_language": {k: dict(v) for k, v in stats.items()},
            "note": "Re-rendered snapshots of the frozen grid revisions; counts describe rule usage only."}


def label_sensitivity(summary, spot_check_paths):
    by_doc = primary_documents(summary)
    articles = {}
    for language in LANGUAGES:
        ids = sorted(d for d, rows in by_doc.items()
                     if rows["fixed"]["language"] == language and rows["fixed"]["common_success"])
        recall = {d: tuple(by_doc[d][m]["evidence_recall_common"] for m in METHODS) for d in ids}
        if any(v is None for values in recall.values() for v in values):
            raise ValueError("Common-success articles must have recall for every method")
        articles[language] = {
            "documents": len(ids),
            "all_methods_full_recall": sum(all(v == 1 for v in r) for r in recall.values()),
            "methods_differ": sorted(d for d, r in recall.items() if len(set(r)) > 1),
            "same_partial_recall": sorted(d for d, r in recall.items() if len(set(r)) == 1 and r[0] < 1),
            "single_label_weight_pp": [pp(1 / (len(ids) * 4)), pp(1 / len(ids))]}
    audits = []
    for path in spot_check_paths:
        report = read_json(path)
        audits.append({"report": str(path), "seed": report["seed"], "population": report["population"],
                       **{k: report["overall"][k] for k in ("items", "yes", "no", "uncertain")},
                       "by_answerable": report["by_answerable"],
                       "disagreements": [d["id"] for d in report["disagreements"]]})
    total = {k: sum(a[k] for a in audits) for k in ("items", "yes", "no", "uncertain")}
    unanswerable_no = sum(a["by_answerable"].get("unanswerable", {}).get("no", 0) for a in audits)
    return {"articles": articles, "audits": audits, "audit_total": total,
            "audit_disagreements_on_unanswerable_labels": unanswerable_no,
            "note": "Single-annotator labels: no inter-annotator agreement exists. Audits report agreement "
                    "rates only; no label is modified and no retrieval is rerun."}


def markdown(report):
    imp = report["cdc_failure_imputation"]
    lines = ["# 审稿意见复核分析 001", "",
             "只读冻结的 `paper_summary_002`、标签抽查报告，以及与 `basic_experiments_001` 记录 hash 一致的块长网格；"
             "不调用模型、不重跑分块或检索、不修改标签。插补值是敏感性情景，不是测量结果。", "",
             "## 1. CDC 成功率与失败插补（审稿人 1c、2-2）", ""]
    for cohort, langs in report["success_rates"].items():
        for language, methods in langs.items():
            cells = ", ".join(f"{m} {v['succeeded']}/{v['attempted']}" for m, v in methods.items())
            lines.append(f"- {cohort} / {language}：{cells}")
    lines += ["", f"失败的 4 篇中文文章在 fixed / recursive 下平均重算 "
              f"{imp['failed_document_baselines_pp']['fixed']}% / {imp['failed_document_baselines_pp']['recursive']}%，"
              f"其余 58 篇为 {imp['successful_document_baselines_pp']['fixed']}% / "
              f"{imp['successful_document_baselines_pp']['recursive']}%；两基线在这 4 篇上的找回率均为 1。", "",
              "| 规则 | 篇数 | CDC 均值 | CDC−fixed [95% CI] | CDC−recursive [95% CI] |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for r in imp["rules"]:
        cf, cr = r["paired_pp"]["CDC minus fixed"], r["paired_pp"]["CDC minus recursive"]
        lines.append(f"| {r['rule']} | {r['documents']} | {r['mean_recompute_pp'][CDC]} | "
                     f"{cf['mean_pp']} [{cf['ci95_pp'][0]}, {cf['ci95_pp'][1]}] | "
                     f"{cr['mean_pp']} [{cr['ci95_pp'][0]}, {cr['ci95_pp'][1]}] |")
    lines += ["", "## 2. 更严格的块长匹配（审稿人 2-1）", ""]
    for g in report.get("grid_length_matching") or []:
        lines.append(f"**网格 {g['cohort']} / {g['language']}（{g['documents']} 篇）**：各方法在 6 档参数上的重算范围 "
                     + "，".join(f"{m} {v[0]}–{v[1]}%" for m, v in g["recompute_range_over_targets_pp"].items()))
        for gate in g["gates"]:
            if gate["conditions"]:
                lines.append(f"- 新旧版块长比 ≤{gate['max_min_ratio_limit']}：{gate['conditions']} 组；CDC−fixed "
                             f"{gate['cdc_minus_fixed_pp'][0]} 至 {gate['cdc_minus_fixed_pp'][1]}，recursive−fixed "
                             f"{gate['recursive_minus_fixed_pp'][0]} 至 {gate['recursive_minus_fixed_pp'][1]} 个百分点；"
                             f"fixed 最高 {gate['fixed_highest']} 组，高于 recursive {gate['fixed_above_recursive']} 组")
            else:
                lines.append(f"- 新旧版块长比 ≤{gate['max_min_ratio_limit']}：0 组")
        lines.append("")
    for language, block in report["per_article_length_matching"].items():
        lines.append(f"**主组逐篇 {language}（事后按逐篇新版中位块长筛选）**：最长方法 {block['longest_method']}；"
                     f"最短方法 {block['shortest_method']}")
        for s in block["subsets"]:
            if s["documents"] >= 3:
                cf, rf = s["paired_pp"]["CDC minus fixed"], s["paired_pp"]["recursive minus fixed"]
                lines.append(f"- 比值 ≤{s['max_min_ratio_limit'] or '不限'}：{s['documents']} 篇；CDC−fixed {cf['mean_pp']} "
                             f"[{cf['ci95_pp'][0]}, {cf['ci95_pp'][1]}]，recursive−fixed {rf['mean_pp']} "
                             f"[{rf['ci95_pp'][0]}, {rf['ci95_pp'][1]}]")
            else:
                lines.append(f"- 比值 ≤{s['max_min_ratio_limit']}：{s['documents']} 篇，不足 3 篇不给区间")
        lines.append("")
    rules = report.get("recursive_rule_profile")
    if rules:
        lines += ["## 3. 递归切分规则的实际触发（审稿人 1b）", ""]
        for language, s in rules["by_language"].items():
            lines.append(f"- {language}：{s['versions']} 个版本、{s['blocks']} 个块，其中 {s['blocks_over_target']} 个超过 "
                         f"{rules['target']}；块内句末标点 {s['terminators_inside_blocks']} 个，后接空白 "
                         f"{s['terminators_followed_by_whitespace']} 个；{s['chunks']} 个递归块中 "
                         f"{s['chunks_ending_at_block_boundary']} 个在块边界结束；单换行 {s['single_newlines']} 处；"
                         f"与冻结 hash 一致的版本 {s['versions_matching_frozen_hash']}/{s['versions']}")
        lines.append("")
    lab = report["label_sensitivity"]
    lines += ["## 4. 标签误差的影响范围（审稿人 2-3）", ""]
    for language, a in lab["articles"].items():
        lines.append(f"- {language}：{a['documents']} 篇共同成功文章中 {a['all_methods_full_recall']} 篇三法全部找回；"
                     f"三法找回率不同的文章 {len(a['methods_differ'])} 篇；三法相同但未全找回 {len(a['same_partial_recall'])} 篇；"
                     f"单个标签占语言均值 {a['single_label_weight_pp'][0]}–{a['single_label_weight_pp'][1]} 个百分点")
    t = lab["audit_total"]
    lines += [f"- 抽查合计 {t['items']} 项：同意 {t['yes']}、不同意 {t['no']}、不确定 {t['uncertain']}；"
              f"不同意项中 {lab['audit_disagreements_on_unanswerable_labels']} 项是不可回答标签。", "",
              "单标注者标签没有标注者间一致性；抽查只报告一致率，不改标签、不重跑检索。", ""]
    return "\n".join(lines)


def run(summary_path, spot_checks, output, grid_summary=None, basic_experiments=None,
        sources=None, tokenizer=None, tokenizer_config=None, seed=DEFAULT_SEED):
    json_path, md_path = output.with_suffix(".json"), output.with_suffix(".md")
    if json_path.exists() or md_path.exists():
        raise ValueError("Report already exists; use a new number")
    summary = read_json(summary_path)
    report = {
        "schema": "review_response_analysis_v1", "seed": seed, "metric_version": summary["metric_version"],
        "inputs_sha256": {str(p): digest(p.read_bytes()) for p in (summary_path, *spot_checks)},
        "model_calls": False, "experiments_rerun": False, "labels_modified": False,
        "success_rates": success_rates(summary),
        "cdc_failure_imputation": cdc_failure_imputation(summary, seed),
        "per_article_length_matching": per_article_length_matching(summary, seed),
        "label_sensitivity": label_sensitivity(summary, spot_checks)}
    if grid_summary:
        expected = read_json(basic_experiments)["complete_measurements_summary_sha256"]
        report["grid_length_matching"] = grid_length_matching(grid_summary, expected)
        report["inputs_sha256"]["grid_summary"] = expected
    if sources:
        config = read_json(tokenizer_config)
        report["recursive_rule_profile"] = recursive_rule_profile(sources, tokenizer, config["tokenizer"]["sha256"])
    write_json(json_path, report)
    md_path.write_text(markdown(report), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("reports/paper_summary_002.json"))
    parser.add_argument("--spot-check", type=Path, action="append",
                        help="label spot-check report; default: label_spot_check_001 and 002")
    parser.add_argument("--grid-summary", type=Path, help="basic_lengths_001/summary.json from artifact 10268978420")
    parser.add_argument("--basic-experiments", type=Path, default=Path("reports/basic_experiments_001.json"))
    parser.add_argument("--sources", type=Path, help="basic_sources_001 folder from the same artifact")
    parser.add_argument("--tokenizer", type=Path, help="pinned BGE-M3 tokenizer.json")
    parser.add_argument("--tokenizer-config", type=Path, default=Path("configs/wikipedia_bilingual_001.json"))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=Path("reports/review_response_001"))
    args = parser.parse_args()
    if args.sources and not args.tokenizer:
        parser.error("--sources needs --tokenizer")
    spot_checks = args.spot_check or [Path("reports/label_spot_check_001.json"),
                                      Path("reports/label_spot_check_002.json")]
    run(args.summary, spot_checks, args.output, args.grid_summary, args.basic_experiments,
        args.sources, args.tokenizer, args.tokenizer_config, args.seed)
    print(args.output.with_suffix(".md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
