"""Merge the frozen chunking and retrieval runs into the single number source for the paper.

Reads only existing run folders (no model calls). Every workload figure is converted to the
recompute fraction (1 - saved_input_fraction); quality is the AI-reviewed evidence recall at the
2048-token budget, averaged per document first. Primary batches feed the main tables; diagnostic
batches are summarised separately and never pooled. Output folders are never overwritten.
"""
import argparse
import copy
import csv
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from length_calibration import METHODS  # noqa: E402
from revision_coverage import edit_profile, verify_run  # noqa: E402

CDC = "steadlith_projected"
CONTRASTS = (("CDC minus fixed", CDC, "fixed"), ("CDC minus recursive", CDC, "recursive"),
             ("recursive minus fixed", "recursive", "fixed"))
LANGUAGES = ("zh", "en")
SIZE_BANDS = ("small", "medium", "large", "extreme")
DEFAULT_SEED = 20260911
MIN_DOCUMENTS_FOR_INTERVAL = 3


def mean(values):
    return statistics.mean(values) if values else None


def bootstrap_interval(values, seed, replicates=2000):
    """Per-document paired bootstrap; fewer than three documents gives no interval."""
    value = {"documents": len(values), "mean": mean(values), "ci95": None,
             "bootstrap_replicates": 0, "seed": seed, "unit": "original_document"}
    if len(values) >= MIN_DOCUMENTS_FOR_INTERVAL:
        rng = random.Random(seed)
        samples = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(replicates))
        value.update(ci95=[samples[int(replicates * 0.025) - 1], samples[int(replicates * 0.975) - 1]],
                     bootstrap_replicates=replicates)
    else:
        value["ci_na_reason"] = "fewer_than_three_independent_documents"
    return value


def document_recall(retrieval_rows, pool):
    """Mean evidence recall per (document, method) over scored labels; NA never becomes zero."""
    grouped = defaultdict(list)
    for row in retrieval_rows:
        if row["pool"] == pool and row["status"] == "success" and row["evidence_recall"] is not None:
            grouped[(row["document_id"], row["method"])].append(row["evidence_recall"])
    return {key: statistics.mean(values) for key, values in grouped.items()}


def load_batch(name, chunking, retrieval, role):
    """retrieval=None marks a cost-only batch: recompute rows are kept, recall stays NA."""
    verify_run(chunking)
    summary = read_json(chunking / "summary.json")
    cases = {c["document_id"]: c for c in read_json(chunking / "cases.json")}
    if retrieval is None:
        recall = {"common_success": {}, "full": {}}
    else:
        verify_run(retrieval)
        results = read_json(retrieval / "results.json")
        recall = {pool: document_recall(results["rows"], pool) for pool in ("common_success", "full")}
    by_document = defaultdict(dict)
    for row in summary["rows"]:
        by_document[row["document_id"]][row["method"]] = row
    documents = []
    for document_id, rows in by_document.items():
        case = cases[document_id]
        if "atom_edit_fraction" in case:
            edit_fraction = case["atom_edit_fraction"]
        else:
            edit_fraction = edit_profile(case["old_text"], case["new_text"])["atom_edit_fraction"]
        common = all(rows[m]["status"] == "success" for m in METHODS)
        for method in METHODS:
            row = rows[method]
            ok = row["status"] == "success"
            documents.append({
                "batch": name, "role": role, "document_id": document_id,
                "title": case.get("title"), "language": row["language"], "size_band": row["size_band"],
                "atom_edit_fraction": edit_fraction, "method": method, "status": row["status"],
                "recompute_fraction": (1 - row["workload"]["saved_input_fraction"]) if ok else None,
                "recompute_na_reason": None if ok else row.get("error_type", "chunking_failed"),
                "chunk_p50": row["workload"]["new_chunk_tokens"]["p50"] if ok else None,
                "evidence_recall_common": recall["common_success"].get((document_id, method)),
                "evidence_recall_full": recall["full"].get((document_id, method)),
                "common_success": common})
    return documents


def method_table(rows, pool):
    """One line per language x method. pool='common' keeps three-method successes only."""
    key = "evidence_recall_common" if pool == "common" else "evidence_recall_full"
    table = []
    for language in LANGUAGES:
        lang_rows = [r for r in rows if r["language"] == language]
        for method in METHODS:
            group = [r for r in lang_rows if r["method"] == method]
            used = [r for r in group if (r["common_success"] if pool == "common" else r["status"] == "success")]
            recompute = [r["recompute_fraction"] for r in used]
            recall = [r[key] for r in used if r[key] is not None]
            table.append({"pool": pool, "language": language, "method": method,
                          "documents": len({r["document_id"] for r in group}),
                          "documents_used": len(used),
                          "chunk_failures": sum(r["status"] != "success" for r in group),
                          "mean_recompute_fraction": mean(recompute),
                          "median_chunk_p50": statistics.median([r["chunk_p50"] for r in used]) if used else None,
                          "quality_documents": len(recall),
                          "mean_evidence_recall": mean(recall)})
    return table


def paired_table(rows, seed):
    differences = []
    by_key = {(r["document_id"], r["method"]): r for r in rows if r["common_success"]}
    for language in LANGUAGES:
        ids = sorted({r["document_id"] for r in rows if r["language"] == language and r["common_success"]})
        for contrast, a, b in CONTRASTS:
            for metric, field in (("recompute_fraction", "recompute_fraction"),
                                  ("evidence_recall", "evidence_recall_common")):
                values = [by_key[(d, a)][field] - by_key[(d, b)][field] for d in ids
                          if by_key[(d, a)][field] is not None and by_key[(d, b)][field] is not None]
                differences.append({"language": language, "contrast": contrast, "metric": metric,
                                    "pool": "common", "unit_note": "fraction, not percentage points",
                                    **bootstrap_interval(values, seed)})
    return differences


def size_band_table(rows):
    table = []
    for language in LANGUAGES:
        for band in SIZE_BANDS:
            for method in METHODS:
                used = [r["recompute_fraction"] for r in rows
                        if r["language"] == language and r["size_band"] == band
                        and r["method"] == method and r["common_success"]]
                table.append({"language": language, "size_band": band, "method": method,
                              "documents": len(used), "mean_recompute_fraction": mean(used),
                              "descriptive_only": True})
    return table


def length_ratios(rows):
    ratios = {}
    for language in LANGUAGES:
        medians = []
        for method in METHODS:
            values = [r["chunk_p50"] for r in rows if r["language"] == language
                      and r["method"] == method and r["common_success"]]
            if values:
                medians.append(statistics.median(values))
        ratios[language] = {"new_chunk_median_max_min": max(medians) / min(medians) if medians else None,
                            "within_15_percent": (max(medians) / min(medians) <= 1.15) if medians else None}
    return ratios


def summarise(primary_rows, diagnostic_rows, seed):
    return {
        "schema": "paper_summary_v1",
        "scope": "development_data_ai_reviewed_labels_not_human_gold",
        "metric_version": "v0.2", "seed": seed,
        "definitions": {
            "recompute_fraction": "miss_input_tokens / full_new_input_tokens under exact previous-version payload cache; equals 1 - saved_input_fraction",
            "atom_edit_fraction": "word/CJK-character diff proxy from revision_coverage.edit_profile; is_formal_ER=False",
            "evidence_recall": "AI-reviewed evidence recall at the 2048-token budget; per-document mean over scored labels; unanswerable labels excluded",
            "pool_common": "documents where all three chunkers succeeded",
            "pool_full": "all documents; failed chunker rows are NA, never zero"},
        "primary": {
            "documents": len({(r["batch"], r["document_id"]) for r in primary_rows}),
            "common_documents": len({(r["batch"], r["document_id"]) for r in primary_rows if r["common_success"]}),
            "language_counts": {lang: len({r["document_id"] for r in primary_rows if r["language"] == lang})
                                for lang in LANGUAGES},
            "table1_common": method_table(primary_rows, "common"),
            "table1_full": method_table(primary_rows, "full"),
            "table2_paired": paired_table(primary_rows, seed),
            "by_size_band": size_band_table(primary_rows),
            "length_ratios": length_ratios(primary_rows),
            "chunk_failures": [{k: r[k] for k in ("batch", "document_id", "language", "method", "recompute_na_reason")}
                               for r in primary_rows if r["status"] != "success"]},
        "diagnostic": {
            "documents": len({(r["batch"], r["document_id"]) for r in diagnostic_rows}),
            "table_common": method_table(diagnostic_rows, "common"),
            "table_full": method_table(diagnostic_rows, "full"),
            "note": "source-uncertain cohort; separate retrieval pool, absolute scores not comparable with primary"},
        "per_document": primary_rows + diagnostic_rows,
        "limitations": [
            "Recompute fraction is exact-input token accounting, not measured update time or cost",
            "Evidence labels are AI-reviewed, not human gold; zh recall at 100% reflects a ceiling effect",
            "Formal natural ER/UAF remain NA; atom_edit_fraction is a proxy that counts moves as edits",
            "Chunk-length ratios above 1.15 (zh) limit attribution of differences to boundary rules",
            "Size-band strata hold 1-4 documents each and are descriptive only"]}


def write_csv(path, rows):
    fields = ["batch", "role", "document_id", "title", "language", "size_band", "atom_edit_fraction",
              "method", "status", "recompute_fraction", "recompute_na_reason", "chunk_p50",
              "evidence_recall_common", "evidence_recall_full", "common_success"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(batches, output, seed=DEFAULT_SEED):
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "paper_summary_build_v1", "status": "running", "seed": seed,
                "inputs": {}, "code_sha256": digest(Path(__file__).read_bytes())}
    try:
        primary, diagnostic = [], []
        for name, chunking, retrieval, role in batches:
            rows = load_batch(name, chunking, retrieval, role)
            (primary if role == "primary" else diagnostic).extend(rows)
            manifest["inputs"][name] = {"role": role, "cost_only": retrieval is None,
                                        "chunking": str(chunking), "chunking_manifest_sha256": digest((chunking / "manifest.json").read_bytes()),
                                        "retrieval": str(retrieval) if retrieval else None,
                                        "retrieval_manifest_sha256": digest((retrieval / "manifest.json").read_bytes()) if retrieval else None}
        summary = summarise(primary, diagnostic, seed)
        summary["schema"] = "paper_summary_v2"
        summary["input_provenance"] = copy.deepcopy(manifest["inputs"])
        write_json(output / "summary.json", summary)
        write_csv(output / "per_document.csv", summary["per_document"])
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in sorted(output.iterdir())
                                     if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)
    return summary


def parse_batch(spec):
    """NAME=CHUNKING_DIR,RETRIEVAL_DIR_OR_none,ROLE  (role: primary | diagnostic)."""
    try:
        name, rest = spec.split("=", 1)
        chunking, retrieval, role = rest.split(",")
    except ValueError as exc:
        raise ValueError(f"Bad --batch spec {spec!r}; expected NAME=CHUNK_DIR,RETRIEVAL_DIR|none,ROLE") from exc
    if role not in ("primary", "diagnostic"):
        raise ValueError("Batch role must be primary or diagnostic")
    return name, Path(chunking), None if retrieval.lower() in ("none", "-", "") else Path(retrieval), role


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path)
    parser.add_argument("--retrieval", type=Path)
    parser.add_argument("--supplement-primary-comparison", type=Path)
    parser.add_argument("--supplement-primary-retrieval", type=Path)
    parser.add_argument("--supplement-diagnostic-comparison", type=Path)
    parser.add_argument("--supplement-diagnostic-retrieval", type=Path)
    parser.add_argument("--batch", action="append", default=[], type=parse_batch,
                        help="repeatable: NAME=CHUNK_DIR,RETRIEVAL_DIR|none,ROLE; 'none' makes a cost-only batch")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, required=True, help="new folder, must not exist")
    args = parser.parse_args()
    batches = []
    if args.comparison and args.retrieval:
        batches.append(("comparison", args.comparison, args.retrieval, "primary"))
    if args.supplement_primary_comparison and args.supplement_primary_retrieval:
        batches.append(("supplement_primary", args.supplement_primary_comparison, args.supplement_primary_retrieval, "primary"))
    if args.supplement_diagnostic_comparison and args.supplement_diagnostic_retrieval:
        batches.append(("supplement_diagnostic", args.supplement_diagnostic_comparison,
                        args.supplement_diagnostic_retrieval, "diagnostic"))
    batches.extend(args.batch)
    if not batches or len({b[0] for b in batches}) != len(batches):
        parser.error("Give at least one batch; batch names must be unique")
    summary = run(batches, args.output, args.seed)
    for line in summary["primary"]["table1_common"]:
        print(line["language"], line["method"], line["documents_used"],
              f"recompute={line['mean_recompute_fraction']}", f"recall={line['mean_evidence_recall']}")


if __name__ == "__main__":
    main()
