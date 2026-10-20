import itertools
import shutil
from pathlib import Path

import pytest
from dataset_pilot import digest, read_json, write_json
from review_sensitivity_report import run

REPO = Path(__file__).resolve().parents[1]
GRID = REPO / "runs/review_sensitivity_grid_001"
PLAN = REPO / "configs/review_sensitivity_001.json"
METHODS = ("fixed", "recursive", "steadlith_projected")
TARGETS = [256, 304]
GATES = [1.15, 1.10, 1.05]
CONTRASTS = (("CDC minus fixed", 2, 0), ("recursive minus fixed", 1, 0), ("CDC minus recursive", 2, 1))


def ci(mean, half):
    return {"mean": mean, "ci95": [mean - half, mean + half]}


def make_triple(targets, ratio, means, half):
    paired = {name: ci(means[a] - means[b], half[name]) for name, a, b in CONTRASTS}
    return {"targets": dict(zip(METHODS, targets)), "old_length_ratio": ratio, "new_length_ratio": ratio,
            "length_matched_both_versions": ratio <= GATES[0],
            "mean_recompute_fraction": dict(zip(METHODS, means)), "paired": paired}


def make_gate(gate, triples):
    chosen = [t for t in triples if t["old_length_ratio"] <= gate]
    rec = [t["mean_recompute_fraction"] for t in chosen]

    def span(key):
        values = [t["paired"][key]["mean"] for t in chosen]
        return [min(values), max(values)] if values else None
    return {"gate": gate, "conditions": len(chosen), "triples": chosen,
            "fixed_highest": sum(max(r, key=r.get) == "fixed" for r in rec),
            "fixed_above_recursive": sum(r["fixed"] > r["recursive"] for r in rec),
            "fixed_above_cdc": sum(r["fixed"] > r["steadlith_projected"] for r in rec),
            "cdc_minus_fixed_range": span("CDC minus fixed"), "recursive_minus_fixed_range": span("recursive minus fixed"),
            "cdc_minus_recursive_range": span("CDC minus recursive"),
            "fixed_contrasts_with_ci_below_zero": sum(t["paired"][k]["ci95"][1] < 0 for t in chosen
                                                      for k in ("CDC minus fixed", "recursive minus fixed")),
            "fixed_contrasts": 2 * len(chosen)}


def make_group(cohort, language, docs, excluded=()):
    common = [d for d in docs if d not in excluded]
    base = {"fixed": 0.60, "recursive": 0.40, "steadlith_projected": 0.45}
    per = [{"method": m, "target": t, "documents": len(common), "mean_recompute_fraction": base[m] + 0.02 * i,
            "new_chunk_p50": t - 10 * j, "old_chunk_p50": t - 10 * j}
           for j, m in enumerate(METHODS) for i, t in enumerate(TARGETS)]
    # Two matched conditions; the second has a fixed contrast whose interval reaches above zero.
    half = {"CDC minus fixed": 0.05, "recursive minus fixed": 0.05, "CDC minus recursive": 0.02}
    loose = {**half, "recursive minus fixed": 0.25}
    triples = [make_triple((256, 256, 256), 1.04, (0.60, 0.40, 0.45), half),
               make_triple((304, 256, 304), 1.12, (0.62, 0.40, 0.47), loose),
               make_triple((304, 304, 304), 1.30, (0.62, 0.42, 0.47), half)]
    ranges = {m: [base[m], base[m] + 0.02] for m in METHODS}
    gates = [make_gate(g, triples) for g in GATES]
    return {"cohort": cohort, "language": language, "attempted_document_ids": docs,
            "sweep_common_document_ids": common, "sweep_excluded_document_ids": sorted(excluded),
            "per_setting": per, "all_triples": triples, "matched_triples": gates[0]["conditions"],
            "recompute_range_over_targets": ranges,
            "fixed_minimum_above_maximum": {m: ranges["fixed"][0] > ranges[m][1] for m in METHODS[1:]},
            "gates": gates}


def make_overlap(cohort, language, n):
    def b(mean):
        return {"mean": mean, "ci95": [mean - 0.01, mean + 0.01], "documents": n}
    return {"cohort": cohort, "language": language, "documents": n, "overlap_successes": n, "overlap_failures": [],
            "common_success_documents": n, "mean_recompute": {"fixed": 0.60, "fixed_overlap": 0.61},
            "full_new_input_ratio_overlap_vs_fixed": 1.25, "miss_input_ratio_overlap_vs_fixed": 1.27,
            "paired": {"overlap minus fixed": b(0.01), "recursive minus overlap": b(-0.20),
                       "steadlith_projected minus overlap": b(-0.15)}}


def make_run(tmp_path):
    groups = [make_group("primary", "zh", ["z1", "z2", "z3"], excluded=("z3",)),
              make_group("primary", "en", ["e1", "e2"]),
              make_group("diagnostic", "zh", ["dz1"]), make_group("diagnostic", "en", ["de1"])]
    rows = []
    for doc, method, target in itertools.product(["z1", "z3"], METHODS, TARGETS):
        failed = (doc, method, target) == ("z3", "steadlith_projected", 256)
        rows.append({"document_id": doc, "method": method, "target": target,
                     "status": "failed" if failed else "success"})
    summary = {"schema": "review_sensitivity_grid_result_v1", "groups": groups,
               "overlap": [make_overlap(g["cohort"], g["language"], len(g["attempted_document_ids"])) for g in groups],
               "frozen_reproduction": {"checked": 9, "mismatches": []}, "rows": len(rows),
               "successes": len(rows) - 1, "no_op_successes": len(rows) - 1,
               "failures": [{"document_id": "z3", "method": "steadlith_projected", "target": 256,
                             "error": "ValueError: word at index 1 has token count 300, which exceeds max_tokens=256"}],
               "interpretation": "Sensitivity conditions."}
    plan = {"metric_version": "v0.2", "protocol_version": "v0.9",
            "frozen_settings": {"fixed": 304, "recursive": 400, "steadlith_projected": 352},
            "overlap": {"method": "fixed", "overlap_tokens": 64, "target": 304},
            "sensitivity": {"targets": TARGETS, "length_ratio_gate": 1.15, "stricter_gates": [1.10, 1.05],
                            "gate_rule": "max/min of median chunk length, both versions",
                            "bootstrap_seed": 20260911, "bootstrap_replicates": 2000}}
    folder = tmp_path / "grid"
    (folder / "rows").mkdir(parents=True)
    write_json(folder / "summary.json", summary)
    plan_path = tmp_path / "plan.json"
    write_json(plan_path, plan)
    hashes = {"summary.json": digest((folder / "summary.json").read_bytes())}
    for row in rows:
        path = folder / "rows" / f"{row['document_id']}--{row['method']}--{row['target']}.json"
        write_json(path, row)
        hashes[str(path.relative_to(folder))] = digest(path.read_bytes())
    write_json(folder / "manifest.json", {
        "schema": "review_sensitivity_grid_v1", "status": "success", "plan_sha256": digest(plan_path.read_bytes()),
        "code_sha256": {"scripts/review_sensitivity.py": "0" * 64}, "model_called": False, "human_gold": False,
        "labels_read": False, "final_held_out_used": False, "output_sha256": hashes})
    return folder, plan_path


def rehash(folder, relative):
    manifest = read_json(folder / "manifest.json")
    manifest["output_sha256"][relative] = digest((folder / relative).read_bytes())
    write_json(folder / "manifest.json", manifest)


def test_synthetic_grid_report_counts_cited_values_and_refuses_overwrite(tmp_path):
    folder, plan = make_run(tmp_path)
    report = run(folder, plan, tmp_path / "report_001")
    assert report["inputs"]["rows"] == {"recorded": 12, "verified": 12, "statuses": {"success": 11, "failed": 1},
                                        "failures_match_summary": True}
    zh = next(g for g in report["groups"] if (g["cohort"], g["language"]) == ("primary", "zh"))
    gate = zh["gates"][0]
    assert gate["conditions"] == 2 and gate["fixed_highest"] == 2
    assert gate["fixed_contrasts_with_ci_below_zero"] == 3 and gate["fixed_contrasts_with_ci_including_zero"] == 1
    assert gate["cdc_minus_recursive_ci"] == {"above_zero": 2, "below_zero": 0, "including_zero": 0, "no_interval": 0}
    assert [e["contrast"] for e in gate["fixed_contrasts_with_ci_not_below_zero"]] == ["recursive minus fixed"]
    assert zh["gates"][1]["conditions"] == 1 and zh["gates"][1]["triples"][0]["within_gates"] == [1.15, 1.10, 1.05]
    assert report["primary_totals"]["1.15"]["fixed_contrasts_with_ci_below_zero"] == 6
    assert report["failures"]["by_group"] == [{"cohort": "primary", "language": "zh", "method": "steadlith_projected",
                                               "by_target": {"256": 1, "304": 0}, "articles_with_any_failure": 1}]
    cited = {c["id"]: c for c in report["cited_values"]}
    assert cited["zh_common"]["display"] == "2/3" and cited["zh_excluded"]["value"] == 1
    assert cited["primary_en_gate1.15_cdc_minus_fixed"]["display"] == "−15.0 to −15.0"
    assert cited["primary_en_gate1.15_cdc_minus_fixed"]["source"].endswith(".gates[gate=1.15].cdc_minus_fixed_range")
    assert cited["overlap_primary_input_growth_pct"]["display"] == "25–27%"
    assert cited["overlap_primary_content_aware_gap"]["value"] == [15.0, 20.0]
    assert cited["cdc_failures_primary_zh"]["value"] == {"256": 1, "304": 0}
    assert all(c["source"] and c["used_in"] for c in report["cited_values"])
    text = (tmp_path / "report_001.md").read_text(encoding="utf-8")
    assert "## 9. 正文与回复信引用的数值" in text and "不是显著性检验" in text
    with pytest.raises(ValueError, match="already exists"):
        run(folder, plan, tmp_path / "report_001")


@pytest.mark.parametrize("tamper", ["summary", "plan", "row", "counts", "flags"])
def test_hash_and_consistency_checks_reject_changed_inputs(tmp_path, tamper):
    folder, plan = make_run(tmp_path)
    if tamper == "summary":
        (folder / "summary.json").write_text((folder / "summary.json").read_text() + " ")
    elif tamper == "plan":
        plan.write_text(plan.read_text() + " ")
    elif tamper == "row":
        path = folder / "rows/z1--fixed--256.json"
        path.write_text(path.read_text() + " ")
    elif tamper == "counts":
        summary = read_json(folder / "summary.json")
        summary["groups"][0]["gates"][0]["fixed_contrasts_with_ci_below_zero"] += 1
        write_json(folder / "summary.json", summary)
        rehash(folder, "summary.json")
    else:
        manifest = read_json(folder / "manifest.json")
        manifest["labels_read"] = True
        write_json(folder / "manifest.json", manifest)
    with pytest.raises(ValueError):
        run(folder, plan, tmp_path / "report")
    assert not (tmp_path / "report.json").exists()


def test_missing_rows_are_reported_not_required(tmp_path):
    folder, plan = make_run(tmp_path)
    shutil.rmtree(folder / "rows")
    report = run(folder, plan, tmp_path / "report")
    assert report["inputs"]["rows"]["recorded"] == 12 and report["inputs"]["rows"]["verified"] == 0
    assert "failures_match_summary" not in report["inputs"]["rows"]


@pytest.mark.skipif(not (GRID / "summary.json").exists(), reason="local grid run missing")
def test_real_grid_reproduces_cited_values(tmp_path):
    report = run(GRID, PLAN, tmp_path / "review_sensitivity_001")
    cited = {c["id"]: c["display"] for c in report["cited_values"]}
    assert report["checks"]["frozen_reproduction"] == {"checked": 429, "mismatches": []}
    assert report["failures"]["total"] == 37 and report["failures"]["methods"] == {"steadlith_projected": 37}
    assert cited["zh_common"] == "47/62" and cited["primary_en_fixed_range"] == "56.5–60.2"
    assert cited["primary_zh_fixed_range"] == "65.2–70.8"
    assert cited["primary_gate1.15_fixed_ci_below_zero"] == "57 of 58"
    assert cited["primary_gate1.15_cdc_minus_recursive_ci"] == "13 of 29 above zero, 0 below"
    assert cited["primary_en_gate1.15_cdc_minus_recursive"] == "−2.4 to +6.2"
    assert cited["overlap_en_minus_fixed"] == "−0.4 [−2.1, +1.1]"
    assert cited["overlap_primary_input_growth_pct"] == "24–26%"
    assert cited["cdc_failures_primary_zh"] == "256: 15, 304: 6, 352: 4, 400: 4, 448: 3, 496: 2"
