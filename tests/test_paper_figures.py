from pathlib import Path

import pytest
from dataset_pilot import read_json, write_json

pytest.importorskip("matplotlib")
from paper_figures import figure2_data, run, sensitivity_ranges  # noqa: E402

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
                 "figures/fig1_edit_vs_recompute.pdf", "figures/fig2_position.pdf"):
        assert (tmp_path / "out1" / name).read_bytes() == (tmp_path / "out2" / name).read_bytes(), name
    tab1 = (tmp_path / "out1/tables/tab1_main.tex").read_text()
    summary = read_json(SUMMARY)
    en_rec = next(t for t in summary["primary"]["table1_common"] if t["language"] == "en" and t["method"] == "recursive")
    assert f"{100 * en_rec['mean_recompute_fraction']:.1f}" in tab1
    failures = sum(t["chunk_failures"] for t in summary["primary"]["table1_full"])
    assert f"CDC failed on {failures} Chinese articles" in tab1
    assert first["figure1"]["documents"] == summary["primary"]["common_documents"]
    assert sum(len(v) for v in first["figure1"]["points"].values()) == 3 * summary["primary"]["common_documents"]
    tab2 = (tmp_path / "out1/tables/tab2_paired.tex").read_text()
    assert "Grid range" in tab2 and "CDC minus recursive" in tab2 and r"\begin{table*}" in tab2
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
    assert "With 2 to 28 articles per band" in tab3
    assert "Chinese (diag.)" in tab4 and "English (diag.)" in tab4
    assert "Chinese & Fixed & 16" in diagnostic and "English & Fixed & 7" in diagnostic
