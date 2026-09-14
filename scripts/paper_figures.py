"""Generate the paper's two tables and two figures from frozen JSON reports.

Inputs are read-only: reports/paper_summary_002.json (tables 1-2, figure 1),
reports/basic_validation_001.json (parameter-sensitivity ranges for table 2) and, when
available locally, runs/calibrated_coverage_001/coverage.json (figure 2, controlled edits).
Output is deterministic: no timestamps in PDFs, fixed ordering, numbers written to
figures_data.json so every plotted value is traceable.
"""
import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import read_json, write_json  # noqa: E402

METHODS = ("fixed", "recursive", "steadlith_projected")
LABELS = {"fixed": "Fixed", "recursive": "Recursive", "steadlith_projected": "CDC"}
# Categorical slots 1-3 of the validated reference palette (all-pairs CVD-safe); fixed order.
COLORS = {"fixed": "#2a78d6", "recursive": "#eb6834", "steadlith_projected": "#1baf7a"}
MARKERS = {"fixed": "o", "recursive": "s", "steadlith_projected": "^"}
LANGUAGES = ("zh", "en")
LANG_TITLE = {"zh": "Chinese", "en": "English"}
COLUMN_WIDTH_IN = 3.5  # IEEE single column
CONTRASTS = ("recursive minus fixed", "CDC minus fixed", "CDC minus recursive")
POSITIONS = ("head", "middle", "tail")

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#8a8984", "axes.linewidth": 0.6, "grid.color": "#e6e5e0", "grid.linewidth": 0.5,
    "xtick.color": "#52514e", "ytick.color": "#52514e", "text.color": "#0b0b0b", "axes.labelcolor": "#0b0b0b",
    "pdf.fonttype": 42, "savefig.dpi": 300})
PDF_META = {"CreationDate": None, "ModDate": None, "Producer": None, "Creator": None}


def pct(value, digits=1):
    return "--" if value is None else f"{100 * value:.{digits}f}"


def pp(value, digits=1):
    return "--" if value is None else f"{100 * value:+.{digits}f}"


def save(fig, path):
    fig.savefig(path, bbox_inches="tight", metadata=PDF_META if path.suffix == ".pdf" else None)
    plt.close(fig)


# ---------------------------------------------------------------- tables
def table1(summary):
    rows = {(t["language"], t["method"]): t for t in summary["primary"]["table1_common"]}
    failures = {(t["language"], t["method"]): t["chunk_failures"] for t in summary["primary"]["table1_full"]}
    total_failures = sum(failures.values())
    lines = [r"\begin{table}[t]", r"\centering", r"\caption{Mean recompute fraction and AI-reviewed evidence recall@2048 "
             r"on the primary cohort, documents where all three chunkers succeeded. Frozen parameters "
             rf"(fixed 304, recursive 400, CDC 176--352 tokens). CDC failed on {total_failures} Chinese articles; "
             r"see supplement.}",
             r"\label{tab:main}", r"\footnotesize", r"\setlength{\tabcolsep}{4pt}",
             r"\begin{tabular}{llrrrr}", r"\toprule",
             r"Lang. & Chunker & $n$ & Recomp.\ (\%) & Recall (\%) & Med.\ len. \\", r"\midrule"]
    for language in LANGUAGES:
        for i, method in enumerate(METHODS):
            t = rows[(language, method)]
            lang = LANG_TITLE[language] if i == 0 else ""
            lines.append(f"{lang} & {LABELS[method]} & {t['documents_used']} & {pct(t['mean_recompute_fraction'])} & "
                         f"{pct(t['mean_evidence_recall'])} & {t['median_chunk_p50']:.0f} \\\\")
        if language == "zh":
            lines.append(r"\addlinespace")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(lines), {"chunk_failures_total": total_failures}


def sensitivity_ranges(validation):
    """CDC-minus-baseline ranges (pp) over aggregate-length-matched grid conditions, primary cohort."""
    out = {}
    for group in validation["groups"]:
        if group["cohort"] != "primary_ai_consistent":
            continue
        for r in group["ranges"]:
            if r["condition_filter"] == "aggregate_length_pass":
                out[group["language"]] = {"conditions": r["conditions"],
                                          "CDC minus fixed": r["CDC_minus_fixed_range_pp"],
                                          "CDC minus recursive": r["CDC_minus_recursive_range_pp"],
                                          "documents": group["constant_pool_documents"]}
    return out


def table2(summary, validation):
    paired = {(d["language"], d["contrast"], d["metric"]): d for d in summary["primary"]["table2_paired"]}
    ranges = sensitivity_ranges(validation)
    lines = [r"\begin{table*}[t]", r"\centering",
             r"\caption{Paired per-document differences at the frozen parameters (mean and 95\% bootstrap "
             r"interval over documents, percentage points) and the range of the same recompute difference across "
             r"length-matched parameter settings in the sensitivity grid (a spread over settings, not an interval).}",
             r"\label{tab:paired}", r"\small", r"\begin{tabular}{llrrr}", r"\toprule",
             r"Lang. & Contrast & $\Delta$Recompute [95\% CI] & $\Delta$Recall [95\% CI] & Grid range of $\Delta$Recompute \\", r"\midrule"]
    for language in LANGUAGES:
        for i, contrast in enumerate(CONTRASTS):
            rc = paired[(language, contrast, "recompute_fraction")]
            qu = paired[(language, contrast, "evidence_recall")]
            rng = ranges.get(language, {}).get(contrast)
            rng_text = f"{rng[0]:+.1f} to {rng[1]:+.1f}" if rng else "--"
            lang = LANG_TITLE[language] if i == 0 else ""
            lines.append(f"{lang} & {contrast} & {pp(rc['mean'])} [{pp(rc['ci95'][0])}, {pp(rc['ci95'][1])}] & "
                         f"{pp(qu['mean'])} [{pp(qu['ci95'][0])}, {pp(qu['ci95'][1])}] & {rng_text} \\\\")
        if language == "zh":
            lines.append(r"\addlinespace")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    return "\n".join(lines), ranges


def supplementary_tables(summary):
    out = {}
    full = {(t["language"], t["method"]): t for t in summary["primary"]["table1_full"]}
    lines = [r"\begin{tabular}{llrrr}", r"\toprule", r"Lang. & Chunker & $n$ & Failures & Recompute (\%) \\", r"\midrule"]
    for language in LANGUAGES:
        for method in METHODS:
            t = full[(language, method)]
            lines.append(f"{LANG_TITLE[language]} & {LABELS[method]} & {t['documents_used']} & {t['chunk_failures']} & "
                         f"{pct(t['mean_recompute_fraction'])} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    out["tab_s_full.tex"] = "\n".join(lines)
    diag = {(t["language"], t["method"]): t for t in summary["diagnostic"]["table_common"]}
    diag_lines = [r"\addlinespace"]
    for language in LANGUAGES:
        present = [diag.get((language, method)) for method in METHODS]
        if not any(t and t["documents_used"] for t in present):
            continue
        for i, method in enumerate(METHODS):
            t = diag.get((language, method))
            if not (t and t["documents_used"]):
                continue
            lang = f"{LANG_TITLE[language]} (diag.)" if i == 0 else ""
            diag_lines.append(f"{lang} & {LABELS[method]} & {t['documents_used']} & {t['chunk_failures']} & "
                              f"{pct(t['mean_recompute_fraction'])} \\\\")
    out["tab4_full.tex"] = "\n".join([
        r"\begin{table}[t]", r"\centering",
        r"\caption{Mean recompute fraction on the full primary cohort, with chunking failures counted as missing rather "
        r"than zero, and on the source-reservation diagnostic cohort (separate retrieval "
        r"pool, so its absolute values are not comparable with the primary rows).}",
        r"\label{tab:full}", r"\footnotesize", r"\setlength{\tabcolsep}{4pt}", *lines[:-3], *diag_lines,
        r"\bottomrule", r"\end{tabular}", r"\end{table}", ""])

    bands = summary["primary"]["by_size_band"]
    by = {(b["language"], b["size_band"], b["method"]): b for b in bands}
    band_counts = [b["documents"] for b in bands if b["method"] == METHODS[0] and b["documents"]]
    lines = [r"\begin{tabular}{llrrrr}", r"\toprule", r"Lang. & Band & $n$ & Fixed & Recursive & CDC \\", r"\midrule"]
    for language in LANGUAGES:
        for band in ("small", "medium", "large", "extreme"):
            cells = [by[(language, band, m)] for m in METHODS]
            if cells[0]["documents"] == 0:
                continue
            lines.append(f"{LANG_TITLE[language]} & {band} & {cells[0]['documents']} & "
                         + " & ".join(pct(c["mean_recompute_fraction"]) for c in cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    out["tab_s_bands.tex"] = "\n".join(lines)
    out["tab3_bands.tex"] = "\n".join([
        r"\begin{table}[t]", r"\centering",
        r"\caption{Mean recompute fraction (\%) by edit-size band on the common-success pool, frozen parameters. "
        r"Bands are assigned on the atom-level edit fraction before chunking (small $\le 5\%$, medium $\le 20\%$, "
        rf"large $\le 50\%$, extreme above). With {min(band_counts)} to {max(band_counts)} articles per band the rows "
        r"are descriptive only.}",
        r"\label{tab:bands}", r"\footnotesize", r"\setlength{\tabcolsep}{4pt}", *lines[:-1], r"\end{table}", ""])

    diag = {(t["language"], t["method"]): t for t in summary["diagnostic"]["table_common"]}
    lines = [r"\begin{tabular}{llrrr}", r"\toprule",
             r"Lang. & Chunker & $n$ & Recompute (\%) & Recall (\%) \\", r"\midrule"]
    for language in LANGUAGES:
        present = [diag.get((language, method)) for method in METHODS]
        if not any(t and t["documents_used"] for t in present):
            continue
        for i, method in enumerate(METHODS):
            t = diag.get((language, method))
            if not (t and t["documents_used"]):
                continue
            lang = LANG_TITLE[language] if i == 0 else ""
            lines.append(f"{lang} & {LABELS[method]} & {t['documents_used']} & "
                         f"{pct(t['mean_recompute_fraction'])} & "
                         f"{pct(t['mean_evidence_recall'])} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    out["tab_s_diagnostic.tex"] = "\n".join(lines)
    return out


# ---------------------------------------------------------------- figures
def figure1(summary, path):
    rows = [r for r in summary["per_document"] if r["role"] == "primary" and r["common_success"]]
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_WIDTH_IN, 2.3), sharey=True)
    data = {}
    for ax, language in zip(axes, LANGUAGES):
        ax.set_title(LANG_TITLE[language], loc="left")
        ax.set_xscale("log")
        ax.grid(True, axis="y")
        # One thin grey connector per article joins its three chunker points, so the
        # within-article spread is visible even where markers overlap.
        per_doc = defaultdict(list)
        for r in rows:
            if r["language"] == language:
                per_doc[(r["batch"], r["document_id"])].append(r)
        for group in per_doc.values():
            ys = [r["recompute_fraction"] for r in group]
            ax.plot([group[0]["atom_edit_fraction"]] * 2, [min(ys), max(ys)], color="#b9b9b6",
                    linewidth=0.7, solid_capstyle="round", zorder=1)
        for method in METHODS:
            pts = sorted((r["atom_edit_fraction"], r["recompute_fraction"]) for r in rows
                         if r["language"] == language and r["method"] == method)
            data[f"{language}/{method}"] = pts
            ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=22, marker=MARKERS[method],
                       facecolors=COLORS[method], edgecolors="white", linewidths=0.6,
                       label=LABELS[method], alpha=0.85, zorder=3)
        ax.set_xlabel("Atom-level edit fraction")
        ax.set_ylim(0, 1.02)
        ax.set_xlim(0.002, 1.2)
    axes[0].set_ylabel("Recompute fraction")
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, handletextpad=0.3,
               columnspacing=1.2, bbox_to_anchor=(0.55, 1.08))
    fig.tight_layout(w_pad=0.6)
    save(fig, path)
    return {"documents": len({(r["batch"], r["document_id"]) for r in rows}), "points": data}


def figure2_data(coverage, fraction):
    """Mean recompute fraction by insertion position, per language, over cases where all chunkers succeeded."""
    grouped = defaultdict(list)
    counts = defaultdict(set)
    for case in coverage["cases"]:
        if case.get("operation") != "insert" or case.get("requested_fraction") != fraction:
            continue
        results = {r["method"]: r for r in case["results"]}
        if not all(results.get(m, {}).get("status") == "success" for m in METHODS):
            continue
        for method in METHODS:
            grouped[(case["language"], case["position"], method)].append(results[method]["recompute_input_fraction"])
            counts[(case["language"], case["position"])].add(case["document_id"])
    return {f"{lang}/{pos}/{m}": {"mean": statistics.mean(v), "documents": len(counts[(lang, pos)])}
            for (lang, pos, m), v in grouped.items()}


def figure2(data, path, fraction):
    fig, axes = plt.subplots(1, 2, figsize=(COLUMN_WIDTH_IN, 1.9), sharey=True)
    for ax, language in zip(axes, LANGUAGES):
        ax.set_title(LANG_TITLE[language], loc="left")
        ax.grid(True, axis="y")
        for method in METHODS:
            ys = [data.get(f"{language}/{pos}/{method}", {}).get("mean") for pos in POSITIONS]
            ax.plot(range(len(POSITIONS)), ys, color=COLORS[method], marker=MARKERS[method], markersize=4,
                    linewidth=1.6, label=LABELS[method], markeredgecolor="#fcfcfb", markeredgewidth=0.5)
        ax.set_xticks(range(len(POSITIONS)), ["start", "middle", "end"])
        ax.set_xlabel(f"Position of a {fraction:.0%} insertion")
        ax.set_ylim(0, 1.05)
    axes[0].set_ylabel("Recompute fraction")
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, handletextpad=0.3,
               columnspacing=1.2, bbox_to_anchor=(0.55, 1.08))
    fig.tight_layout(w_pad=0.6)
    save(fig, path)


def run(summary_path, validation_path, output, coverage_path=None, fraction=0.01, png=False):
    summary = read_json(summary_path)
    validation = read_json(validation_path)
    figures, tables = output / "figures", output / "tables"
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    record = {"schema": "paper_figures_v1", "inputs": {"summary": str(summary_path), "validation": str(validation_path)}}

    tex, meta = table1(summary)
    (tables / "tab1_main.tex").write_text(tex)
    tex, ranges = table2(summary, validation)
    (tables / "tab2_paired.tex").write_text(tex)
    for name, tex in supplementary_tables(summary).items():
        (tables / name).write_text(tex)
    record["table1"] = meta
    record["table2_sensitivity_ranges_pp"] = ranges

    record["figure1"] = figure1(summary, figures / "fig1_edit_vs_recompute.pdf")
    if png:
        figure1(summary, figures / "fig1_edit_vs_recompute.png")

    if coverage_path and Path(coverage_path).exists():
        data = figure2_data(read_json(coverage_path), fraction)
        figure2(data, figures / "fig2_position.pdf", fraction)
        if png:
            figure2(data, figures / "fig2_position.png", fraction)
        record["figure2"] = {"coverage": str(coverage_path), "fraction": fraction, "points": data}
    else:
        record["figure2"] = {"status": "skipped_no_coverage_run", "coverage": str(coverage_path)}
    write_json(output / "figures_data.json", record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("reports/paper_summary_002.json"))
    parser.add_argument("--validation", type=Path, default=Path("reports/basic_validation_001.json"))
    parser.add_argument("--coverage", type=Path, default=Path("runs/calibrated_coverage_001/coverage.json"))
    parser.add_argument("--fraction", type=float, default=0.01)
    parser.add_argument("--output", type=Path, default=Path("paper"))
    parser.add_argument("--png", action="store_true", help="also write PNG previews")
    args = parser.parse_args()
    record = run(args.summary, args.validation, args.output, args.coverage, args.fraction, args.png)
    print(json.dumps({k: v for k, v in record.items() if k != "figure1"}, ensure_ascii=False, indent=1)[:1500])


if __name__ == "__main__":
    main()
