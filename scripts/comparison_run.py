"""Apply length-frozen methods to disjoint source cohorts; keep failures and no-op controls."""

import argparse
import statistics
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter, compare_payloads
from dataset_pilot import digest, read_json, write_json
from length_calibration import METHODS, split_text
from revision_coverage import verify_run
from tokenizers import Tokenizer


def selected_sources(folders, calibration):
    cases = []
    for folder in folders:
        manifest = verify_run(folder)
        supplement = (manifest.get("schema") == "supplement_experiment_sources_v1"
                      and manifest.get("split") == "supplement_comparison")
        if manifest.get("split") != "comparison" and not supplement:
            raise ValueError("Only comparison sources are allowed")
        ids = set(read_json(folder / "selected_ids.json"))
        chosen = [c for c in read_json(folder / "cases.json") if c["id"] in ids]
        if len(chosen) != len(ids):
            raise ValueError("Selected source IDs missing or duplicated")
        if any((c.get("cohort") != "natural" if supplement else c.get("split") != "comparison")
               for c in chosen):
            raise ValueError("Wrong split or source cohort")
        cases.extend(chosen)
    if len({c["document_id"] for c in cases}) != len(cases):
        raise ValueError("More than one comparison pair per document")
    if set(calibration["source_document_ids"]) & {c["document_id"] for c in cases}:
        raise ValueError("Calibration document leaked into comparison")
    if set(calibration["source_topic_groups"]) & {c["topic_group"] for c in cases}:
        raise ValueError("Calibration topic leaked into comparison")
    for c in cases:
        if not c["eligible_for_development"]:
            raise ValueError("Wrong split or ineligible source")
        if c["source_sha256"] != [digest(c[f"{s}_text"]) for s in ("old", "new")]:
            raise ValueError("Source hash mismatch")
    return cases


def run(root, sources, calibration_folder, output, questions_path=None):
    verify_run(calibration_folder)
    calibration = read_json(calibration_folder / "calibration.json")
    if calibration["selection"]["status"] != "passed":
        raise ValueError("Length calibration did not pass")
    cases = selected_sources(sources, calibration)
    if questions_path:
        from dense_retrieval import validate_questions
        validate_questions(read_json(questions_path)["questions"], cases)
    provenance = "agent_draft_not_human_gold"
    for source in sources:
        source_manifest = read_json(source / "manifest.json")
        if source_manifest.get("schema") == "supplement_experiment_sources_v1":
            if not questions_path or digest(questions_path.read_bytes()) != source_manifest["question_sha256"]:
                raise ValueError("Supplement questions differ from the reviewed frozen input")
            provenance = source_manifest["label_provenance"]
    config = read_json(root / "configs/wikipedia_bilingual_001.json")
    tok = root / config["tokenizer"]["path"]
    if digest(tok.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tok)))
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "comparison_run_v1", "status": "running", "metric_version": "v0.2",
                "calibration_manifest_sha256": digest((calibration_folder / "manifest.json").read_bytes()),
                "source_manifests": {str(f): digest((f / "manifest.json").read_bytes()) for f in sources},
                "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/comparison_run.py", "scripts/length_calibration.py",
                    "scripts/chunking_pilot.py", "scripts/steadlith_adapter.py")},
                "settings": calibration["selection"]["chosen"], "human_gold": False,
                "question_source_binding_sha256": digest(questions_path.read_bytes()) if questions_path else None,
                "embedding_model_called": False, "final_held_out_used": False}
    manifest.update(protocol_sha256=digest((root / "docs/research_protocol.md").read_bytes()),
                    label_provenance=provenance)
    try:
        write_json(output / "cases.json", cases)
        rows = []
        (output / "chunks").mkdir()
        for case in cases:
            for method in METHODS:
                row = {"case_id": case["id"], "document_id": case["document_id"],
                       "topic_group": case["topic_group"], "language": case["language"],
                       "size_band": case["size_band"], "method": method,
                       "ER": None, "UAF": None, "formal_metrics_na_reason": "natural_alignment_not_audited"}
                chunks = {}
                try:
                    for side in ("old", "new"):
                        chunks[side] = split_text(case[f"{side}_text"], meter, method,
                                                  manifest["settings"][method], root)
                    repeated = split_text(case["old_text"], meter, method, manifest["settings"][method], root)
                    if repeated != chunks["old"]:
                        raise ValueError("No-op chunk output changed")
                    noop = compare_payloads(chunks["old"], repeated)
                    if noop["miss_input_tokens_estimated"] != 0:
                        raise ValueError("No-op produced recomputation")
                    row.update(status="success", workload=compare_payloads(chunks["old"], chunks["new"]),
                               no_op={"status": "success", "miss_input_tokens_estimated": 0})
                except Exception as exc:
                    row.update(status="failed", error_type=type(exc).__name__, error=str(exc),
                               no_op={"status": "not_completed"})
                write_json(output / "chunks" / f"{case['id']}--{method}.json", {"row": row, "chunks": chunks})
                rows.append(row)
                print(case["id"], method, row["status"], row.get("error", ""), flush=True)
        summaries = []
        for lang in ("zh", "en"):
            for method in METHODS:
                group = [r for r in rows if r["language"] == lang and r["method"] == method]
                good = [r for r in group if r["status"] == "success"]
                summaries.append({"language": lang, "method": method, "documents": len(group),
                                  "successes": len(good), "failures": len(group)-len(good),
                                  "mean_document_saved_input_fraction": statistics.mean(
                                      r["workload"]["saved_input_fraction"] for r in good) if good else None,
                                  "median_document_chunk_p50": statistics.median(
                                      r["workload"]["new_chunk_tokens"]["p50"] for r in good) if good else None})
        result = {"schema": "comparison_summary_v1", "status": "development_diagnostic",
                  "documents": len(cases), "topic_groups": len({c["topic_group"] for c in cases}),
                  "language_counts": dict(Counter(c["language"] for c in cases)),
                  "source_band_counts": {lang: dict(Counter(c["size_band"] for c in cases if c["language"] == lang))
                                         for lang in ("zh", "en")},
                  "rows": rows, "summaries": summaries, "human_gold": False,
                  "limitations": ["Agent-drafted development sources, not human approved",
                                  "Workload is exact-payload input accounting, not measured runtime",
                                  "Calibration length matching does not guarantee comparison length matching",
                                  "Natural ER/UAF remain NA until independent alignment audit"]}
        write_json(output / "summary.json", result)
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                     for p in sorted(output.rglob("*.json")) if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, action="append", required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True,
                        help="Require source-bound draft checks before starting the comparison")
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], args.sources, args.calibration, args.output, args.questions)
