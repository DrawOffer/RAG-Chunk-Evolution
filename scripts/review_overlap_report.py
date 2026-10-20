"""Overlap retrieval report for the C060 revision (plan: configs/review_sensitivity_002.json).

Reads the M4 retrieval summary written by `review_sensitivity.py summarize`, the prepared chunk
folders and the frozen paper summary; writes reports/review_overlap_002.md/json. No model call,
no re-chunking, no label change. Compares fixed-size windows with 32- or 64-token overlap against
the frozen non-overlapping windows on the same articles (paired bootstrap over articles).
"""
import argparse
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_sensitivity as rs  # noqa: E402
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from paper_summary import bootstrap_interval  # noqa: E402

ROOT = rs.ROOT
CONDITIONS = ("fixed_overlap_32", "fixed_overlap_64")
LANGUAGES = ("zh", "en")
LABEL = {"zh": "中文", "en": "英文"}
METHOD_LABEL = {"fixed": "fixed", "recursive": "recursive", "steadlith_projected": "CDC"}


def pp(x):
    return f"{100 * x:+.1f}"


def pct(x):
    return f"{100 * x:.1f}"


def compute(frozen_rows, condition_rows, overlap_workloads, frozen_workloads, seed, replicates=2000):
    """Pure comparison of one overlap condition against the frozen fixed-size rows.

    frozen_rows / condition_rows: per-document rows (method, document_id, language, status,
    common_success, recompute_fraction, evidence_recall_full). Workloads map document_id ->
    {"full_new_input_tokens_estimated", "miss_input_tokens_estimated"} for successful fixed rows.
    """
    out = {}
    cond_fixed = {r["document_id"]: r for r in condition_rows if r["method"] == "fixed" and r["status"] == "success"}
    for language in LANGUAGES:
        frozen_fixed = {r["document_id"]: r for r in frozen_rows
                        if r["method"] == "fixed" and r["language"] == language and r["status"] == "success"}
        common = sorted(d for d, r in frozen_fixed.items() if r["common_success"] and d in cond_fixed)
        if any(cond_fixed[d]["evidence_recall_full"] is None for d in common):
            raise ValueError("Overlap row without recall on a common-success article")
        recall_diff = [cond_fixed[d]["evidence_recall_full"] - frozen_fixed[d]["evidence_recall_full"] for d in common]
        recompute_diff = [cond_fixed[d]["recompute_fraction"] - frozen_fixed[d]["recompute_fraction"] for d in common]
        all_docs = sorted(d for d in frozen_fixed if d in cond_fixed and d in overlap_workloads and d in frozen_workloads)
        full = sum(overlap_workloads[d]["full_new_input_tokens_estimated"] for d in all_docs)
        full_frozen = sum(frozen_workloads[d]["full_new_input_tokens_estimated"] for d in all_docs)
        miss = sum(overlap_workloads[d]["miss_input_tokens_estimated"] for d in all_docs)
        miss_frozen = sum(frozen_workloads[d]["miss_input_tokens_estimated"] for d in all_docs)
        out[language] = {
            "common_success_documents": len(common),
            "overlap_mean_recall": statistics.mean(cond_fixed[d]["evidence_recall_full"] for d in common),
            "frozen_mean_recall": statistics.mean(frozen_fixed[d]["evidence_recall_full"] for d in common),
            "overlap_mean_recompute": statistics.mean(cond_fixed[d]["recompute_fraction"] for d in common),
            "frozen_mean_recompute": statistics.mean(frozen_fixed[d]["recompute_fraction"] for d in common),
            "paired_recall_overlap_minus_frozen": bootstrap_interval(recall_diff, seed, replicates),
            "paired_recompute_overlap_minus_frozen": bootstrap_interval(recompute_diff, seed, replicates),
            "articles_recall_changed": {"down": sum(1 for v in recall_diff if v < 0),
                                        "up": sum(1 for v in recall_diff if v > 0)},
            "workload_documents": len(all_docs),
            "full_new_input_ratio_overlap_vs_fixed": full / full_frozen if full_frozen else None,
            "miss_input_ratio_overlap_vs_fixed": miss / miss_frozen if miss_frozen else None,
        }
    return out


def fixed_workloads(folder):
    rows = read_json(folder / "summary.json")["rows"]
    return {r["document_id"]: r["workload"] for r in rows if r["method"] == "fixed" and r["status"] == "success"}


def run(plan_path, retrieval_summary_path, chunks, output):
    plan, frozen_summary = rs.load_plan(plan_path)
    plan_sha = digest(plan_path.read_bytes())
    retrieval = read_json(retrieval_summary_path)
    if retrieval["plan_sha256"] != plan_sha:
        raise ValueError("Retrieval summary belongs to another plan")
    index = read_json(chunks / "index.json")
    if index["plan_sha256"] != plan_sha:
        raise ValueError("Prepared chunks belong to another plan")
    seed = plan["sensitivity"]["bootstrap_seed"]
    frozen_rows = [r for r in frozen_summary["per_document"] if r["role"] == "primary"]
    frozen_work = {}
    for batch in [b for b in plan["batches"] if b["role"] == "primary"]:
        folder, _ = rs.frozen_batch(batch)
        frozen_work.update(fixed_workloads(folder))
    result = {"schema": "review_overlap_report_v1", "plan": str(plan_path.relative_to(ROOT)), "plan_sha256": plan_sha,
              "retrieval_summary": str(retrieval_summary_path.resolve().relative_to(ROOT)) if retrieval_summary_path.resolve().is_relative_to(ROOT) else str(retrieval_summary_path), "retrieval_summary_sha256": digest(retrieval_summary_path.read_bytes()),
              "chunks_index_sha256": digest((chunks / "index.json").read_bytes()), "seed": seed,
              "model_called": False, "labels_read": False, "labels_modified": False, "human_gold": False,
              "final_held_out_used": False, "conditions": {}}
    for condition in CONDITIONS:
        cond = retrieval["conditions"][condition]
        overlap_work = {}
        for key in index["folders"]:
            if key.startswith(condition + "/"):
                overlap_work.update(fixed_workloads(chunks / key))
        control = cond["frozen_method_control"]
        if control["recall_mismatches"]:
            raise ValueError(f"{condition}: frozen recursive/CDC rows did not reproduce the frozen recall")
        settings = plan["retrieval_conditions"][condition]
        result["conditions"][condition] = {
            "overlap_tokens": settings["fixed"]["overlap_tokens"], "target": settings["fixed"]["target"],
            "overlap_fraction_of_window": settings["fixed"]["overlap_tokens"] / settings["fixed"]["target"],
            "frozen_method_control": control,
            "versus_frozen_fixed": compute(frozen_rows, cond["per_document"], overlap_work, frozen_work, seed),
            "table_common": cond["table_common"], "paired_within_condition": cond["paired"],
            "chunk_failures": {k: v["failures"] for k, v in index["folders"].items() if k.startswith(condition + "/")}}
    write_json(output.with_suffix(".json"), result)
    output.with_suffix(".md").write_text(render(result))
    return result


def render(result):
    lines = ["# 审稿修订重叠检索报告 002", "",
             f"计划 `{result['plan']}`（sha256 `{result['plan_sha256'][:12]}…`）。本报告只读 M4 上的检索汇总"
             f"（`{result['retrieval_summary']}`，sha256 `{result['retrieval_summary_sha256'][:12]}…`）、开发机准备的分块目录"
             f"（index sha256 `{result['chunks_index_sha256'][:12]}…`）和冻结的 `paper_summary_002`：不调用模型、不重新分块、不改标签。"
             "fixed 304 token 窗口与前一窗口共享 32 或 64 token；recursive、CDC 为冻结设置。与非重叠 fixed 的比较在同一批文章上配对"
             f"（bootstrap {2000} 次，seed {result['seed']}，按原始文章重抽）。预算 2048 输入 token，重叠文本每次打包都计入。", ""]
    lines += ["## 1. 环境检查", ""]
    for cond, c in result["conditions"].items():
        ctl = c["frozen_method_control"]
        fails = sorted({tuple(f) for v in c["chunk_failures"].values() for f in v})
        lines.append(f"- `{cond}`：recursive 与 CDC 的 {ctl['rows']} 行检索结果与冻结逐标签找回率不一致 {len(ctl['recall_mismatches'])} 处；"
                     f"分块失败 {len(fails)} 行（{', '.join(f'{d}/{METHOD_LABEL[m]}' for d, m in fails) or '无'}）。")
    lines += ["", "## 2. 重叠 fixed 对非重叠 fixed（共同成功池，配对）", "",
              "| 条件 | 语言 | 篇数 | 找回率 重叠 / 非重叠 (%) | 找回率差 [95% CI] | 找回率下降/上升的文章 | 重算 重叠 / 非重叠 (%) | 重算差 [95% CI] | 完整输入倍率 | 重算输入倍率 |",
              "| --- | --- | ---: | --- | --- | --- | --- | --- | ---: | ---: |"]
    for cond, c in result["conditions"].items():
        for language in LANGUAGES:
            v = c["versus_frozen_fixed"][language]
            pr, pc = v["paired_recall_overlap_minus_frozen"], v["paired_recompute_overlap_minus_frozen"]
            lines.append(f"| {cond} | {LABEL[language]} | {v['common_success_documents']} | {pct(v['overlap_mean_recall'])} / {pct(v['frozen_mean_recall'])} | "
                         f"{pp(pr['mean'])} [{pp(pr['ci95'][0])}, {pp(pr['ci95'][1])}] | {v['articles_recall_changed']['down']} / {v['articles_recall_changed']['up']} | "
                         f"{pct(v['overlap_mean_recompute'])} / {pct(v['frozen_mean_recompute'])} | {pp(pc['mean'])} [{pp(pc['ci95'][0])}, {pp(pc['ci95'][1])}] | "
                         f"{v['full_new_input_ratio_overlap_vs_fixed']:.3f} | {v['miss_input_ratio_overlap_vs_fixed']:.3f} |")
    lines += ["", "倍率在该语言 fixed 成功的全部主组文章上按 token 总和计算（中文 62、英文 58）。", "",
              "## 3. 同一条件内三法的配对差（百分点）", "",
              "| 条件 | 语言 | 对比 | Δ重算 [95% CI] | Δ找回率 [95% CI] |", "| --- | --- | --- | --- | --- |"]
    for cond, c in result["conditions"].items():
        paired = {(d["language"], d["contrast"], d["metric"]): d for d in c["paired_within_condition"]}
        for language in LANGUAGES:
            for contrast in ("recursive minus fixed", "CDC minus fixed", "CDC minus recursive"):
                rc, qu = paired[(language, contrast, "recompute_fraction")], paired[(language, contrast, "evidence_recall")]
                lines.append(f"| {cond} | {LABEL[language]} | {contrast.replace('fixed', 'fixed+overlap')} | {pp(rc['mean'])} [{pp(rc['ci95'][0])}, {pp(rc['ci95'][1])}] | "
                             f"{pp(qu['mean'])} [{pp(qu['ci95'][0])}, {pp(qu['ci95'][1])}] |")
    lines += ["", "## 4. 各法均值（共同成功池 58/58 篇）", "",
              "| 条件 | 语言 | 方法 | 重算 (%) | 找回率 (%) | 新版中位块长 |", "| --- | --- | --- | ---: | ---: | ---: |"]
    for cond, c in result["conditions"].items():
        for t in c["table_common"]:
            lines.append(f"| {cond} | {LABEL[t['language']]} | {METHOD_LABEL[t['method']]} | {pct(t['mean_recompute_fraction'])} | "
                         f"{pct(t['mean_evidence_recall'])} | {t['median_chunk_p50']:.0f} |")
    lines += ["", "## 5. 解释限制", "",
              "- 只改 fixed 的重叠；recursive 与 CDC 的行是冻结结果的重放，用作环境检查。",
              "- 预算按打包进上下文的输入 token 计，重叠文本重复计入；没有采用去重 token 预算这一替代口径。",
              "- 区间是开发样本上的敏感性区间，各条件共享文章，不是显著性检验；不据此选择重叠值。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "configs/review_sensitivity_002.json")
    parser.add_argument("--retrieval-summary", type=Path, default=ROOT / "runs/review_sensitivity_retrieval_002_summary.json")
    parser.add_argument("--chunks", type=Path, default=ROOT / "runs/review_sensitivity_chunks_002")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/review_overlap_002")
    args = parser.parse_args()
    for suffix in (".md", ".json"):
        if args.output.with_suffix(suffix).exists():
            raise FileExistsError(f"Refusing to overwrite {args.output.with_suffix(suffix)}")
    run(args.plan, args.retrieval_summary, args.chunks, args.output)


if __name__ == "__main__":
    main()
