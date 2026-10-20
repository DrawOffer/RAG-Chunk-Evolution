import statistics
from pathlib import Path

import pytest
from dataset_pilot import read_json, write_json

pytest.importorskip("matplotlib")
import matplotlib.pyplot as plt  # noqa: E402
from paper_figures import (  # noqa: E402
    band_means_data,
    figure2_data,
    figure_band_means,
    run,
    sensitivity_ranges,
)

REPO = Path(__file__).resolve().parents[1]
SUMMARY = REPO / "reports/paper_summary_001.json"
SCALED_SUMMARY = REPO / "reports/paper_summary_002.json"
VALIDATION = REPO / "reports/basic_validation_001.json"


def coverage_fixture():
    cases = []
    for doc, lang in (("a", "zh"), ("b", "en")):
        for pos, vals in (("head", (1.0, 0.2, 0.4)), ("middle", (0.5, 0.2, 0.3)), ("tail", (0.1, 0.1, 0.1))):
            cases.append({"document_id": doc, "language": lang, "operation": "insert", "position": pos,
                          "requested_fraction": 0.01,
                          "results": [{"method": m, "status": "success", "recompute_input_fraction": v}
                                      for m, v in zip(("fixed", "recursive", "steadlith_projected"), vals)]})
    cases.append({"document_id": "a", "language": "zh", "operation": "insert", "position": "head", "requested_fraction": 0.01,
                  "results": [{"method": "fixed", "status": "success", "recompute_input_fraction": 0.0},
                              {"method": "recursive", "status": "success", "recompute_input_fraction": 0.0},
                              {"method": "steadlith_projected", "status": "failed"}]})
    cases.append({"document_id": "a", "language": "zh", "operation": "delete", "position": "head", "requested_fraction": 0.01,
                  "results": [{"method": m, "status": "success", "recompute_input_fraction": 0.9}
                              for m in ("fixed", "recursive", "steadlith_projected")]})
    return {"cases": cases}


def test_figure2_data_filters_operation_fraction_and_failures():
    data = figure2_data(coverage_fixture(), 0.01)
    assert data["zh/head/fixed"] == {"mean": 1.0, "documents": 1}
    assert data["en/tail/steadlith_projected"]["mean"] == pytest.approx(0.1)
    assert "zh/head/delete" not in data and len(data) == 18


@pytest.mark.skipif(not VALIDATION.exists(), reason="validation report missing")
def test_sensitivity_ranges_use_length_matched_primary_conditions():
    ranges = sensitivity_ranges(read_json(VALIDATION))
    assert set(ranges) == {"zh", "en"}
    assert ranges["en"]["conditions"] == 8 and ranges["en"]["documents"] == 12
    assert ranges["en"]["CDC minus fixed"][1] < 0  # fixed worst in every matched English condition


@pytest.mark.skipif(not (SUMMARY.exists() and VALIDATION.exists()), reason="reports missing")
def test_run_is_deterministic_and_traceable(tmp_path):
    cov = tmp_path / "coverage.json"
    write_json(cov, coverage_fixture())
    first = run(SUMMARY, VALIDATION, tmp_path / "out1", cov)
    run(SUMMARY, VALIDATION, tmp_path / "out2", cov)
    for name in ("tables/tab1_main.tex", "tables/tab2_paired.tex", "tables/tab3_bands.tex", "tables/tab4_full.tex", "tables/tab_s_full.tex",
                 "tables/tab_s_bands.tex", "tables/tab_s_diagnostic.tex", "figures_data.json",
                 "figures/fig1_edit_vs_recompute_zh.pdf", "figures/fig1_edit_vs_recompute_en.pdf",
                 "figures/fig_edit_band_means_zh.pdf", "figures/fig_edit_band_means_en.pdf",
                 "figures/fig2_position.pdf"):
        assert (tmp_path / "out1" / name).read_bytes() == (tmp_path / "out2" / name).read_bytes(), name
    tab1 = (tmp_path / "out1/tables/tab1_main.tex").read_text()
    summary = read_json(SUMMARY)
    en_rec = next(t for t in summary["primary"]["table1_common"] if t["language"] == "en" and t["method"] == "recursive")
    assert f"{100 * en_rec['mean_recompute_fraction']:.1f}" in tab1
    failures = sum(t["chunk_failures"] for t in summary["primary"]["table1_full"])
    assert f"CDC failed on {failures} Chinese articles" in tab1
    assert first["figure1"]["documents"] == summary["primary"]["common_documents"]
    assert first["figure1"]["layout"] == "separate_full_column_language_figures"
    assert sum(first["figure1"]["documents_by_language"].values()) == summary["primary"]["common_documents"]
    assert sum(len(v) for v in first["figure1"]["points"].values()) == 3 * summary["primary"]["common_documents"]
    low, high = first["figure1"]["x_limits"]
    assert all(low < x < high for points in first["figure1"]["points"].values() for x, _ in points)
    tab2 = (tmp_path / "out1/tables/tab2_paired.tex").read_text()
    assert "Grid range of" in tab2 and "CDC minus recursive" in tab2 and r"\begin{table*}" in tab2
    assert r"\rev{the full-cohort cost grid of Sec.~\ref{sec:results} (15 Chinese, 14 English settings;}" in tab2
    assert r"& \rev{-16.6 to -6.6} \\" in tab2 and r"& \rev{-2.4 to +6.2} \\" in tab2
    assert [round(v, 1) for v in first["development_grid_ranges_pp"]["en"]["CDC minus fixed"]] == [-24.6, -11.0]
    tab3 = (tmp_path / "out1/tables/tab3_bands.tex").read_text()
    assert r"\label{tab:bands}" in tab3 and "extreme" in tab3
    tab4 = (tmp_path / "out1/tables/tab4_full.tex").read_text()
    assert r"\label{tab:full}" in tab4 and "Chinese (diag.)" in tab4 and "& 15 & 2 &" in tab4
    diag = (tmp_path / "out1/tables/tab_s_diagnostic.tex").read_text()
    assert "Lang. & Chunker" in diag and "Chinese & Fixed" in diag


@pytest.mark.skipif(not (SUMMARY.exists() and VALIDATION.exists()), reason="reports missing")
def test_missing_coverage_skips_figure2(tmp_path):
    record = run(SUMMARY, VALIDATION, tmp_path / "out", tmp_path / "absent.json")
    assert record["figure2"]["status"] == "skipped_no_coverage_run"
    assert not (tmp_path / "out/figures/fig2_position.pdf").exists()


@pytest.mark.skipif(not (SCALED_SUMMARY.exists() and VALIDATION.exists()), reason="scale-up reports missing")
def test_scaled_tables_cover_bilingual_diagnostic_and_current_counts(tmp_path):
    run(SCALED_SUMMARY, VALIDATION, tmp_path / "out", tmp_path / "absent.json")
    tab1 = (tmp_path / "out/tables/tab1_main.tex").read_text()
    tab3 = (tmp_path / "out/tables/tab3_bands.tex").read_text()
    tab4 = (tmp_path / "out/tables/tab4_full.tex").read_text()
    diagnostic = (tmp_path / "out/tables/tab_s_diagnostic.tex").read_text()
    assert "CDC failed on 4 Chinese articles" in tab1
    assert r"& CDC & \rev{58/62} & 58 &" in tab1 and r"& Fixed & \rev{62/62} & 58 &" in tab1
    assert r"(\rev{non-overlapping} fixed 304" in tab1 and r"\rev{Succ.}" in tab1
    assert "With 2 to 28 articles per band" in tab3
    assert "Chinese (diag.)" in tab4 and "English (diag.)" in tab4
    assert "Chinese & Fixed & 16" in diagnostic and "English & Fixed & 7" in diagnostic


def test_band_means_match_frozen_table_and_underlying_paired_articles():
    summary = read_json(SCALED_SUMMARY)
    data = band_means_data(summary)
    assert data["descriptive_only"] is True
    assert len(data["points"]) == 24
    for cell in summary["primary"]["by_size_band"]:
        key = f"{cell['language']}/{cell['size_band']}/{cell['method']}"
        point = data["points"][key]
        assert point == {"mean": cell["mean_recompute_fraction"], "documents": cell["documents"]}
        rows = [r for r in summary["per_document"]
                if r["role"] == "primary" and r["common_success"]
                and all(r[k] == cell[k] for k in ("language", "size_band", "method"))]
        assert len(rows) == point["documents"]
        assert statistics.mean(r["recompute_fraction"] for r in rows) == pytest.approx(point["mean"])
    assert data["points"]["zh/extreme/fixed"]["documents"] == 2


def test_empty_band_is_missing_not_zero():
    summary = read_json(SCALED_SUMMARY)
    for cell in summary["primary"]["by_size_band"]:
        if cell["language"] == "zh" and cell["size_band"] == "extreme":
            cell.update(documents=0, mean_recompute_fraction=None)
    data = band_means_data(summary)
    assert data["points"]["zh/extreme/fixed"] == {"mean": None, "documents": 0}


def test_band_chart_has_twelve_zero_based_bars_and_nonoverlapping_labels(tmp_path, monkeypatch):
    data = band_means_data(read_json(SCALED_SUMMARY))
    closed = []
    original_close = plt.close
    monkeypatch.setattr(plt, "close", lambda fig: closed.append(fig))
    try:
        figure_band_means(data, tmp_path / "bands.pdf")
        for fig, lang in zip(closed, ("zh", "en")):
            ax = fig.axes[0]
            assert len(ax.patches) == 12
            assert not ax.collections  # No scatter markers.
            assert ax.get_ylim() == (0, 100)
            for bars, method in zip(ax.containers, ("fixed", "recursive", "steadlith_projected")):
                for bar, band in zip(bars, data["bands"]):
                    assert bar.get_y() == 0
                    assert bar.get_height() == pytest.approx(100 * data["points"][f"{lang}/{band}/{method}"]["mean"])
            fig.canvas.draw()
            bounds = [label.get_window_extent(fig.canvas.get_renderer()) for label in ax.texts]
            assert len(bounds) == 12
            assert all(not a.overlaps(b) for i, a in enumerate(bounds) for b in bounds[i + 1:])
    finally:
        for fig in closed:
            original_close(fig)
