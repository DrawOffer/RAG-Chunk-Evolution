"""Generate paper tables, grouped bar charts, and retained raw scatter plots.

Inputs are read-only: reports/paper_summary_002.json (tables 1-2, figure 1),
reports/review_sensitivity_001.json (full-cohort grid ranges for table 2), reports/basic_validation_001.json
(development-grid ranges, recorded in figures_data.json only) and, when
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
SIZE_BANDS = ("small", "medium", "large", "extreme")
BAND_RANGES = (r"$\leq 5\%$", r"$(5,20]\%$", r"$(20,50]\%$", r"$>50\%$")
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
def rev(text):
    r"""Mark text changed in the C060 revision; main.tex renders \rev{} as plain text unless built marked."""
    return rf"\rev{{{text}}}"


def table1(summary):
    rows = {(t["language"], t["method"]): t for t in summary["primary"]["table1_common"]}
    full = {(t["language"], t["method"]): t for t in summary["primary"]["table1_full"]}
    total_failures = sum(t["chunk_failures"] for t in full.values())
    lines = [r"\begin{table}[t]", r"\centering", r"\caption{Mean recompute fraction and evidence recall@2048 "
             r"on the primary common-success cohort. Frozen parameters "
             rf"({rev('non-overlapping')} fixed 304, recursive 400, CDC 176--352 tokens). "
             rf"{rev('Succ.: successful/all primary articles.')} CDC failed on {total_failures} Chinese articles; "
             r"those runs are retained as NA.}",
             r"\label{tab:main}", r"\footnotesize", r"\setlength{\tabcolsep}{3.5pt}",
             r"\begin{tabular}{llrrrrr}", r"\toprule",
             rf"Lang. & Chunker & {rev('Succ.')} & $n$ & Recomp.\ (\%) & Recall (\%) & Med.\ len. \\", r"\midrule"]
    for language in LANGUAGES:
        for i, method in enumerate(METHODS):
            t, f = rows[(language, method)], full[(language, method)]
            lang = LANG_TITLE[language] if i == 0 else ""
            succ = rev(f"{f['documents'] - f['chunk_failures']}/{f['documents']}")
            lines.append(f"{lang} & {LABELS[method]} & {succ} & "
                         f"{t['documents_used']} & {pct(t['mean_recompute_fraction'])} & "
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


def review_grid_ranges(review, gate=1.15):
    """Length-matched ranges of the full-cohort cost grid (reports/review_sensitivity_001.json), primary cohort."""
    out = {}
    for group in review["groups"]:
        if group["cohort"] != "primary":
            continue
        g = next(x for x in group["gates"] if float(x["gate"]) == gate)
        out[group["language"]] = {"conditions": g["conditions"], "gate": gate,
                                  "recursive minus fixed": g["recursive_minus_fixed_range_pp"],
                                  "CDC minus fixed": g["cdc_minus_fixed_range_pp"],
                                  "CDC minus recursive": g["cdc_minus_recursive_range_pp"],
                                  "documents": group["common_across_targets"]}
    return out


def table2(summary, review):
    paired = {(d["language"], d["contrast"], d["metric"]): d for d in summary["primary"]["table2_paired"]}
    ranges = review_grid_ranges(review)
    # Since the C060 revision the last column comes from the full-cohort cost grid cited in Sec. V, not from the
    # earlier 24-article development grid (basic_validation_001), which stays in the supplement (S14).
    settings = ", ".join(f"{ranges[lang]['conditions']} {LANG_TITLE[lang]}" for lang in LANGUAGES)
    lines = [r"\begin{table*}[t]", r"\centering",
             r"\caption{Paired per-document differences at the frozen parameters (mean and 95\% bootstrap "
             r"interval over documents, percentage points) and the range of the same recompute difference across "
             rf"length-matched parameter settings in {rev(f'the full-cohort cost grid of Sec.~\\ref{{sec:results}} ({settings} settings;')} "
             r"a spread over settings, not an interval).}",
             r"\label{tab:paired}", r"\small", r"\begin{tabular}{llrrr}", r"\toprule",
             r"Lang. & Contrast & $\Delta$Recompute [95\% CI] & $\Delta$Recall [95\% CI] & "
             r"Grid range of $\Delta$Recompute \\", r"\midrule"]
    for language in LANGUAGES:
        for i, contrast in enumerate(CONTRASTS):
            rc = paired[(language, contrast, "recompute_fraction")]
            qu = paired[(language, contrast, "evidence_recall")]
            rng = ranges[language][contrast]
            rng_text = rev(f"{rng[0]:+.1f} to {rng[1]:+.1f}")
            lang = LANG_TITLE[language] if i == 0 else ""
            display_contrast = contrast[0].upper() + contrast[1:]
            lines.append(f"{lang} & {display_contrast} & {pp(rc['mean'])} [{pp(rc['ci95'][0])}, {pp(rc['ci95'][1])}] & "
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
    # Include every common-success article, including the smallest real edits.
    x_limits = (min(r["atom_edit_fraction"] for r in rows) * 0.75, 1.2)
    # Each language gets its own full-column file and independent paper figure.
    # Keep identical physical dimensions and scales for a fair visual comparison.
    data = {}
    documents_by_language = {}
    marker_sizes = {"fixed": 28, "recursive": 20, "steadlith_projected": 16}
    for language in LANGUAGES:
        fig, ax = plt.subplots(figsize=(COLUMN_WIDTH_IN, 2.9))
        ax.set_xscale("log")
        ax.grid(True, axis="y")
        documents_by_language[language] = len({
            (r["batch"], r["document_id"]) for r in rows if r["language"] == language
        })
        # Hollow circle/square outlines remain visible around the smaller filled
        # triangle when methods coincide. Do not jitter or aggregate observations.
        for order, method in enumerate(METHODS):
            pts = sorted((r["atom_edit_fraction"], r["recompute_fraction"]) for r in rows
                         if r["language"] == language and r["method"] == method)
            data[f"{language}/{method}"] = pts
            ax.scatter([p[0] for p in pts], [p[1] for p in pts],
                       s=marker_sizes[method], marker=MARKERS[method],
                       facecolors=COLORS[method] if method == "steadlith_projected" else "none",
                       edgecolors=COLORS[method], linewidths=0.65,
                       label=LABELS[method], alpha=0.85, zorder=3 + order)
        ax.set_ylabel("Recompute fraction", fontsize=9)
        ax.set_ylim(-0.035, 1.045)
        ax.set_xlim(*x_limits)
        ax.set_xlabel("Atom-level edit fraction (log scale)", fontsize=9)
        ax.tick_params(axis="both", which="major", labelsize=8)
        fig.text(0.16, 0.965, LANG_TITLE[language], fontsize=10, va="top")
        fig.text(0.98, 0.965, f"n = {documents_by_language[language]} articles",
                 fontsize=8, color="#52514e", ha="right", va="top")
        handles, labels = ax.get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.56, 0.905),
                   ncol=3, frameon=False, handletextpad=0.35, columnspacing=1.25,
                   borderaxespad=0, fontsize=8)
        # Explicit margins preserve exactly the same exported canvas per language.
        fig.subplots_adjust(left=0.16, right=0.98, bottom=0.18, top=0.805)
        target = path.with_name(f"{path.stem}_{language}{path.suffix}")
        fig.savefig(target, metadata=PDF_META if target.suffix == ".pdf" else None)
        plt.close(fig)
    return {"documents": len({(r["batch"], r["document_id"]) for r in rows}),
            "layout": "separate_full_column_language_figures",
            "documents_by_language": documents_by_language, "x_limits": x_limits, "points": data}


def band_means_data(summary):
    """Use exactly the frozen descriptive aggregates also used by Table III."""
    by = {(r["language"], r["size_band"], r["method"]): r
          for r in summary["primary"]["by_size_band"]}
    points = {}
    for language in LANGUAGES:
        for band in SIZE_BANDS:
            cells = [by[(language, band, method)] for method in METHODS]
            if len({c["documents"] for c in cells}) != 1:
                raise ValueError(f"Non-paired size-band counts: {language}/{band}")
            for method, cell in zip(METHODS, cells):
                points[f"{language}/{band}/{method}"] = {
                    "mean": cell["mean_recompute_fraction"], "documents": cell["documents"]}
    return {"source": "primary.by_size_band", "statistic": "arithmetic_mean",
            "descriptive_only": True, "bands": list(SIZE_BANDS), "points": points}


def figure_band_means(data, path):
    """One full-column grouped bar chart per language, using frozen band means (2.4 in tall since the C060 revision)."""
    for language in LANGUAGES:
        fig, ax = plt.subplots(figsize=(COLUMN_WIDTH_IN, 2.4))
        counts = [data["points"][f"{language}/{band}/{METHODS[0]}"]["documents"]
                  for band in SIZE_BANDS]
        ax.set_axisbelow(True)
        ax.grid(True, axis="y")
        for order, method in enumerate(METHODS):
            xs, ys = [], []
            for index, band in enumerate(SIZE_BANDS):
                cell = data["points"][f"{language}/{band}/{method}"]
                # Missing groups remain missing, never a zero-valued mean.
                if cell["documents"] and cell["mean"] is not None:
                    xs.append(index + (order - 1) * 0.32)
                    ys.append(100 * cell["mean"])
            bars = ax.bar(xs, ys, width=0.25, color=COLORS[method],
                          edgecolor="white", linewidth=0.4, label=LABELS[method], zorder=3)
            ax.bar_label(bars, labels=[f"{y:.1f}" for y in ys], padding=3, fontsize=6.5)
        ax.set_xlim(-0.55, 3.55)
        ax.set_ylim(0, 100)
        ax.set_yticks(range(0, 101, 20))
        ax.set_ylabel("Mean recompute fraction (%)", fontsize=9)
        ax.set_xticks(range(4), [f"{b.title()}\n{r}\nn = {n}"
                               for b, r, n in zip(SIZE_BANDS, BAND_RANGES, counts)])
        ax.tick_params(axis="both", labelsize=8)
        ax.tick_params(axis="x", length=0, pad=6)
        ax.set_xlabel("Atom-level edit-size band", fontsize=9, labelpad=6)
        fig.text(0.17, 0.958, LANG_TITLE[language], fontsize=10, va="top")
        fig.text(0.98, 0.958, f"n = {sum(counts)} articles", fontsize=8,
                 color="#52514e", ha="right", va="top")
        handles, labels = ax.get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.56, 0.885),
                   ncol=3, frameon=False, handletextpad=0.35, columnspacing=1.25,
                   borderaxespad=0, fontsize=8)
        fig.subplots_adjust(left=0.17, right=0.98, bottom=0.35, top=0.764)
        target = path.with_name(f"{path.stem}_{language}{path.suffix}")
        fig.savefig(target, metadata=PDF_META if target.suffix == ".pdf" else None)
        plt.close(fig)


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


def run(summary_path, validation_path, output, coverage_path=None, fraction=0.01, png=False,
        review_path=Path("reports/review_sensitivity_001.json")):
    summary = read_json(summary_path)
    validation = read_json(validation_path)
    review = read_json(review_path)
    figures, tables = output / "figures", output / "tables"
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    record = {"schema": "paper_figures_v1", "inputs": {"summary": str(summary_path), "validation": str(validation_path)}}

    tex, meta = table1(summary)
    (tables / "tab1_main.tex").write_text(tex)
    tex, ranges = table2(summary, review)
    (tables / "tab2_paired.tex").write_text(tex)
    for name, tex in supplementary_tables(summary).items():
        (tables / name).write_text(tex)
    record["table1"] = meta
    record["table2_sensitivity_ranges_pp"] = ranges
    record["inputs"]["review_grid"] = str(review_path)
    record["development_grid_ranges_pp"] = sensitivity_ranges(validation)

    record["figure1"] = figure1(summary, figures / "fig1_edit_vs_recompute.pdf")
    record["edit_band_means"] = band_means_data(summary)
    figure_band_means(record["edit_band_means"], figures / "fig_edit_band_means.pdf")
    if png:
        figure1(summary, figures / "fig1_edit_vs_recompute.png")
        figure_band_means(record["edit_band_means"], figures / "fig_edit_band_means.png")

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
    parser.add_argument("--review-grid", type=Path, default=Path("reports/review_sensitivity_001.json"),
                        help="full-cohort cost grid report for the last column of Table II")
    args = parser.parse_args()
    record = run(args.summary, args.validation, args.output, args.coverage, args.fraction, args.png,
                 args.review_grid)
    print(json.dumps({k: v for k, v in record.items() if k != "figure1"}, ensure_ascii=False, indent=1)[:1500])


if __name__ == "__main__":
    main()
