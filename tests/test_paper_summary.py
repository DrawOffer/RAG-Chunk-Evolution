import json
from pathlib import Path

import pytest
from dataset_pilot import digest, read_json, write_json
from paper_summary import run

METHODS = ("fixed", "recursive", "steadlith_projected")
REPORT = Path(__file__).resolve().parents[1] / "reports/supplement_experiment_001.json"


def _manifest(folder):
    files = {p.name: digest(p.read_bytes()) for p in folder.iterdir() if p.name != "manifest.json"}
    write_json(folder / "manifest.json", {"status": "success", "output_sha256": files})


def make_runs(tmp_path, name, docs, recalls, fail=(), include_edit_fraction=False):
    """docs: {document_id: (language, size_band, {method: saved_fraction}, p50)}.
    recalls: {(document_id, method): [label values or None]}; fail: {(document_id, method)}."""
    chunking, retrieval = tmp_path / f"{name}_chunking", tmp_path / f"{name}_retrieval"
    chunking.mkdir()
    retrieval.mkdir()
    cases, rows = [], []
    for doc, (lang, band, saved, p50) in docs.items():
        case = {"id": doc, "document_id": doc, "language": lang, "size_band": band, "title": doc,
                "old_text": "alpha beta gamma delta", "new_text": "alpha beta gamma delta epsilon"}
        if include_edit_fraction:
            case["atom_edit_fraction"] = 0.123
        cases.append(case)
        for method in METHODS:
            row = {"document_id": doc, "language": lang, "size_band": band, "method": method}
            if (doc, method) in fail:
                row.update(status="failed", error_type="ValueError", error="projected_chunk_exceeds_limit")
            else:
                row.update(status="success", workload={"saved_input_fraction": saved[method],
                                                       "new_chunk_tokens": {"p50": p50[method]}})
            rows.append(row)
    write_json(chunking / "cases.json", cases)
    write_json(chunking / "summary.json", {"rows": rows})
    _manifest(chunking)
    common = [d for d in docs if all((d, m) not in fail for m in METHODS)]
    results = []
    for pool, ids in (("full", list(docs)), ("common_success", common)):
        for (doc, method), labels in recalls.items():
            if doc not in ids:
                continue
            for value in labels:
                row = {"pool": pool, "document_id": doc, "method": method, "answerable": value is not None}
                if pool == "full" and (doc, method) in fail:
                    row.update(status="failed", evidence_recall=None)
                else:
                    row.update(status="success", evidence_recall=value)
                results.append(row)
    write_json(retrieval / "results.json", {"rows": results, "pool_document_ids": {"full": list(docs), "common_success": common}})
    _manifest(retrieval)
    return chunking, retrieval


def small_fixture(tmp_path):
    docs = {"d1": ("zh", "small", {"fixed": 0.4, "recursive": 0.7, "steadlith_projected": 0.5}, {"fixed": 300, "recursive": 350, "steadlith_projected": 290}),
            "d2": ("zh", "small", {"fixed": 0.2, "recursive": 0.6, "steadlith_projected": 0.4}, {"fixed": 304, "recursive": 340, "steadlith_projected": 300}),
            "d3": ("zh", "large", {"fixed": 0.1, "recursive": 0.3, "steadlith_projected": None}, {"fixed": 304, "recursive": 330, "steadlith_projected": None}),
            "e1": ("en", "medium", {"fixed": 0.3, "recursive": 0.5, "steadlith_projected": 0.45}, {"fixed": 304, "recursive": 345, "steadlith_projected": 302})}
    recalls = {}
    for doc in docs:
        for m in METHODS:
            recalls[(doc, m)] = [1, 0, None] if doc == "d1" else [1, 1]
    return make_runs(tmp_path, "a", docs, recalls, fail={("d3", "steadlith_projected")})


def test_recompute_is_complement_and_failures_stay_na(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    summary = run([("a", chunking, retrieval, "primary")], tmp_path / "out")
    rows = {(r["document_id"], r["method"]): r for r in summary["per_document"]}
    assert rows[("d1", "fixed")]["recompute_fraction"] == pytest.approx(0.6)
    failed = rows[("d3", "steadlith_projected")]
    assert failed["recompute_fraction"] is None and failed["recompute_na_reason"] == "ValueError"
    assert failed["common_success"] is False and rows[("d3", "fixed")]["common_success"] is False
    assert rows[("d1", "fixed")]["atom_edit_fraction"] == pytest.approx(1 / 9)


def test_common_pool_excludes_failed_document_but_full_pool_keeps_other_methods(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    summary = run([("a", chunking, retrieval, "primary")], tmp_path / "out")
    common = {(t["language"], t["method"]): t for t in summary["primary"]["table1_common"]}
    full = {(t["language"], t["method"]): t for t in summary["primary"]["table1_full"]}
    assert common[("zh", "fixed")]["documents_used"] == 2
    assert common[("zh", "fixed")]["mean_recompute_fraction"] == pytest.approx((0.6 + 0.8) / 2)
    assert full[("zh", "fixed")]["documents_used"] == 3
    assert full[("zh", "steadlith_projected")]["documents_used"] == 2
    assert full[("zh", "steadlith_projected")]["chunk_failures"] == 1
    assert summary["primary"]["chunk_failures"][0]["document_id"] == "d3"


def test_unanswerable_labels_stay_out_of_recall_denominator(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    summary = run([("a", chunking, retrieval, "primary")], tmp_path / "out")
    rows = {(r["document_id"], r["method"]): r for r in summary["per_document"]}
    assert rows[("d1", "fixed")]["evidence_recall_common"] == pytest.approx(0.5)


def test_paired_differences_and_strata(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    summary = run([("a", chunking, retrieval, "primary")], tmp_path / "out")
    paired = {(d["language"], d["contrast"], d["metric"]): d for d in summary["primary"]["table2_paired"]}
    zh = paired[("zh", "CDC minus fixed", "recompute_fraction")]
    assert zh["documents"] == 2 and zh["mean"] == pytest.approx(((0.5 - 0.6) + (0.6 - 0.8)) / 2)
    assert zh["ci95"] is None and zh["ci_na_reason"]
    band = {(b["language"], b["size_band"], b["method"]): b for b in summary["primary"]["by_size_band"]}
    assert band[("zh", "small", "recursive")]["documents"] == 2 and band[("zh", "large", "fixed")]["documents"] == 0
    assert all(b["descriptive_only"] for b in summary["primary"]["by_size_band"])


def test_diagnostic_batch_is_never_pooled_and_output_is_deterministic(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    d_chunk, d_ret = make_runs(tmp_path, "diag", {"x1": ("zh", "large", {m: 0.2 for m in METHODS}, {m: 300 for m in METHODS})},
                               {("x1", m): [1] for m in METHODS}, include_edit_fraction=True)
    batches = [("a", chunking, retrieval, "primary"), ("diag", d_chunk, d_ret, "diagnostic")]
    first = run(batches, tmp_path / "out1")
    run(batches, tmp_path / "out2")
    assert first["primary"]["documents"] == 4 and first["diagnostic"]["documents"] == 1
    assert [r for r in first["per_document"] if r["document_id"] == "x1"][0]["atom_edit_fraction"] == 0.123
    assert (tmp_path / "out1/summary.json").read_bytes() == (tmp_path / "out2/summary.json").read_bytes()
    assert (tmp_path / "out1/per_document.csv").read_bytes() == (tmp_path / "out2/per_document.csv").read_bytes()
    with pytest.raises(FileExistsError):
        run(batches, tmp_path / "out1")


def test_refuses_tampered_run(tmp_path):
    chunking, retrieval = small_fixture(tmp_path)
    (chunking / "summary.json").write_text("{}")
    with pytest.raises(ValueError):
        run([("a", chunking, retrieval, "primary")], tmp_path / "out")


@pytest.mark.skipif(not REPORT.exists(), reason="repository report missing")
def test_reproduces_supplement_report_aggregates(tmp_path):
    """Rebuild synthetic runs from the published per-document rows and match the report's tables."""
    cohort = read_json(REPORT)["cohorts"]["primary_ai_consistent"]
    docs, recalls, fail = {}, {}, set()
    by_doc = {}
    for r in cohort["per_document"]:
        by_doc.setdefault(r["document_id"], {})[r["method"]] = r
    for doc, rows in by_doc.items():
        any_row = next(iter(rows.values()))
        saved, p50 = {}, {}
        for m, r in rows.items():
            if r["status"] == "success":
                saved[m] = r["workload"]["saved_input_fraction"]
                p50[m] = r["workload"]["new_chunk_tokens"]["p50"]
            else:
                saved[m] = p50[m] = None
                fail.add((doc, m))
            recalls[(doc, m)] = [None] if r["ai_recall"] is None else [r["ai_recall"]]
        docs[doc] = (any_row["language"], any_row["size_band"], saved, p50)
    chunking, retrieval = make_runs(tmp_path, "supp", docs, recalls, fail=fail, include_edit_fraction=True)
    summary = run([("supplement_primary", chunking, retrieval, "primary")], tmp_path / "out")
    ours = {(t["language"], t["method"]): t for t in summary["primary"]["table1_common"]}
    for t in cohort["tables"]:
        if t["pool"] != "common_success" or t["size_band"] is not None:
            continue
        mine = ours[(t["language"], t["method"])]
        assert mine["mean_recompute_fraction"] == pytest.approx(t["macro_recompute_fraction"], abs=1e-6)
        assert mine["mean_evidence_recall"] == pytest.approx(t["macro_ai_evidence_recall"], abs=1e-6)
    ratios = summary["primary"]["length_ratios"]
    for check in cohort["length_checks"]:
        assert ratios[check["language"]]["new_chunk_median_max_min"] == pytest.approx(check["new_chunk_median_max_min"], abs=1e-6)
    paired = {(d["language"], d["contrast"]): d for d in summary["primary"]["table2_paired"] if d["metric"] == "recompute_fraction"}
    for d in cohort["paired_differences"]:
        if d["metric"] == "recompute_input_fraction":
            assert paired[(d["language"], d["contrast"])]["mean"] == pytest.approx(d["mean"], abs=1e-6)
    assert json.loads((tmp_path / "out/summary.json").read_text())["primary"]["common_documents"] == 17


def test_cost_only_batch_keeps_recompute_and_leaves_recall_na(tmp_path):
    from paper_summary import parse_batch
    chunking, retrieval = small_fixture(tmp_path)
    summary = run([("q", chunking, retrieval, "primary"), ("cost", chunking, None, "diagnostic")], tmp_path / "out")
    rows = [r for r in summary["per_document"] if r["batch"] == "cost"]
    assert rows and all(r["evidence_recall_common"] is None for r in rows)
    assert all(r["recompute_fraction"] is not None for r in rows if r["status"] == "success")
    manifest = read_json(tmp_path / "out/manifest.json")
    assert manifest["inputs"]["cost"]["cost_only"] is True and manifest["inputs"]["cost"]["retrieval"] is None
    assert parse_batch("b3=runs/c,none,primary") == ("b3", Path("runs/c"), None, "primary")
    assert parse_batch("b3=runs/c,runs/r,diagnostic")[2] == Path("runs/r")
    with pytest.raises(ValueError):
        parse_batch("b3=runs/c,runs/r,other")
