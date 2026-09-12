#!/usr/bin/env python3
"""Calibrate, cost-measure and grid-test recursive splitting with content-anchored packing.

Three subcommands, each writing a new numbered run directory that must not exist:

  calibrate  choose min_tokens/mask_bits on the frozen calibration articles so the
             document-balanced median chunk length is within the frozen 15% band of
             the three paper methods; no reuse or retrieval scores are consulted.
  cost       run the anchored chunker on the cases of a frozen comparison run and
             pair it, per document, against that run's fixed/recursive/CDC rows;
             the output directory mirrors a comparison run so dense_retrieval.py
             can score it with --methods anchored.
  grid       rerun the anchored chunker at every target of a frozen length grid
             (basic_validation run with restored inputs) and report, over all
             length-matched combinations, the range of anchored-minus-baseline.

The chunker sees the current text and fixed settings only; labels are never read.
"""

import argparse
import itertools
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anchored_chunking import METHOD, chunk_anchored  # noqa: E402
from basic_length_sensitivity import present_but_uncached  # noqa: E402
from chunking_pilot import TokenMeter, compare_payloads  # noqa: E402
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from length_calibration import METHODS as BASELINES  # noqa: E402
from paper_summary import bootstrap_interval, mean  # noqa: E402
from revision_coverage import verify_run  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

LABELS = {"fixed": "fixed", "recursive": "recursive", "steadlith_projected": "CDC", METHOD: "anchored"}
LENGTH_RATIO_LIMIT = 1.15
LENGTH_CENTRE = 320
CODE_FILES = ("scripts/anchored_chunking.py", "scripts/anchored_experiment.py", "scripts/chunking_pilot.py")
DEFAULT_SEED = 20260911


def load_meter(root):
    config = read_json(root / "configs/wikipedia_bilingual_001.json")
    path = root / config["tokenizer"]["path"]
    if digest(path.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    return TokenMeter(Tokenizer.from_file(str(path)))


def code_hashes(root):
    return {p: digest((root / p).read_bytes()) for p in CODE_FILES}


def recompute(row):
    w = row["workload"]
    return w["miss_input_tokens_estimated"] / w["full_new_input_tokens_estimated"]


def chunk_pair(case, meter, settings):
    """Old/new chunks plus the no-op determinism and zero-recompute contract."""
    chunks = {side: chunk_anchored(case[f"{side}_text"], meter, settings) for side in ("old", "new")}
    again = chunk_anchored(case["old_text"], meter, settings)
    if again != chunks["old"] or compare_payloads(chunks["old"], again)["miss_input_tokens_estimated"] != 0:
        raise ValueError("No-op determinism or zero-recompute contract failed")
    return chunks


# ---------------------------------------------------------------- calibrate

def candidate_settings(targets, min_fractions, mask_bits):
    for target in targets:
        for fraction in min_fractions:
            for bits in mask_bits:
                yield {"max_tokens": int(target), "min_tokens": max(1, int(target * fraction)), "mask_bits": int(bits)}


def measure_candidate(cases, meter, settings):
    rows, lengths = [], defaultdict(list)
    for case in cases:
        for side in ("old", "new"):
            try:
                chunks = chunk_anchored(case[f"{side}_text"], meter, settings)
                values = [c["content_tokens"] for c in chunks]
                lengths[(case["language"], case["document_id"])].extend(values)
                rows.append({"document_id": case["document_id"], "side": side, "language": case["language"],
                             "status": "success", "lengths": values, "chunk_count": len(chunks)})
            except Exception as exc:
                rows.append({"document_id": case["document_id"], "side": side, "language": case["language"],
                             "status": "failed", "error_type": type(exc).__name__, "error": str(exc)})
    medians = {}
    for lang in ("zh", "en"):
        per_doc = [statistics.median(v) for (language, _), v in lengths.items() if language == lang and v]
        medians[lang] = statistics.median(per_doc) if per_doc else None
    return {"settings": settings, "rows": rows, "document_balanced_medians": medians,
            "failure_count": sum(r["status"] == "failed" for r in rows)}


def frozen_medians(calibration_result):
    chosen = set(calibration_result["selection"]["chosen_candidates"])
    return {c["method"]: c["document_balanced_medians"] for c in calibration_result["candidates"] if c["id"] in chosen}


def select(candidates, frozen, languages=("zh", "en")):
    ranked = []
    for c in candidates:
        medians = c["document_balanced_medians"]
        if any(medians.get(lang) in (None, 0) for lang in languages):
            continue
        ratios = {}
        for lang in languages:
            values = [medians[lang]] + [frozen[m][lang] for m in BASELINES]
            ratios[lang] = max(values) / min(values)
        feasible = c["failure_count"] == 0 and max(ratios.values()) <= LENGTH_RATIO_LIMIT
        score = sum(math.log(medians[lang] / LENGTH_CENTRE) ** 2 for lang in languages)
        key = (not feasible, c["failure_count"], 0 if feasible else max(ratios.values()), score,
               c["settings"]["mask_bits"], c["settings"]["max_tokens"], c["settings"]["min_tokens"])
        ranked.append((key, c, ratios, score))
    if not ranked:
        return {"status": "failed", "reason": "No candidate produced chunk lengths in both languages", "chosen": None}
    key, c, ratios, score = min(ranked, key=lambda row: row[0])
    return {"status": "passed" if not key[0] else "failed",
            "reason": None if not key[0] else "Calibration failures or four-method length ratio above the limit",
            "chosen": c["settings"], "language_ratios_with_frozen_methods": ratios,
            "distance_to_320_score": score, "frozen_document_balanced_medians": frozen}


def calibrate(root, sources, calibration, output, targets, min_fractions, mask_bits):
    source_manifest = verify_run(sources)
    calibration_manifest = verify_run(calibration)
    result = read_json(calibration / "calibration.json")
    if source_manifest["split"] != "calibration" or result["selection"]["status"] != "passed":
        raise ValueError("Need the frozen calibration source run and a passed frozen calibration")
    if digest((sources / "manifest.json").read_bytes()) != calibration_manifest["source_manifest_sha256"]:
        raise ValueError("Calibration run is not bound to these sources")
    ids = set(read_json(sources / "selected_ids.json"))
    cases = [c for c in read_json(sources / "cases.json") if c["id"] in ids]
    if len(cases) != len(ids) or sorted(c["document_id"] for c in cases) != result["source_document_ids"]:
        raise ValueError("Calibration articles differ from the frozen calibration run")
    meter = load_meter(root)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "anchored_calibration_run_v1", "status": "running", "method": METHOD,
                "source_manifest_sha256": digest((sources / "manifest.json").read_bytes()),
                "calibration_manifest_sha256": digest((calibration / "manifest.json").read_bytes()),
                "code_sha256": code_hashes(root), "reuse_scores_used": False, "retrieval_scores_used": False}
    try:
        candidates = []
        for settings in candidate_settings(targets, min_fractions, mask_bits):
            candidate = measure_candidate(cases, meter, settings)
            candidate["id"] = f"{METHOD}-{settings['max_tokens']}-{settings['min_tokens']}-{settings['mask_bits']}"
            candidates.append(candidate)
            print(candidate["id"], candidate["document_balanced_medians"], "failures", candidate["failure_count"], flush=True)
        selection = select(candidates, frozen_medians(result))
        write_json(output / "calibration.json", {
            "schema": "anchored_calibration_v1", "split": "calibration", "method": METHOD,
            "source_document_ids": result["source_document_ids"], "candidates": candidates,
            "selection": selection, "comparison_exposure": False})
        manifest["status"] = "success"
        print(selection, flush=True)
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in output.glob("*.json") if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


# ---------------------------------------------------------------- cost

def chosen_settings(calibration):
    verify_run(calibration)
    selection = read_json(calibration / "calibration.json")["selection"]
    if selection["status"] != "passed":
        raise ValueError("Anchored calibration did not pass")
    return selection["chosen"]


def verbatim_share(case, old_chunks, new_chunks):
    """Share of cache-miss input tokens whose whole chunk text exists verbatim in the old version."""
    miss = sum(c["input_tokens_with_special"] for c in new_chunks if c["reuse_status"] == "cache_miss")
    present = present_but_uncached(case["old_text"], old_chunks, new_chunks)["unique_input_tokens"]
    return {"miss_input_tokens": miss, "present_verbatim_input_tokens": present}


def paired_summary(cases, rows_by_doc, seed):
    """Per language: common-success means, anchored-minus-baseline contrasts, band means, verbatim shares."""
    by_case = {c["document_id"]: c for c in cases}
    out = []
    for lang in ("zh", "en"):
        docs = sorted(d for d, m in rows_by_doc.items() if by_case[d]["language"] == lang)
        common = [d for d in docs if all(m in rows_by_doc[d] and rows_by_doc[d][m]["status"] == "success"
                                         for m in (METHOD,) + BASELINES)]
        entry = {"language": lang, "documents": len(docs), "common_success_documents": len(common),
                 "anchored_failures": sum(rows_by_doc[d].get(METHOD, {}).get("status") != "success" for d in docs),
                 "mean_recompute_fraction": {LABELS[m]: mean([recompute(rows_by_doc[d][m]) for d in common])
                                             for m in (METHOD,) + BASELINES},
                 "median_new_chunk_p50": {LABELS[m]: statistics.median(
                     rows_by_doc[d][m]["workload"]["new_chunk_tokens"]["p50"] for d in common) if common else None
                     for m in (METHOD,) + BASELINES},
                 "contrasts": [], "by_size_band": [], "verbatim_presence": {}}
        for b in BASELINES:
            diffs = [recompute(rows_by_doc[d][METHOD]) - recompute(rows_by_doc[d][b]) for d in common]
            entry["contrasts"].append({"contrast": f"anchored minus {LABELS[b]}", **bootstrap_interval(diffs, seed)})
        for band in sorted({by_case[d]["size_band"] for d in common}):
            ds = [d for d in common if by_case[d]["size_band"] == band]
            entry["by_size_band"].append({"size_band": band, "documents": len(ds), **{
                LABELS[m]: mean([recompute(rows_by_doc[d][m]) for d in ds]) for m in (METHOD,) + BASELINES}})
        for m in (METHOD,) + BASELINES:
            miss = sum(rows_by_doc[d][m]["verbatim"]["miss_input_tokens"] for d in common)
            present = sum(rows_by_doc[d][m]["verbatim"]["present_verbatim_input_tokens"] for d in common)
            entry["verbatim_presence"][LABELS[m]] = {"miss_input_tokens": miss, "present_verbatim_input_tokens": present,
                                                     "share": present / miss if miss else None}
        out.append(entry)
    return out


def cost(root, comparison, calibration, output, seed):
    comparison_manifest = verify_run(comparison)
    settings = chosen_settings(calibration)
    cases = read_json(comparison / "cases.json")
    baseline = read_json(comparison / "summary.json")
    meter = load_meter(root)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "anchored_cost_run_v1", "status": "running", "method": METHOD, "settings": settings,
                "seed": seed, "code_sha256": code_hashes(root),
                "comparison_manifest_sha256": digest((comparison / "manifest.json").read_bytes()),
                "calibration_manifest_sha256": digest((calibration / "manifest.json").read_bytes()),
                "label_provenance": comparison_manifest.get("label_provenance"),
                "question_source_binding_sha256": comparison_manifest.get("question_source_binding_sha256"),
                "human_gold": False, "embedding_model_called": False, "final_held_out_used": False,
                "baseline_methods": list(BASELINES)}
    try:
        write_json(output / "cases.json", cases)
        (output / "chunks").mkdir()
        rows, rows_by_doc = [], defaultdict(dict)
        for row in baseline["rows"]:
            if row["status"] == "success":
                data = read_json(comparison / "chunks" / f"{row['case_id']}--{row['method']}.json")
                case = next(c for c in cases if c["id"] == row["case_id"])
                row = {**row, "verbatim": verbatim_share(case, data["chunks"]["old"], data["chunks"]["new"])}
            rows_by_doc[row["document_id"]][row["method"]] = row
        for case in cases:
            row = {"case_id": case["id"], "document_id": case["document_id"], "topic_group": case["topic_group"],
                   "language": case["language"], "size_band": case["size_band"], "method": METHOD,
                   "settings": settings, "ER": None, "UAF": None,
                   "formal_metrics_na_reason": "natural_alignment_not_audited"}
            chunks = {}
            try:
                chunks = chunk_pair(case, meter, settings)
                row.update(status="success", workload=compare_payloads(chunks["old"], chunks["new"]),
                           no_op={"status": "success", "miss_input_tokens_estimated": 0})
                row["verbatim"] = verbatim_share(case, chunks["old"], chunks["new"])
            except Exception as exc:
                row.update(status="failed", error_type=type(exc).__name__, error=str(exc),
                           no_op={"status": "not_completed"})
            write_json(output / "chunks" / f"{case['id']}--{METHOD}.json", {"row": row, "chunks": chunks})
            rows.append(row)
            rows_by_doc[case["document_id"]][METHOD] = row
            print(case["id"], METHOD, row["status"], row.get("error", ""), flush=True)
        summary = {"schema": "anchored_cost_summary_v1", "status": "development_diagnostic", "method": METHOD,
                   "settings": settings, "documents": len(cases),
                   "language_counts": dict(Counter(c["language"] for c in cases)),
                   "rows": rows, "paired": paired_summary(cases, rows_by_doc, seed), "human_gold": False,
                   "limitations": ["Baseline rows are read from the frozen comparison run, not rerun",
                                   "Verbatim presence is exact-text evidence only, not an avoidable-cost oracle",
                                   "Cost only; retrieval quality needs a separate dense_retrieval run"]}
        write_json(output / "summary.json", summary)
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in output.glob("*.json") if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)
    return summary


def render_cost(summary, run_name):
    pct = lambda v: f"{100 * v:.1f}%" if v is not None else "NA"  # noqa: E731
    pts = lambda v: f"{100 * v:+.1f}" if v is not None else "NA"  # noqa: E731
    s = summary["settings"]
    lines = [f"# 锚定打包成本检查 {run_name}", "",
             f"方法：recursive 单元切分 + 内容锚定打包，max {s['max_tokens']}、min {s['min_tokens']}、mask_bits {s['mask_bits']}。"
             f"基线三法的行直接读自冻结比较运行，不重跑；配对差值按文档自助（seed {summary['seed'] if 'seed' in summary else ''}）。", ""]
    for e in summary["paired"]:
        lines += [f"## {e['language']}（{e['common_success_documents']}/{e['documents']} 篇四法共同成功，anchored 失败 {e['anchored_failures']}）", "",
                  "| 方法 | 平均重算比例 | 新版中位块长 | 未命中中逐字存在份额 |", "| --- | ---: | ---: | ---: |"]
        for m, v in e["mean_recompute_fraction"].items():
            vp = e["verbatim_presence"][m]
            lines.append(f"| {m} | {pct(v)} | {e['median_new_chunk_p50'][m]} | {pct(vp['share'])} |")
        lines += ["", "| 对照 | 篇数 | 差值（百分点） | 95% 自助区间 |", "| --- | ---: | ---: | ---: |"]
        for c in e["contrasts"]:
            ci = f"[{pts(c['ci95'][0])}, {pts(c['ci95'][1])}]" if c["ci95"] else "NA"
            lines.append(f"| {c['contrast']} | {c['documents']} | {pts(c['mean'])} | {ci} |")
        if e["by_size_band"]:
            heads = [k for k in e["by_size_band"][0] if k not in ("size_band", "documents")]
            lines += ["", "| 幅度 | 篇数 | " + " | ".join(heads) + " |", "| --- | ---: | " + " | ".join("---:" for _ in heads) + " |"]
            lines += [f"| {b['size_band']} | {b['documents']} | " + " | ".join(pct(b[h]) for h in heads) + " |" for b in e["by_size_band"]]
        lines.append("")
    lines += ["限制：" + "；".join(summary["limitations"]) + "。"]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- grid

def grid(root, grid_run, calibration, output, min_fraction=None):
    grid_manifest = read_json(grid_run / "manifest.json")
    if grid_manifest.get("natural_grid_status") != "completed_on_restored_inputs":
        raise ValueError("Grid run has no completed natural grid")
    settings = chosen_settings(calibration)
    plan = read_json(grid_run / "plan.json")
    cases = read_json(grid_run / "restored_cases.json")["cases"]
    historical = read_json(grid_run / "grid_rows.json")
    fraction = settings["min_tokens"] / settings["max_tokens"] if min_fraction is None else min_fraction
    meter = load_meter(root)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "anchored_grid_run_v1", "status": "running", "method": METHOD,
                "grid_manifest_sha256": digest((grid_run / "manifest.json").read_bytes()),
                "calibration_manifest_sha256": digest((calibration / "manifest.json").read_bytes()),
                "mask_bits": settings["mask_bits"], "min_fraction": fraction, "targets": plan["targets"],
                "code_sha256": code_hashes(root), "retrieval_rerun": False}
    try:
        rows = []
        for case in cases:
            for target in plan["targets"]:
                s = {"max_tokens": target, "min_tokens": max(1, int(target * fraction)), "mask_bits": settings["mask_bits"]}
                row = {k: case[k] for k in ("document_id", "cohort", "language", "size_band")}
                row.update(method=METHOD, target=target, settings=s, ER=None, UAF=None)
                try:
                    chunks = chunk_pair(case, meter, s)
                    row.update(status="success", workload=compare_payloads(chunks["old"], chunks["new"]), no_op_zero=True)
                except Exception as exc:
                    row.update(status="failed", error_type=type(exc).__name__, error=str(exc))
                rows.append(row)
                print("GRID", case["document_id"], METHOD, target, row["status"], flush=True)
        write_json(output / "grid_rows.json", rows)
        summary = grid_summary(rows, historical, plan)
        write_json(output / "grid_summary.json", summary)
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in output.glob("*.json") if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)
    return summary


def grid_summary(anchored_rows, historical_rows, plan):
    """Length-gated combinations of one target per method; anchored-minus-baseline ranges."""
    indexed = {}
    for r in list(historical_rows) + list(anchored_rows):
        key = (r["document_id"], r["method"], r["target"])
        if key in indexed:
            raise ValueError("Duplicate grid row")
        indexed[key] = r
    methods = (METHOD,) + BASELINES
    groups = sorted({(r["cohort"], r["language"]) for r in anchored_rows})
    combinations, ranges = [], []
    for cohort, language in groups:
        ids = sorted({r["document_id"] for r in anchored_rows if (r["cohort"], r["language"]) == (cohort, language)})
        gated = []
        for targets in itertools.product(plan["targets"], repeat=len(methods)):
            keys = list(zip(methods, targets))
            good = [d for d in ids if all((d, m, t) in indexed and indexed[d, m, t]["status"] == "success" for m, t in keys)]
            medians = {m: statistics.median(indexed[d, m, t]["workload"]["new_chunk_tokens"]["p50"] for d in good)
                       if good else None for m, t in keys}
            ratio = max(medians.values()) / min(medians.values()) if good else None
            passed = ratio is not None and ratio <= plan["length_ratio_limit"]
            means = {m: mean([recompute(indexed[d, m, t]) for d in good]) for m, t in keys}
            entry = {"cohort": cohort, "language": language, "targets": dict(keys), "common_documents": len(good),
                     "length_ratio": ratio, "length_gate_passed": passed, "mean_recompute": means,
                     "anchored_minus": {LABELS[b]: means[METHOD] - means[b] if good else None for b in BASELINES}}
            combinations.append(entry)
            if passed:
                gated.append(entry)
        ranges.append({"cohort": cohort, "language": language, "documents": len(ids),
                       "length_gated_combinations": len(gated), **{
                           f"anchored_minus_{LABELS[b]}_range": [min(g["anchored_minus"][LABELS[b]] for g in gated),
                                                                  max(g["anchored_minus"][LABELS[b]] for g in gated)]
                           if gated else None for b in BASELINES}})
    return {"status": "completed_on_restored_inputs", "anchored_rows": len(anchored_rows),
            "successful_anchored_rows": sum(r["status"] == "success" for r in anchored_rows),
            "combinations": combinations, "ranges": ranges}


def render_grid(summary, run_name):
    pts = lambda v: f"{100 * v:+.1f}"  # noqa: E731
    lines = [f"# 锚定打包参数网格 {run_name}", "",
             "每个组合为四法各取一个长度档；只汇总文档平衡中位块长两两在 15% 内的组合，"
             "报告 anchored 减各基线的平均重算差值范围（百分点）。基线行读自冻结网格运行。", "",
             "| 队列 | 语言 | 篇数 | 过闸组合 | anchored − fixed | anchored − recursive | anchored − CDC |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in summary["ranges"]:
        cells = []
        for b in ("fixed", "recursive", "CDC"):
            rng = r[f"anchored_minus_{b}_range"]
            cells.append(f"{pts(rng[0])} 到 {pts(rng[1])}" if rng else "NA")
        lines.append(f"| {r['cohort']} | {r['language']} | {r['documents']} | {r['length_gated_combinations']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- cli

def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--sources", type=Path, default=root / "runs/calibration_sources_002")
    c.add_argument("--calibration", type=Path, default=root / "runs/length_calibration_001")
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--targets", default="304,352,400,448")
    c.add_argument("--min-fractions", default="0.25,0.5")
    c.add_argument("--mask-bits", default="2,3,4,5")
    k = sub.add_parser("cost")
    k.add_argument("--comparison", type=Path, required=True)
    k.add_argument("--calibration", type=Path, required=True)
    k.add_argument("--output", type=Path, required=True)
    k.add_argument("--report", type=Path)
    k.add_argument("--seed", type=int, default=DEFAULT_SEED)
    g = sub.add_parser("grid")
    g.add_argument("--grid-run", type=Path, required=True)
    g.add_argument("--calibration", type=Path, required=True)
    g.add_argument("--output", type=Path, required=True)
    g.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.command == "calibrate":
        calibrate(root, args.sources, args.calibration, args.output,
                  [int(v) for v in args.targets.split(",")], [float(v) for v in args.min_fractions.split(",")],
                  [int(v) for v in args.mask_bits.split(",")])
    elif args.command == "cost":
        summary = cost(root, args.comparison, args.calibration, args.output, args.seed)
        summary["seed"] = args.seed
        if args.report:
            if args.report.exists():
                raise FileExistsError(args.report)
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(render_cost(summary, args.output.name), encoding="utf-8")
    else:
        summary = grid(root, args.grid_run, args.calibration, args.output)
        if args.report:
            if args.report.exists():
                raise FileExistsError(args.report)
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(render_grid(summary, args.output.name), encoding="utf-8")


if __name__ == "__main__":
    main()
