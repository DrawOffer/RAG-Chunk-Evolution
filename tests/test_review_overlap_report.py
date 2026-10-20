import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_overlap_report import compute, render  # noqa: E402


def _row(doc, language, method, recall, recompute, common=True, status="success"):
    return {"document_id": doc, "language": language, "method": method, "status": status, "common_success": common,
            "evidence_recall_full": recall, "recompute_fraction": recompute}


def test_compute_pairs_overlap_against_frozen_fixed_on_common_articles():
    frozen, cond, ov_work, fr_work = [], [], {}, {}
    for i in range(4):
        for language in ("zh", "en"):
            d = f"{language}-{i}"
            frozen.append(_row(d, language, "fixed", 1.0, 0.5, common=(i < 3)))
            frozen.append(_row(d, language, "recursive", 1.0, 0.4, common=(i < 3)))
            cond.append(_row(d, language, "fixed", 0.5 if (language == "en" and i == 0) else 1.0, 0.6))
            ov_work[d] = {"full_new_input_tokens_estimated": 125, "miss_input_tokens_estimated": 50}
            fr_work[d] = {"full_new_input_tokens_estimated": 100, "miss_input_tokens_estimated": 40}
    out = compute(frozen, cond, ov_work, fr_work, seed=1, replicates=50)
    assert out["zh"]["common_success_documents"] == 3 and out["en"]["common_success_documents"] == 3
    assert out["zh"]["paired_recall_overlap_minus_frozen"]["mean"] == 0.0
    assert abs(out["en"]["paired_recall_overlap_minus_frozen"]["mean"] + 0.5 / 3) < 1e-9
    assert out["en"]["articles_recall_changed"] == {"down": 1, "up": 0}
    assert abs(out["en"]["paired_recompute_overlap_minus_frozen"]["mean"] - 0.1) < 1e-9
    assert out["en"]["workload_documents"] == 4
    assert abs(out["en"]["full_new_input_ratio_overlap_vs_fixed"] - 1.25) < 1e-9
    assert abs(out["en"]["miss_input_ratio_overlap_vs_fixed"] - 1.25) < 1e-9
    assert out["en"]["paired_recall_overlap_minus_frozen"]["ci95"] is not None


def test_render_mentions_conditions_and_controls():
    result = {"plan": "configs/x.json", "plan_sha256": "a" * 64, "retrieval_summary": "runs/s.json",
              "retrieval_summary_sha256": "b" * 64, "chunks_index_sha256": "c" * 64, "seed": 7, "conditions": {}}
    v = {lang: {"common_success_documents": 3, "overlap_mean_recall": 0.9, "frozen_mean_recall": 1.0,
                "overlap_mean_recompute": 0.6, "frozen_mean_recompute": 0.5,
                "paired_recall_overlap_minus_frozen": {"mean": -0.1, "ci95": [-0.2, 0.0]},
                "paired_recompute_overlap_minus_frozen": {"mean": 0.1, "ci95": [0.0, 0.2]},
                "articles_recall_changed": {"down": 1, "up": 0}, "workload_documents": 3,
                "full_new_input_ratio_overlap_vs_fixed": 1.1, "miss_input_ratio_overlap_vs_fixed": 1.2} for lang in ("zh", "en")}
    paired = [{"language": lg, "contrast": c, "metric": m, "mean": 0.0, "ci95": [-0.1, 0.1]}
              for lg in ("zh", "en") for c in ("recursive minus fixed", "CDC minus fixed", "CDC minus recursive")
              for m in ("recompute_fraction", "evidence_recall")]
    result["conditions"]["fixed_overlap_32"] = {
        "frozen_method_control": {"rows": 6, "recall_mismatches": []}, "versus_frozen_fixed": v,
        "paired_within_condition": paired, "chunk_failures": {"fixed_overlap_32/b": [["zh-1", "steadlith_projected"]]},
        "table_common": [{"language": "zh", "method": "fixed", "mean_recompute_fraction": 0.6, "mean_evidence_recall": 0.9, "median_chunk_p50": 304}]}
    text = render(result)
    assert "fixed_overlap_32" in text and "不一致 0 处" in text and "zh-1/CDC" in text and "| 中文 | 3 |" in text
