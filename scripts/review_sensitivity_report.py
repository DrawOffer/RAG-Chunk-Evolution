"""Render the review-response cost grid (review_sensitivity_grid_001) into a report; no reruns.

Reads only the run folder written by `scripts/review_sensitivity.py grid` and its plan. The summary
hash must equal the one recorded in the run manifest, the plan hash must equal the manifest's plan
hash, and row files are re-hashed and recounted when present. The grid measures cost only: no model
call, retrieval or label. Every number that the paper or the response letter cites from this grid is
listed with its JSON source key. NA and failures stay visible; an existing report is never overwritten.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402

CDC = "steadlith_projected"
METHODS = ("fixed", "recursive", CDC)
NAME = {"fixed": "fixed", "recursive": "recursive", CDC: "CDC"}
FIXED_CONTRASTS = ("CDC minus fixed", "recursive minus fixed")
CONTENT = "CDC minus recursive"
CONTRASTS = (*FIXED_CONTRASTS, CONTENT)
COHORTS = ("primary", "diagnostic")
LANGUAGES = ("zh", "en")
CAVEATS = [
    "Cost only: recompute fraction under byte-identical reuse; no embedding model, retrieval or label was used.",
    "Bootstrap intervals are computed per condition over articles; conditions share articles and targets, are "
    "not independent, and no multiplicity correction is applied. They are sensitivity conditions, not "
    "significance tests.",
    "A group's grid uses only articles that succeeded for every chunker at every target; Chinese articles on "
    "which CDC failed at any target are excluded from the whole grid of their group, and the failures stay NA.",
    "Targets were not retuned on these results; the frozen parameters and frozen tables are unchanged.",
    "The overlap variant changes only fixed-size chunking (64-token overlap at the frozen 304-token target); "
    "recursive and CDC stay at their frozen settings.",
    "Primary and source-diagnostic cohorts are reported separately and are never pooled.",
]


def pp(value, digits=1):
    return None if value is None else round(100 * value, digits)


def span_pp(values):
    return None if values is None else [pp(values[0]), pp(values[1])]


def signed(value):
    return "NA" if value is None else f"{value:+.1f}".replace("-", "−")


def signed_span(values):
    return "NA" if values is None else f"{signed(values[0])} to {signed(values[1])}"


def plain_span(values):
    return "NA" if values is None else f"{values[0]:.1f}–{values[1]:.1f}"


def interval(paired):
    """Mean and 95% interval in percentage points from a summary 'paired' entry."""
    ci = paired.get("ci95")
    return {"mean_pp": pp(paired["mean"]), "ci95_pp": [pp(v) for v in ci] if ci else None}


def show(item):
    ci = item["ci95_pp"]
    return f"{signed(item['mean_pp'])} [{signed(ci[0])}, {signed(ci[1])}]" if ci else signed(item["mean_pp"])


def where(container, cohort, language):
    return f"summary.{container}[cohort={cohort},language={language}]"


# ------------------------------------------------------------------ inputs
def load_run(run, plan_path):
    manifest_path, summary_path = run / "manifest.json", run / "summary.json"
    manifest = read_json(manifest_path)
    if manifest.get("status") != "success":
        raise ValueError("Grid run did not finish successfully")
    summary_sha = digest(summary_path.read_bytes())
    if summary_sha != manifest["output_sha256"]["summary.json"]:
        raise ValueError("Grid summary does not match the hash recorded in the run manifest")
    plan_sha = digest(plan_path.read_bytes())
    if plan_sha != manifest["plan_sha256"]:
        raise ValueError("Plan does not match the hash recorded in the run manifest")
    if any(manifest.get(k) for k in ("model_called", "labels_read", "human_gold", "final_held_out_used")):
        raise ValueError("Grid run must not call a model, read labels, claim human gold or use final held-out")
    summary = read_json(summary_path)
    expected_rows = {k: v for k, v in manifest["output_sha256"].items() if k.startswith("rows/")}
    present = {k: v for k, v in expected_rows.items() if (run / k).exists()}
    statuses = Counter()
    failed = set()
    for relative, expected in sorted(present.items()):
        data = (run / relative).read_bytes()
        if digest(data) != expected:
            raise ValueError(f"Grid row changed: {relative}")
        row = read_json(run / relative)
        statuses[row["status"]] += 1
        if row["status"] != "success":
            failed.add((row["document_id"], row["method"], row["target"]))
    rows = {"recorded": len(expected_rows), "verified": len(present), "statuses": dict(statuses)}
    if len(present) == len(expected_rows):
        recorded = {(f["document_id"], f["method"], f["target"]) for f in summary["failures"]}
        if failed != recorded or len(expected_rows) != summary["rows"] \
                or statuses["success"] != summary["successes"]:
            raise ValueError("Row files disagree with the summary's failure list or counts")
        rows["failures_match_summary"] = True
    inputs = {"run": str(run), "plan": str(plan_path), "plan_sha256": plan_sha,
              "summary_sha256": summary_sha, "manifest_sha256": digest(manifest_path.read_bytes()),
              "grid_schema": manifest["schema"], "summary_schema": summary["schema"],
              "grid_code_sha256": manifest["code_sha256"],
              "renderer_sha256": {"scripts/review_sensitivity_report.py": digest(Path(__file__).read_bytes())},
              "rows": rows}
    flags = {k: manifest[k] for k in ("status", "model_called", "labels_read", "human_gold", "final_held_out_used")}
    return manifest, summary, read_json(plan_path), inputs, flags


# ------------------------------------------------------------------ analysis
def failure_table(summary, targets):
    group_of = {d: (g["cohort"], g["language"]) for g in summary["groups"] for d in g["attempted_document_ids"]}
    if {f["document_id"] for f in summary["failures"]} - set(group_of):
        raise ValueError("Failure for an article outside every group")
    counts = Counter((*group_of[f["document_id"]], f["method"], f["target"]) for f in summary["failures"])
    docs = {}
    for f in summary["failures"]:
        docs.setdefault(group_of[f["document_id"]], set()).add(f["document_id"])
    rows = []
    for (cohort, language, method), _ in sorted(Counter(k[:3] for k in counts).items()):
        by_target = {str(t): counts.get((cohort, language, method, t), 0) for t in targets}
        rows.append({"cohort": cohort, "language": language, "method": method, "by_target": by_target,
                     "articles_with_any_failure": len(docs[cohort, language])})
    return {"total": len(summary["failures"]),
            "error_types": dict(Counter(f["error"].split(":")[0] for f in summary["failures"])),
            "methods": dict(Counter(f["method"] for f in summary["failures"])),
            "by_group": rows,
            "articles": {f"{c}/{lang}": sorted(v) for (c, lang), v in sorted(docs.items())}}


def failures_by_target(failures, plan, cohort, language, method=CDC):
    row = next((r for r in failures["by_group"]
                if (r["cohort"], r["language"], r["method"]) == (cohort, language, method)), None)
    return {str(t): (row["by_target"].get(str(t), 0) if row else 0) for t in plan["sensitivity"]["targets"]}


def gate_block(gate, gates):
    triples = []
    for t in gate["triples"]:
        triples.append({
            "targets": {m: t["targets"][m] for m in METHODS},
            "old_length_ratio": round(t["old_length_ratio"], 3), "new_length_ratio": round(t["new_length_ratio"], 3),
            "within_gates": [g for g in gates if max(t["old_length_ratio"], t["new_length_ratio"]) <= g],
            "mean_recompute_pp": {m: pp(t["mean_recompute_fraction"][m]) for m in METHODS},
            "paired_pp": {c: interval(t["paired"][c]) for c in CONTRASTS}})
    below = sum(t["paired"][c]["ci95"] is not None and t["paired"][c]["ci95"][1] < 0
                for t in gate["triples"] for c in FIXED_CONTRASTS)
    if below != gate["fixed_contrasts_with_ci_below_zero"] or 2 * len(triples) != gate["fixed_contrasts"]:
        raise ValueError("Recorded interval counts disagree with the triples")
    rec = [t["mean_recompute_fraction"] for t in gate["triples"]]
    if sum(max(r, key=r.get) == "fixed" for r in rec) != gate["fixed_highest"]:
        raise ValueError("Recorded fixed-highest count disagrees with the triples")
    content = [t["paired"][CONTENT]["ci95"] for t in gate["triples"]]
    return {
        "gate": gate["gate"], "conditions": gate["conditions"], "fixed_highest": gate["fixed_highest"],
        "fixed_above_recursive": gate["fixed_above_recursive"], "fixed_above_cdc": gate["fixed_above_cdc"],
        "cdc_minus_fixed_range_pp": span_pp(gate["cdc_minus_fixed_range"]),
        "recursive_minus_fixed_range_pp": span_pp(gate["recursive_minus_fixed_range"]),
        "cdc_minus_recursive_range_pp": span_pp(gate["cdc_minus_recursive_range"]),
        "fixed_contrasts": gate["fixed_contrasts"], "fixed_contrasts_with_ci_below_zero": below,
        "fixed_contrasts_with_ci_including_zero": sum(
            t["paired"][c]["ci95"] is not None and t["paired"][c]["ci95"][0] <= 0 <= t["paired"][c]["ci95"][1]
            for t in gate["triples"] for c in FIXED_CONTRASTS),
        "fixed_contrasts_with_ci_not_below_zero": [
            {"targets": t["targets"], "contrast": c, **t["paired_pp"][c]} for t in triples for c in FIXED_CONTRASTS
            if t["paired_pp"][c]["ci95_pp"] is None or not t["paired_pp"][c]["ci95_pp"][1] < 0],
        "cdc_minus_recursive_ci": {"above_zero": sum(ci is not None and ci[0] > 0 for ci in content),
                                   "below_zero": sum(ci is not None and ci[1] < 0 for ci in content),
                                   "including_zero": sum(ci is not None and ci[0] <= 0 <= ci[1] for ci in content),
                                   "no_interval": sum(ci is None for ci in content)},
        "triples": triples}


def group_block(group, plan):
    targets = plan["sensitivity"]["targets"]
    per = {(s["method"], s["target"]): s for s in group["per_setting"]}
    gates = [g["gate"] for g in group["gates"]]
    ranges = group["recompute_range_over_targets"]
    if group["gates"][0]["conditions"] != group["matched_triples"]:
        raise ValueError("The 1.15 gate must equal the recorded matched-triple count")
    return {
        "cohort": group["cohort"], "language": group["language"],
        "attempted": len(group["attempted_document_ids"]),
        "common_across_targets": len(group["sweep_common_document_ids"]),
        "excluded_document_ids": group["sweep_excluded_document_ids"],
        "by_target": {m: {str(t): {"mean_recompute_pp": pp(per[m, t]["mean_recompute_fraction"]),
                                   "new_chunk_p50": per[m, t]["new_chunk_p50"],
                                   "old_chunk_p50": per[m, t]["old_chunk_p50"],
                                   "documents": per[m, t]["documents"]} for t in targets} for m in METHODS},
        "recompute_range_over_targets_pp": {m: span_pp(ranges[m]) for m in METHODS} if ranges else None,
        "fixed_minimum_above_maximum": group["fixed_minimum_above_maximum"],
        "conditions_total": len(group["all_triples"]),
        "gates": [gate_block(g, gates) for g in group["gates"]]}


def overlap_block(item):
    paired = item["paired"]
    return {"cohort": item["cohort"], "language": item["language"], "documents": item["documents"],
            "overlap_successes": item["overlap_successes"], "overlap_failures": item["overlap_failures"],
            "common_success_documents": item["common_success_documents"],
            "mean_recompute_pp": {k: pp(v) for k, v in item["mean_recompute"].items()},
            "full_new_input_ratio_overlap_vs_fixed": round(item["full_new_input_ratio_overlap_vs_fixed"], 3),
            "miss_input_ratio_overlap_vs_fixed": round(item["miss_input_ratio_overlap_vs_fixed"], 3),
            "paired_pp": {k: {**interval(v), "documents": v["documents"]} for k, v in paired.items()}}


def totals(groups, cohort):
    """Counts summed over the two languages of one cohort, per gate."""
    out = {}
    for i, gate in enumerate(groups[0]["gates"]):
        rows = [g["gates"][i] for g in groups if g["cohort"] == cohort]
        out[str(gate["gate"])] = {
            "conditions": sum(r["conditions"] for r in rows),
            "fixed_highest": sum(r["fixed_highest"] for r in rows),
            "fixed_contrasts": sum(r["fixed_contrasts"] for r in rows),
            "fixed_contrasts_with_ci_below_zero": sum(r["fixed_contrasts_with_ci_below_zero"] for r in rows),
            "fixed_contrasts_with_ci_including_zero": sum(r["fixed_contrasts_with_ci_including_zero"] for r in rows),
            "cdc_minus_recursive_ci_above_zero": sum(r["cdc_minus_recursive_ci"]["above_zero"] for r in rows),
            "cdc_minus_recursive_ci_below_zero": sum(r["cdc_minus_recursive_ci"]["below_zero"] for r in rows)}
    return out


# ------------------------------------------------------------------ cited values
ABSTRACT, SEC5, SEC7, CONCLUSION = "abstract", "paper §V Length settings", "paper §VII Limitations", "conclusion"
INTRO, R1C, R1D, R21 = "response intro", "response R1-c", "response R1-d", "response R2-1"


def cited_values(report, plan):
    """Every number the revised paper or response letter takes from this grid, with its source key."""
    g = {(x["cohort"], x["language"]): x for x in report["groups"]}
    o = {(x["cohort"], x["language"]): x for x in report["overlap"]}
    out = []

    def add(key, value, display, source, used_in):
        out.append({"id": key, "value": value, "display": display, "source": source, "used_in": used_in})

    targets = plan["sensitivity"]["targets"]
    add("targets", [targets[0], targets[-1], len(targets)], f"{targets[0]}–{targets[-1]}, {len(targets)} targets",
        "plan.sensitivity.targets", [ABSTRACT, SEC5, INTRO, R21])
    add("target_triples", sorted({x["conditions_total"] for x in report["groups"]}),
        "/".join(str(v) for v in sorted({x["conditions_total"] for x in report["groups"]})) + " per group",
        "len(summary.groups[].all_triples)", [R21])
    add("articles", sum(x["attempted"] for x in report["groups"]), str(sum(x["attempted"] for x in report["groups"])),
        "len(summary.groups[].attempted_document_ids), summed", [INTRO])
    fr = report["checks"]["frozen_reproduction"]
    add("frozen_reproduction", [fr["checked"], len(fr["mismatches"])], f"{fr['checked']} checked, "
        f"{len(fr['mismatches'])} mismatches", "summary.frozen_reproduction", [INTRO, R21])
    zh = g["primary", "zh"]
    add("zh_excluded", len(zh["excluded_document_ids"]), str(len(zh["excluded_document_ids"])),
        where("groups", "primary", "zh") + ".sweep_excluded_document_ids (count)", [SEC5, R21])
    add("zh_common", [zh["common_across_targets"], zh["attempted"]], f"{zh['common_across_targets']}/{zh['attempted']}",
        where("groups", "primary", "zh") + ".sweep_common_document_ids (count)", [SEC5, R21])
    add("en_common", [g["primary", "en"]["common_across_targets"], g["primary", "en"]["attempted"]],
        f"{g['primary', 'en']['common_across_targets']}/{g['primary', 'en']['attempted']}",
        where("groups", "primary", "en") + ".sweep_common_document_ids (count)", [R21])
    for language in LANGUAGES:
        grp = g["primary", language]
        rng = grp["recompute_range_over_targets_pp"]
        base = where("groups", "primary", language)
        add(f"primary_{language}_fixed_range", rng["fixed"], plain_span(rng["fixed"]),
            base + ".recompute_range_over_targets.fixed", [SEC5, R21])
        add(f"primary_{language}_recursive_max", rng["recursive"][1], f"{rng['recursive'][1]:.1f}",
            base + ".recompute_range_over_targets.recursive[1]", [SEC5, R21])
        add(f"primary_{language}_cdc_max", rng[CDC][1], f"{rng[CDC][1]:.1f}",
            base + f".recompute_range_over_targets.{CDC}[1]", [SEC5, R21])
        add(f"primary_{language}_fixed_min_above_max", grp["fixed_minimum_above_maximum"],
            ", ".join(f"{NAME[m]}: {v}" for m, v in grp["fixed_minimum_above_maximum"].items()),
            base + ".fixed_minimum_above_maximum", [SEC5, R21])
        for gate in grp["gates"]:
            key, gsrc = f"primary_{language}_gate{gate['gate']}", base + f".gates[gate={gate['gate']}]"
            main = gate["gate"] == report["design"]["gates"][0]
            add(key + "_conditions", gate["conditions"], str(gate["conditions"]), gsrc + ".conditions",
                [SEC5, R21] if main else [R21])
            add(key + "_fixed_highest", [gate["fixed_highest"], gate["conditions"]],
                f"{gate['fixed_highest']}/{gate['conditions']}", gsrc + ".fixed_highest / conditions",
                [ABSTRACT, SEC5, CONCLUSION, R21] if main else [R21])
            add(key + "_fixed_ci_below_zero", [gate["fixed_contrasts_with_ci_below_zero"], gate["fixed_contrasts"]],
                f"{gate['fixed_contrasts_with_ci_below_zero']}/{gate['fixed_contrasts']}",
                gsrc + ".fixed_contrasts_with_ci_below_zero / fixed_contrasts", [R21])
            if main or gate["gate"] == report["design"]["gates"][-1]:
                used = [SEC5, R21] if main else [R21]
                add(key + "_cdc_minus_fixed", gate["cdc_minus_fixed_range_pp"],
                    signed_span(gate["cdc_minus_fixed_range_pp"]), gsrc + ".cdc_minus_fixed_range", used)
                add(key + "_recursive_minus_fixed", gate["recursive_minus_fixed_range_pp"],
                    signed_span(gate["recursive_minus_fixed_range_pp"]), gsrc + ".recursive_minus_fixed_range", used)
            if main:
                add(key + "_cdc_minus_recursive", gate["cdc_minus_recursive_range_pp"],
                    signed_span(gate["cdc_minus_recursive_range_pp"]), gsrc + ".cdc_minus_recursive_range", [SEC5, R21])
    for gate, t in report["primary_totals"].items():
        add(f"primary_gate{gate}_fixed_ci_below_zero", [t["fixed_contrasts_with_ci_below_zero"], t["fixed_contrasts"]],
            f"{t['fixed_contrasts_with_ci_below_zero']} of {t['fixed_contrasts']}",
            f"primary_totals['{gate}'] (sum over zh, en of gates[gate={gate}].fixed_contrasts_with_ci_below_zero)",
            [SEC5, R21])
    t = report["primary_totals"][str(report["design"]["gates"][0])]
    add("primary_gate1.15_cdc_minus_recursive_ci",
        [t["cdc_minus_recursive_ci_above_zero"], t["cdc_minus_recursive_ci_below_zero"], t["conditions"]],
        f"{t['cdc_minus_recursive_ci_above_zero']} of {t['conditions']} above zero, "
        f"{t['cdc_minus_recursive_ci_below_zero']} below",
        "primary_totals['1.15'].cdc_minus_recursive_ci_above_zero / _below_zero / conditions", [SEC5, R21])
    for item in zh["gates"][0]["fixed_contrasts_with_ci_not_below_zero"]:
        tg = item["targets"]
        add("primary_zh_gate1.15_exception", {"targets": tg, "contrast": item["contrast"], "mean_pp": item["mean_pp"],
                                              "ci95_pp": item["ci95_pp"]},
            f"{item['contrast']} at {tg['fixed']}/{tg['recursive']}/{tg[CDC]}: {show(item)}",
            where("groups", "primary", "zh") + ".gates[gate=1.15].triples[targets].paired", [R21])
    frozen, en = plan["frozen_settings"]["recursive"], g["primary", "en"]["by_target"]["recursive"]
    up = [t for t in targets if t > frozen][:1]
    if frozen in targets and up:
        a, b = en[str(frozen)]["mean_recompute_pp"], en[str(up[0])]["mean_recompute_pp"]
        add("primary_en_recursive_frozen_step_up", [frozen, a, up[0], b], f"{a:.1f} at {frozen}, {b:.1f} at {up[0]}",
            where("groups", "primary", "en") + f".per_setting[method=recursive,target={frozen}|{up[0]}]"
            ".mean_recompute_fraction", [SEC5])
    for language in LANGUAGES:
        grp = g["diagnostic", language]
        gate = grp["gates"][0]
        base = where("groups", "diagnostic", language)
        add(f"diagnostic_{language}_common", [grp["common_across_targets"], grp["attempted"]],
            f"{grp['common_across_targets']}/{grp['attempted']}", base + ".sweep_common_document_ids (count)", [R21])
        add(f"diagnostic_{language}_gate1.15", {"conditions": gate["conditions"], "fixed_highest": gate["fixed_highest"],
                                                "ci_below_zero": gate["fixed_contrasts_with_ci_below_zero"],
                                                "fixed_contrasts": gate["fixed_contrasts"]},
            f"fixed highest {gate['fixed_highest']}/{gate['conditions']}; fixed contrasts with interval below zero "
            f"{gate['fixed_contrasts_with_ci_below_zero']}/{gate['fixed_contrasts']}", base + ".gates[gate=1.15]",
            [R21])
    for language in LANGUAGES:
        item = o["primary", language]
        base = where("overlap", "primary", language)
        diff = item["paired_pp"]["overlap minus fixed"]
        add(f"overlap_{language}_minus_fixed", diff, show(diff), base + ".paired['overlap minus fixed']",
            [SEC7 + " (mean; interval only as 'including zero')", R1D])
        add(f"overlap_{language}_input_ratios",
            [item["full_new_input_ratio_overlap_vs_fixed"], item["miss_input_ratio_overlap_vs_fixed"]],
            f"full +{round(100 * (item['full_new_input_ratio_overlap_vs_fixed'] - 1))}%, recomputed "
            f"+{round(100 * (item['miss_input_ratio_overlap_vs_fixed'] - 1))}%",
            base + ".full_new_input_ratio_overlap_vs_fixed / miss_input_ratio_overlap_vs_fixed", [R1D])
        for method in ("recursive", CDC):
            d = item["paired_pp"][f"{method} minus overlap"]
            add(f"overlap_{language}_{NAME[method].lower()}_minus_overlap", d, show(d),
                base + f".paired['{method} minus overlap']", [R1D])
    ratios = [100 * (o["primary", lang][k] - 1) for lang in LANGUAGES
              for k in ("full_new_input_ratio_overlap_vs_fixed", "miss_input_ratio_overlap_vs_fixed")]
    add("overlap_primary_input_growth_pct", [round(min(ratios)), round(max(ratios))],
        f"{round(min(ratios))}–{round(max(ratios))}%", "overlap[cohort=primary].*_ratio_overlap_vs_fixed (min, max)",
        [SEC7])
    gaps = [-o["primary", lang]["paired_pp"][f"{m} minus overlap"]["mean_pp"] for lang in LANGUAGES
            for m in ("recursive", CDC)]
    add("overlap_primary_content_aware_gap", [min(gaps), max(gaps)], f"{min(gaps):.1f}–{max(gaps):.1f}",
        "overlap[cohort=primary].paired['recursive|steadlith_projected minus overlap'].mean (negated, min, max)",
        [SEC7, R1D])
    add("overlap_setting", [plan["overlap"]["overlap_tokens"], plan["overlap"]["target"]],
        f"{plan['overlap']['overlap_tokens']}-token overlap, {plan['overlap']['target']}-token target",
        "plan.overlap", [SEC7, INTRO, R1D])
    for cohort in COHORTS:
        for language in LANGUAGES:
            counts = failures_by_target(report["failures"], plan, cohort, language)
            add(f"cdc_failures_{cohort}_{language}", counts, ", ".join(f"{t}: {n}" for t, n in counts.items()),
                "failures (counted by cohort, language, target)", [R1C])
    add("failure_methods", report["failures"]["methods"],
        " and ".join(NAME[m] for m in report["failures"]["methods"]) + " only",
        "failures (counted by method)", [R1C])
    return out


# ------------------------------------------------------------------ markdown
def markdown(report):
    inp, chk = report["inputs"], report["checks"]
    targets = report["design"]["targets"]
    lines = ["# 审稿修订全量成本网格报告 001", "",
             "本报告只读 `runs/review_sensitivity_grid_001`（`scripts/review_sensitivity.py grid` 的输出）及其计划 "
             "`configs/review_sensitivity_001.json`，在 143 篇论文文章的冻结正文上只测重算比例：不调用模型、不跑检索、"
             "不读标签，也不改动冻结参数、冻结表格或指标 v0.2。配对区间逐条件计算；各条件共享文章，不独立，未做多重比较"
             "校正，因此只是敏感性条件，不是显著性检验。", "",
             "## 1. 来源与核对", "",
             f"- 计划 `{inp['plan']}` sha256 `{inp['plan_sha256']}`（与运行 manifest 记录一致）",
             f"- 网格汇总 `summary.json` sha256 `{inp['summary_sha256']}`（与 manifest `output_sha256` 一致）；"
             f"manifest sha256 `{inp['manifest_sha256']}`",
             f"- 逐行文件：manifest 记录 {inp['rows']['recorded']} 个，本次重算 hash 并核对 {inp['rows']['verified']} 个"
             + ("，失败清单与汇总一致" if inp["rows"].get("failures_match_summary") else ""),
             f"- 运行标记：{', '.join(f'{k}={v}' for k, v in report['manifest_flags'].items())}",
             f"- 冻结参数复现：{chk['frozen_reproduction']['checked']} 个文章×方法在冻结 target 下与 `paper_summary_002` "
             f"逐篇比对，不一致 {len(chk['frozen_reproduction']['mismatches'])} 个",
             f"- 共 {chk['rows']} 行，成功 {chk['successes']} 行，成功行无编辑对照全部为零（{chk['no_op_successes']}）",
             "- 网格代码 sha256（manifest 记录）：" + "，".join(f"`{p}` `{h[:12]}…`" for p, h in inp["grid_code_sha256"].items()),
             f"- 渲染脚本 `scripts/review_sensitivity_report.py` sha256 `{inp['renderer_sha256']['scripts/review_sensitivity_report.py']}`",
             "", f"设计：每种方法 {len(targets)} 档 target（{', '.join(map(str, targets))}）；CDC 内部最大值等于 target、"
             f"最小值为 target//2；块长门槛 {', '.join(map(str, report['design']['gates']))}，指三法文档平衡中位块长的 "
             f"max/min，旧版和新版都须满足；overlap 变体为 fixed {report['design']['overlap']['target']} token、重叠 "
             f"{report['design']['overlap']['overlap_tokens']} token；bootstrap {report['design']['bootstrap_replicates']} 次、"
             f"seed {report['design']['bootstrap_seed']}，按原始文章重抽。", "",
             "## 2. 分块失败（保留为 NA）", "",
             f"共 {report['failures']['total']} 个失败，方法 {report['failures']['methods']}，错误类型 "
             f"{report['failures']['error_types']}。未出现在下表的方法与组没有失败；overlap 变体失败 "
             f"{sum(len(o['overlap_failures']) for o in report['overlap'])} 篇。", "",
             "| 组 | 方法 | " + " | ".join(map(str, targets)) + " | 至少一档失败的文章 |",
             "| --- | --- | " + " | ".join("---:" for _ in targets) + " | ---: |"]
    for r in report["failures"]["by_group"]:
        lines.append(f"| {r['cohort']} / {r['language']} | {NAME[r['method']]} | "
                     + " | ".join(str(r["by_target"].get(str(t), 0)) for t in targets)
                     + f" | {r['articles_with_any_failure']} |")
    lines += ["", "因任一档失败而退出该组整套网格的文章："]
    for group in report["groups"]:
        ids = group["excluded_document_ids"]
        lines.append(f"- {group['cohort']} / {group['language']}：{group['common_across_targets']}/{group['attempted']} "
                     f"篇在全部档位成功" + (f"；退出 {len(ids)} 篇：{', '.join(ids)}" if ids else "；无退出"))
    lines += ["", "## 3. 各档平均重算比例（%，每组固定为全部档位都成功的文章）", ""]
    for group in report["groups"]:
        lines += [f"**{group['cohort']} / {group['language']}（{group['common_across_targets']} 篇）**", "",
                  "| 方法 | " + " | ".join(map(str, targets)) + " | 范围 |",
                  "| --- | " + " | ".join("---:" for _ in targets) + " | --- |"]
        for m in METHODS:
            cells = [group["by_target"][m][str(t)] for t in targets]
            lines.append(f"| {NAME[m]} | " + " | ".join(f"{c['mean_recompute_pp']:.1f}" for c in cells)
                         + f" | {plain_span(group['recompute_range_over_targets_pp'][m])} |")
        lines.append("| 新版中位块长 | " + " | ".join(
            "/".join(f"{group['by_target'][m][str(t)]['new_chunk_p50']:g}" for m in METHODS) for t in targets)
            + " | fixed/recursive/CDC |")
        above = group["fixed_minimum_above_maximum"]
        lines += ["", f"fixed 各档最小值高于 recursive 最大值：{above['recursive']}；高于 CDC 最大值：{above[CDC]}。", ""]
    lines += ["## 4. 块长匹配门槛与配对差值", "",
              "差值为百分点；“区间<0”指 fixed 对比（CDC−fixed、recursive−fixed）中 95% 区间上界小于零的个数。", "",
              "| 组 | 门槛 | 条件数 | fixed 最高 | CDC−fixed | recursive−fixed | fixed 对比区间<0 | CDC−recursive | "
              "CDC−recursive 区间 >0 / <0 / 含零 |",
              "| --- | --- | ---: | ---: | --- | --- | ---: | --- | --- |"]
    for group in report["groups"]:
        for gate in group["gates"]:
            ci = gate["cdc_minus_recursive_ci"]
            lines.append(
                f"| {group['cohort']} / {group['language']} | ≤{gate['gate']} | {gate['conditions']} | "
                f"{gate['fixed_highest']} | {signed_span(gate['cdc_minus_fixed_range_pp'])} | "
                f"{signed_span(gate['recursive_minus_fixed_range_pp'])} | "
                f"{gate['fixed_contrasts_with_ci_below_zero']}/{gate['fixed_contrasts']} | "
                f"{signed_span(gate['cdc_minus_recursive_range_pp'])} | "
                f"{ci['above_zero']} / {ci['below_zero']} / {ci['including_zero']} |")
    lines += ["", "主组两语言合计：" + "；".join(
        f"≤{gate} 共 {t['conditions']} 个条件，fixed 对比区间<0 {t['fixed_contrasts_with_ci_below_zero']}/"
        f"{t['fixed_contrasts']}，CDC−recursive 区间 >0 {t['cdc_minus_recursive_ci_above_zero']}、<0 "
        f"{t['cdc_minus_recursive_ci_below_zero']}" for gate, t in report["primary_totals"].items()) + "。", ""]
    exceptions = [(g, e) for g in report["groups"] if g["cohort"] == "primary"
                  for e in g["gates"][0]["fixed_contrasts_with_ci_not_below_zero"]]
    lines.append("主组 ≤1.15 下区间未落在零以下的 fixed 对比：" + ("；".join(
        f"{g['language']} {e['contrast']}（fixed/recursive/CDC = {e['targets']['fixed']}/{e['targets']['recursive']}/"
        f"{e['targets'][CDC]}）{show(e)}" for g, e in exceptions) if exceptions else "无") + "。")
    lines.append("")
    for group in [g for g in report["groups"] if g["cohort"] == "primary"]:
        lines += [f"**主组 {group['language']} 的全部 ≤1.15 条件**", "",
                  "| fixed/rec/CDC target | 旧/新块长比 | 也满足 | fixed / rec / CDC (%) | CDC−fixed | recursive−fixed | "
                  "CDC−recursive |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for t in group["gates"][0]["triples"]:
            tg, mean = t["targets"], t["mean_recompute_pp"]
            lines.append(f"| {tg['fixed']}/{tg['recursive']}/{tg[CDC]} | {t['old_length_ratio']:.3f}/"
                         f"{t['new_length_ratio']:.3f} | {', '.join(f'≤{x}' for x in t['within_gates'][1:]) or '—'} | "
                         f"{mean['fixed']:.1f} / {mean['recursive']:.1f} / {mean[CDC]:.1f} | "
                         + " | ".join(show(t["paired_pp"][c]) for c in CONTRASTS) + " |")
        lines.append("")
    t = report["primary_totals"][str(report["design"]["gates"][0])]
    lines += ["## 5. CDC 与 recursive", "",
              f"主组两语言 ≤{report['design']['gates'][0]} 共 {t['conditions']} 个条件中，CDC−recursive 区间在零以上 "
              f"{t['cdc_minus_recursive_ci_above_zero']} 个（CDC 重算更多），在零以下 {t['cdc_minus_recursive_ci_below_zero']} "
              "个。" + ("网格因此不支持“CDC 比 recursive 省”的说法；" if not t["cdc_minus_recursive_ci_below_zero"] else "")
              + "论文不对二者排序。", ""]
    for group in report["groups"]:
        gate = group["gates"][0]
        ci = gate["cdc_minus_recursive_ci"]
        lines.append(f"- {group['cohort']} / {group['language']}：≤1.15 共 {gate['conditions']} 个条件，CDC−recursive "
                     f"{signed_span(gate['cdc_minus_recursive_range_pp'])}；区间 >0 {ci['above_zero']}、<0 "
                     f"{ci['below_zero']}、含零 {ci['including_zero']}")
    d = report["diagnostic_totals"][str(report["design"]["gates"][0])]
    lines += ["", "## 6. 来源疑点诊断组", "",
              f"诊断组单列，不与主组合并。≤{report['design']['gates'][0]} 共 {d['conditions']} 个条件，fixed 最高 "
              f"{d['fixed_highest']} 个；fixed 对比区间落在零以下 {d['fixed_contrasts_with_ci_below_zero']}/"
              f"{d['fixed_contrasts']}，含零 {d['fixed_contrasts_with_ci_including_zero']}。", ""]
    for group in [g for g in report["groups"] if g["cohort"] == "diagnostic"]:
        gate, above = group["gates"][0], group["fixed_minimum_above_maximum"]
        lines.append(f"- {group['language']}：{group['common_across_targets']}/{group['attempted']} 篇；≤1.15 共 "
                     f"{gate['conditions']} 个条件，fixed 最高 {gate['fixed_highest']}，fixed 对比区间<0 "
                     f"{gate['fixed_contrasts_with_ci_below_zero']}/{gate['fixed_contrasts']}；fixed 最小值高于 recursive / "
                     f"CDC 最大值：{above['recursive']} / {above[CDC]}")
    lines += ["", "## 7. 重叠窗口（fixed 304 token、重叠 64 token，只测成本）", "",
              "overlap−fixed 与两倍率在 fixed 成功的全部文章上计算；recursive / CDC 对 overlap 的差值只用三法冻结参数都"
              "成功的文章。倍率为 overlap 与非重叠 fixed 的完整新版输入、重算输入 token 总和之比。", "",
              "| 组 | 篇数 | fixed (%) | overlap (%) | overlap−fixed | 完整输入倍率 | 重算输入倍率 | recursive−overlap | "
              "CDC−overlap |", "| --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |"]
    for item in report["overlap"]:
        p, mean = item["paired_pp"], item["mean_recompute_pp"]
        lines.append(f"| {item['cohort']} / {item['language']} | {item['overlap_successes']}/{item['documents']} | "
                     f"{mean['fixed']:.1f} | {mean['fixed_overlap']:.1f} | {show(p['overlap minus fixed'])} | "
                     f"{item['full_new_input_ratio_overlap_vs_fixed']:.3f} | {item['miss_input_ratio_overlap_vs_fixed']:.3f} | "
                     f"{show(p['recursive minus overlap'])} (n={p['recursive minus overlap']['documents']}) | "
                     f"{show(p[CDC + ' minus overlap'])} (n={p[CDC + ' minus overlap']['documents']}) |")
    lines += ["", "## 8. 解释限制", ""] + [f"- {c}" for c in report["caveats"]]
    lines += ["", "## 9. 正文与回复信引用的数值", "",
              "数值为百分点或百分比（由原始比例直接四舍五入到一位小数）；来源键指向 `summary.json`、计划或本报告 JSON。", "",
              "| id | 数值 | 来源键 | 使用位置 |", "| --- | --- | --- | --- |"]
    for c in report["cited_values"]:
        lines.append(f"| `{c['id']}` | {c['display']} | `{c['source']}` | {', '.join(c['used_in'])} |")
    lines.append("")
    return "\n".join(lines)


def run(run_dir, plan_path, output):
    json_path, md_path = output.with_suffix(".json"), output.with_suffix(".md")
    if json_path.exists() or md_path.exists():
        raise ValueError("Report already exists; use a new number")
    manifest, summary, plan, inputs, flags = load_run(run_dir, plan_path)
    sens = plan["sensitivity"]
    groups = [group_block(g, plan) for c in COHORTS for lang in LANGUAGES for g in summary["groups"]
              if (g["cohort"], g["language"]) == (c, lang)]
    if len(groups) != len(summary["groups"]):
        raise ValueError("Unexpected cohort or language in the grid summary")
    overlap = [overlap_block(o) for c in COHORTS for lang in LANGUAGES for o in summary["overlap"]
               if (o["cohort"], o["language"]) == (c, lang)]
    report = {
        "schema": "review_sensitivity_report_v1", "metric_version": plan["metric_version"],
        "protocol_version": plan["protocol_version"], "inputs": inputs, "manifest_flags": flags,
        "design": {"targets": sens["targets"], "gates": [sens["length_ratio_gate"], *sens["stricter_gates"]],
                   "gate_rule": sens["gate_rule"], "cdc_rule": "max_tokens = target, min_tokens = target // 2",
                   "frozen_settings": plan["frozen_settings"], "overlap": plan["overlap"],
                   "bootstrap_seed": sens["bootstrap_seed"], "bootstrap_replicates": sens["bootstrap_replicates"]},
        "checks": {"frozen_reproduction": summary["frozen_reproduction"], "rows": summary["rows"],
                   "successes": summary["successes"], "no_op_successes": summary["no_op_successes"]},
        "failures": failure_table(summary, sens["targets"]), "groups": groups, "overlap": overlap,
        "primary_totals": totals(groups, "primary"), "diagnostic_totals": totals(groups, "diagnostic"),
        "caveats": CAVEATS, "model_calls": False, "retrieval_run": False, "labels_read": False,
        "frozen_numbers_changed": False}
    report["cited_values"] = cited_values(report, plan)
    write_json(json_path, report)
    md_path.write_text(markdown(report), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=Path("runs/review_sensitivity_grid_001"))
    parser.add_argument("--plan", type=Path, default=Path("configs/review_sensitivity_001.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/review_sensitivity_001"))
    args = parser.parse_args()
    run(args.run, args.plan, args.output)
    print(args.output.with_suffix(".md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
