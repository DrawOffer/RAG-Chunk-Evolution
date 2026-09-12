"""External consistency check: recompute fraction on arXivEdits version pairs, cost only.

Reconstructs each paper version from the arXivEdits sentence JSON (local, not in
the repository), keeps one consecutive version pair per paper, applies the three
frozen chunkers with the paper's parameters, and reports recompute fractions with
paired bootstrap intervals. No questions, labels or retrieval. The corpus is not
ours and its extraction noise is not characterised, so the result is reported as a
direction check, never merged into the primary tables.
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from paper_summary import bootstrap_interval, mean  # noqa: E402
from revision_coverage import edit_profile  # noqa: E402

METHODS = ("fixed", "recursive", "steadlith_projected")
LABELS = {"fixed": "fixed", "recursive": "recursive", "steadlith_projected": "CDC"}
CONTRASTS = (("recursive", "fixed"), ("steadlith_projected", "fixed"), ("steadlith_projected", "recursive"))
EXPERIMENT_ID = "arxivedits_cost_check_001"


def reconstruct(sentences):
    """Join sentence texts in id order; '#' lines are headings and start a new block.

    arXivEdits carries no paragraph boundaries, so sentences within a section are
    joined with single spaces and sections are separated by blank lines.
    """
    def key(k):
        return (0, int(k)) if k.isdigit() else (1, k)
    blocks, current = [], []
    for sid in sorted(sentences, key=key):
        text = sentences[sid].strip()
        if not text:
            continue
        if text.startswith("#"):
            if current:
                blocks.append(" ".join(current))
                current = []
            blocks.append(text)
        else:
            current.append(text)
    if current:
        blocks.append(" ".join(current))
    return "\n\n".join(blocks)


def version_pairs(documents):
    """First numerically consecutive version pair per paper, in sorted paper order."""
    pairs = []
    for doc_id in sorted(documents):
        doc = documents[doc_id]
        keys = sorted((k for k in doc if k.isdigit()), key=int)
        for a, b in zip(keys, keys[1:]):
            if int(b) == int(a) + 1:
                pairs.append((doc_id, a, b))
                break
    return pairs


def eligible_cases(documents, count_tokens, min_tokens=1024, max_tokens=20000):
    cases, rejected = [], []
    for doc_id, a, b in version_pairs(documents):
        old, new = reconstruct(documents[doc_id][a]), reconstruct(documents[doc_id][b])
        tokens = (count_tokens(old), count_tokens(new))
        if not all(min_tokens <= t <= max_tokens for t in tokens):
            rejected.append({"document_id": doc_id, "reason": "length", "tokens": tokens})
            continue
        profile = edit_profile(old, new)
        if profile["atom_edit_fraction"] in (None, 0):
            rejected.append({"document_id": doc_id, "reason": "no_visible_edit", "tokens": tokens})
            continue
        cases.append({"document_id": doc_id, "old_version": a, "new_version": b, "old_text": old, "new_text": new,
                      "source_tokens": tokens, "atom_edit_fraction": profile["atom_edit_fraction"], "size_band": profile["size_band"],
                      "source_sha256": [digest(old), digest(new)],
                      "license": documents[doc_id].get("license", {})})
    return cases, rejected


def sample_cases(cases, size, seed):
    ids = sorted(c["document_id"] for c in cases)
    chosen = set(random.Random(seed).sample(ids, min(size, len(ids))))
    return [c for c in cases if c["document_id"] in chosen]


def run_chunkers(cases, splitter, compare):
    """splitter(text, method) -> chunks; compare(old_chunks, new_chunks) -> workload."""
    rows = []
    for case in cases:
        for method in METHODS:
            row = {"document_id": case["document_id"], "method": method, "size_band": case["size_band"],
                   "atom_edit_fraction": case["atom_edit_fraction"]}
            try:
                old, new = splitter(case["old_text"], method), splitter(case["new_text"], method)
                if compare(old, splitter(case["old_text"], method))["miss_input_tokens_estimated"] != 0:
                    raise ValueError("No-op produced recomputation")
                w = compare(old, new)
                row.update(status="success", recompute_fraction=1 - w["saved_input_fraction"],
                           chunk_p50=w["new_chunk_tokens"]["p50"], new_chunks=w["new_chunks"])
            except Exception as exc:  # failures are kept, never imputed
                row.update(status="failed", error_type=type(exc).__name__, error=str(exc))
            rows.append(row)
    return rows


def summarise(rows, seed):
    by_doc = {}
    for r in rows:
        by_doc.setdefault(r["document_id"], {})[r["method"]] = r
    common = sorted(d for d, m in by_doc.items() if all(m[x]["status"] == "success" for x in METHODS))
    table = []
    for method in METHODS:
        ok = [by_doc[d][method] for d in common]
        table.append({"method": method, "documents": len(ok), "pool": "common_success",
                      "chunk_failures": sum(r["status"] != "success" for r in rows if r["method"] == method),
                      "mean_recompute_fraction": mean([r["recompute_fraction"] for r in ok]),
                      "median_chunk_p50": statistics.median([r["chunk_p50"] for r in ok]) if ok else None})
    paired = []
    for a, b in CONTRASTS:
        diffs = [by_doc[d][a]["recompute_fraction"] - by_doc[d][b]["recompute_fraction"] for d in common]
        paired.append({"contrast": f"{LABELS[a]} minus {LABELS[b]}", **bootstrap_interval(diffs, seed)})
    bands = {}
    for d in common:
        bands.setdefault(by_doc[d]["fixed"]["size_band"], []).append(d)
    by_band = [{"size_band": band, "documents": len(ds),
                **{LABELS[m]: mean([by_doc[d][m]["recompute_fraction"] for d in ds]) for m in METHODS}}
               for band, ds in sorted(bands.items())]
    return {"documents": len(by_doc), "common_success_documents": len(common), "table": table,
            "paired": paired, "by_size_band": by_band}


def render(summary, meta):
    t = {r["method"]: r for r in summary["table"]}
    pct = lambda v: f"{100 * v:.1f}%" if v is not None else "NA"  # noqa: E731
    rejected = "、".join(f"{reason}={count}" for reason, count in meta["rejection_reasons"].items()) or "无"
    lines = [f"# arXivEdits 外部一致性检查 {meta['experiment_id']}", "",
             f"来源：arXivEdits 本地 JSON（sha256 `{meta['input_sha256'][:16]}…`），{meta['papers_in_file']} 篇，"
             f"{meta['eligible']} 篇满足长度与可见修改条件，按 seed {meta['seed']} 抽 {summary['documents']} 篇，"
             f"三法共同成功 {summary['common_success_documents']} 篇。拒绝 {meta['rejected']} 篇（{rejected}）。"
             "只测重算比例，无问题、标签或检索；冻结参数与论文相同。", "",
             "每篇由句子文本按 id 顺序拼回，`#` 行作标题；语料没有段落边界，段内句子以空格连接，节间空行。抽取噪声（占位符、引用清理）未刻画，结果只作方向检查，不并入主表。", "",
             "| 方法 | 篇数 | 失败 | 平均重算比例 | 新版中位块长 |", "| --- | ---: | ---: | ---: | ---: |"]
    lines += [f"| {LABELS[m]} | {t[m]['documents']} | {t[m]['chunk_failures']} | {pct(t[m]['mean_recompute_fraction'])} | "
              f"{t[m]['median_chunk_p50'] if t[m]['median_chunk_p50'] is not None else 'NA'} |" for m in METHODS]
    lines += ["", "| 对照 | 篇数 | 差值（百分点） | 95% 自助区间 |", "| --- | ---: | ---: | ---: |"]
    for p in summary["paired"]:
        ci = f"[{100 * p['ci95'][0]:+.1f}, {100 * p['ci95'][1]:+.1f}]" if p["ci95"] else "NA（少于 3 篇）"
        lines.append(f"| {p['contrast']} | {p['documents']} | {100 * p['mean']:+.1f} | {ci} |" if p["mean"] is not None
                     else f"| {p['contrast']} | 0 | NA | NA |")
    lines += ["", "| 幅度 | 篇数 | fixed | recursive | CDC |", "| --- | ---: | ---: | ---: | ---: |"]
    lines += [f"| {b['size_band']} | {b['documents']} | {pct(b['fixed'])} | {pct(b['recursive'])} | {pct(b['CDC'])} |"
              for b in summary["by_size_band"]]
    lines += ["", "限制：非本文构建的语料，版本文本经 PDF/LaTeX 抽取；没有段落边界，对 recursive 不利也可能有利，方向未知；"
              "块长未按此语料重新校准；不报检索质量。"]
    return "\n".join(lines) + "\n"


def run(root: Path, input_path: Path, output: Path, size: int, seed: int, report: Path | None):
    if output.exists():
        raise ValueError("Run directory exists; use a new numbered directory")
    if report and report.exists():
        raise ValueError("Report exists; historical reports are not overwritten")
    from chunking_pilot import TokenMeter, compare_payloads
    from length_calibration import split_text
    from tokenizers import Tokenizer
    cfg = read_json(root / "configs/wikipedia_bilingual_001.json")["tokenizer"]
    tok = root / cfg["path"]
    if digest(tok.read_bytes()) != cfg["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tok)))
    settings = read_json(root / "configs/supplement_experiment_001.json")["method_settings"]
    raw = input_path.read_bytes()
    documents = __import__("json").loads(raw)
    count = lambda text: len(meter.encode(text).ids)  # noqa: E731
    cases, rejected = eligible_cases(documents, count)
    chosen = sample_cases(cases, size, seed)
    rows = run_chunkers(chosen, lambda text, m: split_text(text, meter, m, settings[m], root), compare_payloads)
    summary = summarise(rows, seed)
    output.mkdir(parents=True)
    rejection_reasons = dict(sorted(Counter(r["reason"] for r in rejected).items()))
    meta = {"experiment_id": EXPERIMENT_ID, "input_sha256": digest(raw), "input_bytes": len(raw), "papers_in_file": len(documents),
            "eligible": len(cases), "rejected": len(rejected), "rejection_reasons": rejection_reasons,
            "seed": seed, "sample_size": size, "settings": settings,
            "tokenizer_sha256": cfg["sha256"], "article_text_included": False, "questions_or_retrieval": False,
            "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                "scripts/arxivedits_cost_check.py", "scripts/chunking_pilot.py", "scripts/length_calibration.py",
                "scripts/steadlith_adapter.py")}}
    write_json(output / "cases_meta.json", [{k: v for k, v in c.items() if k not in ("old_text", "new_text")} for c in chosen])
    write_json(output / "rejected.json", rejected)
    write_json(output / "rows.json", rows)
    write_json(output / "summary.json", {"schema": "arxivedits_cost_check_v1", **meta, **summary})
    meta["output_sha256"] = {p.name: digest(p.read_bytes()) for p in sorted(output.glob("*.json"))}
    write_json(output / "manifest.json", {"schema": "arxivedits_cost_check_manifest_v1", "status": "success", **meta})
    if report:
        report.write_text(render(summary, meta), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="local arXivEdits JSON (never committed)")
    parser.add_argument("--output", type=Path, default=Path("runs/arxivedits_cost_check_001"))
    parser.add_argument("--report", type=Path, default=Path("reports/arxivedits_cost_check_001.md"))
    parser.add_argument("--size", type=int, default=30)
    parser.add_argument("--seed", type=int, default=20260911)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    s = run(args.root, args.input, args.output, args.size, args.seed, args.report)
    print(f"{s['common_success_documents']}/{s['documents']} common-success papers -> {args.report}")


if __name__ == "__main__":
    main()
