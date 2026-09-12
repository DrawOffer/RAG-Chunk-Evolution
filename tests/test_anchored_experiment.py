import random
from types import SimpleNamespace

import anchored_experiment as ax
import pytest
from chunking_pilot import chunk_text, compare_payloads
from dataset_pilot import digest, write_json


class CharacterMeter:
    def encode(self, text, special=False):
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])

    def count(self, text, special=False):
        return len(text) + (2 if special and text else 0)


METER = CharacterMeter()
BASE_TARGETS = {"fixed": 340, "recursive": 372, "steadlith_projected": 352}


def article(seed, count=60):
    rng = random.Random(seed)
    paras = [" ".join(f"w{rng.randrange(1000)}" for _ in range(rng.randrange(3, 12))) for _ in range(count)]
    old = "\n\n".join(paras)
    new = "\n\n".join(paras[:count // 2] + [f"inserted {seed}"] + paras[count // 2:])
    return old, new


def make_cases(n=4):
    cases = []
    for i in range(n):
        old, new = article(i)
        lang = "en" if i % 2 else "zh"
        cases.append({"id": f"c{i}", "document_id": f"d{i}", "language": lang, "topic_group": f"t{i}",
                      "size_band": "small" if i < 2 else "medium", "old_text": old, "new_text": new,
                      "old_revision": 1, "new_revision": 2, "source_sha256": [digest(old), digest(new)]})
    return cases


def baseline_chunks(text, method, target):
    # the fake CDC baseline is fixed-size at its own target; only exact-slice format matters here
    return chunk_text(text, METER, "fixed" if method == "steadlith_projected" else method, target)


def seal(folder, extra=None):
    manifest = {"status": "success", **(extra or {})}
    manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in folder.glob("*.json") if p.name != "manifest.json"}
    write_json(folder / "manifest.json", manifest)
    return manifest


def make_calibration(tmp_path, cases):
    sources = tmp_path / "runs/calibration_sources"
    sources.mkdir(parents=True)
    write_json(sources / "cases.json", cases)
    write_json(sources / "selected_ids.json", [c["id"] for c in cases])
    seal(sources, {"split": "calibration"})
    frozen = tmp_path / "runs/length_calibration"
    frozen.mkdir()
    candidates = []
    for method, target in BASE_TARGETS.items():
        lengths = {}
        for c in cases:
            values = [x["content_tokens"] for side in ("old", "new") for x in baseline_chunks(c[f"{side}_text"], method, target)]
            lengths.setdefault(c["language"], []).append(sorted(values)[len(values) // 2])
        candidates.append({"id": f"{method}-{target}", "method": method, "target": target,
                           "document_balanced_medians": {lang: sorted(v)[len(v) // 2] for lang, v in lengths.items()},
                           "failure_count": 0})
    write_json(frozen / "calibration.json", {"selection": {"status": "passed", "chosen_candidates": [c["id"] for c in candidates]},
                                             "candidates": candidates, "source_document_ids": sorted(c["document_id"] for c in cases)})
    seal(frozen, {"source_manifest_sha256": digest((sources / "manifest.json").read_bytes())})
    return sources, frozen


def make_comparison(tmp_path, cases):
    comparison = tmp_path / "runs/comparison"
    (comparison / "chunks").mkdir(parents=True)
    write_json(comparison / "cases.json", cases)
    rows = []
    for c in cases:
        for method, target in BASE_TARGETS.items():
            chunks = {side: baseline_chunks(c[f"{side}_text"], method, target) for side in ("old", "new")}
            row = {"case_id": c["id"], "document_id": c["document_id"], "language": c["language"], "size_band": c["size_band"],
                   "method": method, "status": "success", "workload": compare_payloads(chunks["old"], chunks["new"])}
            write_json(comparison / "chunks" / f"{c['id']}--{method}.json", {"row": row, "chunks": chunks})
            rows.append(row)
    write_json(comparison / "summary.json", {"rows": rows})
    seal(comparison, {"label_provenance": "ai_reviewed_not_human_gold", "question_source_binding_sha256": "q"})
    return comparison


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(ax, "load_meter", lambda root: METER)
    monkeypatch.setattr(ax, "code_hashes", lambda root: {})
    cases = make_cases()
    sources, frozen = make_calibration(tmp_path, cases)
    return tmp_path, cases, sources, frozen


def test_calibrate_picks_a_length_matched_setting_without_touching_reuse(world):
    root, cases, sources, frozen = world
    output = root / "runs/anchored_calibration"
    ax.calibrate(root, sources, frozen, output, [304, 352, 400, 448], [0.25, 0.5], [2, 3, 4])
    result = ax.read_json(output / "calibration.json")
    assert result["selection"]["status"] == "passed"
    chosen = result["selection"]["chosen"]
    assert set(chosen) == {"max_tokens", "min_tokens", "mask_bits"}
    assert max(result["selection"]["language_ratios_with_frozen_methods"].values()) <= ax.LENGTH_RATIO_LIMIT
    assert len(result["candidates"]) == 4 * 2 * 3
    manifest = ax.read_json(output / "manifest.json")
    assert manifest["status"] == "success" and manifest["reuse_scores_used"] is False
    with pytest.raises(FileExistsError):
        ax.calibrate(root, sources, frozen, output, [304], [0.25], [2])


def test_select_rejects_when_no_candidate_is_length_matched():
    frozen = {m: {"zh": 300, "en": 300} for m in ax.BASELINES}
    candidates = [{"settings": {"max_tokens": 900, "min_tokens": 400, "mask_bits": 2},
                   "document_balanced_medians": {"zh": 800, "en": 800}, "failure_count": 0}]
    selection = ax.select(candidates, frozen)
    assert selection["status"] == "failed" and selection["chosen"]["max_tokens"] == 900


def test_cost_pairs_against_frozen_baseline_rows_and_mirrors_comparison_layout(world):
    root, cases, sources, frozen = world
    calibration = root / "runs/anchored_calibration"
    ax.calibrate(root, sources, frozen, calibration, [400, 448], [0.25, 0.5], [3, 4, 5])
    comparison = make_comparison(root, cases)
    output = root / "runs/anchored_cost"
    summary = ax.cost(root, comparison, calibration, output, seed=7)
    assert (output / "cases.json").exists() and len(list((output / "chunks").glob("*--anchored.json"))) == len(cases)
    manifest = ax.read_json(output / "manifest.json")
    assert manifest["label_provenance"] == "ai_reviewed_not_human_gold" and manifest["question_source_binding_sha256"] == "q"
    assert all(r["status"] == "success" and r["no_op"]["miss_input_tokens_estimated"] == 0 for r in summary["rows"])
    for entry in summary["paired"]:
        assert entry["common_success_documents"] == 2 and entry["anchored_failures"] == 0
        assert set(entry["mean_recompute_fraction"]) == {"anchored", "fixed", "recursive", "CDC"}
        assert [c["contrast"] for c in entry["contrasts"]] == ["anchored minus fixed", "anchored minus recursive", "anchored minus CDC"]
        assert all(c["ci95"] is None for c in entry["contrasts"])  # two documents: no interval
        assert entry["verbatim_presence"]["anchored"]["share"] is None or 0 <= entry["verbatim_presence"]["anchored"]["share"] <= 1
    report = ax.render_cost({**summary, "seed": 7}, "anchored_cost")
    assert "anchored minus CDC" in report and "| anchored |" in report
    # a byte-identical replay proves determinism of the whole run
    replay = ax.cost(root, comparison, calibration, root / "runs/anchored_cost_replay", seed=7)
    assert replay["paired"] == summary["paired"]


def test_grid_reports_length_gated_ranges_against_frozen_grid_rows(world):
    root, cases, sources, frozen = world
    calibration = root / "runs/anchored_calibration"
    ax.calibrate(root, sources, frozen, calibration, [400, 448], [0.25, 0.5], [3, 4, 5])
    grid_run = root / "runs/basic_validation"
    grid_run.mkdir()
    targets = [304, 400]
    write_json(grid_run / "plan.json", {"targets": targets, "length_ratio_limit": 1.15})
    for c in cases:
        c["cohort"] = "primary"
    write_json(grid_run / "restored_cases.json", {"cases": cases})
    rows = []
    for c in cases:
        for method in ax.BASELINES:
            for t in targets:
                chunks = {side: baseline_chunks(c[f"{side}_text"], method, t) for side in ("old", "new")}
                rows.append({"document_id": c["document_id"], "cohort": "primary", "language": c["language"],
                             "size_band": c["size_band"], "method": method, "target": t, "status": "success",
                             "workload": compare_payloads(chunks["old"], chunks["new"])})
    write_json(grid_run / "grid_rows.json", rows)
    write_json(grid_run / "manifest.json", {"status": "checks_completed", "natural_grid_status": "completed_on_restored_inputs"})
    output = root / "runs/anchored_grid"
    summary = ax.grid(root, grid_run, calibration, output)
    assert summary["anchored_rows"] == len(cases) * len(targets) == summary["successful_anchored_rows"]
    assert len(summary["combinations"]) == 2 * len(targets) ** 4
    for r in summary["ranges"]:
        assert r["documents"] == 2
        if r["length_gated_combinations"]:
            lo, hi = r["anchored_minus_CDC_range"]
            assert lo <= hi
    assert "anchored − CDC" in ax.render_grid(summary, "anchored_grid")
    with pytest.raises(ValueError):
        ax.grid_summary(rows[:1], rows[:1], {"targets": targets, "length_ratio_limit": 1.15})
