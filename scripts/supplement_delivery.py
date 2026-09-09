"""Assemble a source-only supplement with verifiable, independent AI review provenance."""

import argparse
import copy
import html
from collections import Counter
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run
from supplement_review import (
    attention_verdict,
    build_collection,
    finish_collection,
    freeze_questions,
    validate_ai_reviews,
)


def curate_sources(plan_path):
    """Freeze selected whole cases from completed acquisitions; keep originals unchanged."""
    plan = read_json(plan_path)
    output = Path(plan["output_directory"])
    parents = {Path(p): verify_run(Path(p)) for p in plan["source_runs"]}
    cases, provenance = [], []
    for entry in plan["cases"]:
        source = Path(entry["source_file"])
        parent = next((p for p in parents if source.is_relative_to(p)), None)
        if parent is None or digest(source.read_bytes()) != parents[parent]["output_sha256"][str(source.relative_to(parent))]:
            raise ValueError("Unverified curation source")
        case = read_json(source)
        if case["cohort"] != "natural" or case.get("exclusion_reasons") or not case["eligible_for_development"]:
            raise ValueError("Ineligible source cannot enter curated supplement")
        if case["source_sha256"] != [digest(case[s + "_text"]) for s in ("old", "new")]:
            raise ValueError("Source text hash mismatch")
        if min(case["source_tokens"]) < 1024 or max(case["source_tokens"]) > 20000:
            raise ValueError("Source token gate mismatch")
        for asset, sha in case["assets_sha256"].items():
            if digest(Path(asset).read_bytes()) != sha:
                raise ValueError("Raw source artifact changed")
        cases.append(case)
        provenance.append({**entry, "case_id": case["id"], "source_file_sha256": digest(source.read_bytes()),
                           "source_sha256": case["source_sha256"]})
    if len({c["document_id"] for c in cases}) != len(cases):
        raise ValueError("Curation duplicated a document")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", cases)
    write_json(output / "selected_ids.json", [c["id"] for c in cases])
    write_json(output / "curation.json", {"selected": provenance, "excluded": plan["excluded_cases"],
                                         "human_source_review": "pending", "method_results_used": False})
    write_json(output / "manifest.json", {"schema": "supplement_curated_sources_v1", "status": "success",
               "plan_sha256": digest(plan_path.read_bytes()), "documents": len(cases),
               "human_reviews_generated": 0, "method_results_used_for_selection": False,
               "parent_manifest_sha256": {str(p / "manifest.json"): digest((p / "manifest.json").read_bytes()) for p in parents},
               "output_sha256": {str(p.relative_to(output)): digest(p.read_bytes()) for p in output.rglob("*") if p.is_file()}})
    return {"documents": len(cases)}


def prepare_review_input(source, specification, output):
    """Only original texts and source-bound questions are sent to the other reviewer."""
    source, specification, output = Path(source), Path(specification), Path(output)
    if output.exists():
        raise ValueError("Review input already frozen")
    questions = freeze_questions([read_json(source)], [read_json(specification)],
                                 output.with_name(output.stem + "-questions.json"))
    write_json(output, {"schema": "supplement_ai_review_input_v1", "questions": questions,
                       "source_files": [{"path": str(source), "sha256": digest(source.read_bytes())}],
                       "scope": "Read full original versions. Check source quality, answer states, exact evidence, "
                                "sufficiency, alternate locations, and real evidence movement. "
                                "No prior drafter opinions, human judgments or method results supplied."})
    return digest(output.read_bytes())


def audited_review(entry, questions):
    review_input = Path(entry["review_input"])
    payload = read_json(review_input)
    result = read_json(Path(entry["review_output"]))
    if result["input_sha256"] != digest(review_input.read_bytes()):
        raise ValueError("AI review input SHA mismatch")
    if payload["questions"] != questions:
        raise ValueError("AI review applies to a different question version")
    for source in payload["source_files"]:
        if digest(Path(source["path"]).read_bytes()) != source["sha256"]:
            raise ValueError("Reviewed source artifact changed")
        case = read_json(Path(source["path"]))
        if any(q["case_id"] != case["id"] or q["source_sha256"] != case["source_sha256"] for q in questions):
            raise ValueError("Reviewed source does not match delivered source")
    if result.get("reviewer_model_requested") != "gpt-5.6-luna":
        raise ValueError("Unexpected reviewer model")
    return list(validate_ai_reviews(questions, result["items"]).values())


def coverage(cases, questions):
    result = {}
    for language in ("zh", "en"):
        cs = [c for c in cases if c["language"] == language]
        qs = [q for q in questions if q["language"] == language]
        states = Counter(q["answer_state"] for q in qs)
        bands = Counter(c["size_band"] for c in cs)
        related = sum(q["direct_edit_related"] for q in qs)
        result[language] = {
            "documents": len(cs), "questions": len(qs), "size_bands": dict(bands), "answer_states": dict(states),
            "direct_edit_related_questions": related,
            "direct_edit_related_fraction": related / len(qs) if qs else None,
            "stable_unaffected_controls": sum(q["answer_state"] == "stable" and not q["direct_edit_related"] for q in qs),
            "joint_evidence_questions": sum(any(len(es) > 1 for lab in q["labels"].values() for es in lab["evidence_sets"]) for q in qs),
            "evidence_moved_questions": sum(q["evidence_moved"] for q in qs),
            "state_document_counts": {state: len({q["document_id"] for q in qs if q["answer_state"] == state})
                                      for state in ("stable", "changed", "introduced", "removed")},
            "band_gaps_to_target_three": {b: max(0, 3 - bands[b]) for b in ("small", "medium", "large", "extreme")},
            "question_state_gaps_to_target_four": {s: max(0, 4 - states[s]) for s in ("stable", "changed", "introduced", "removed")},
        }
    return result


def build(plan_path):
    plan = read_json(plan_path)
    source_run = Path(plan["source_run"])
    verify_run(source_run)
    source_cases = {c["id"]: c for c in read_json(source_run / "cases.json")}
    entries = plan["documents"]
    cases = [source_cases[entry["case_id"]] for entry in entries]
    specs = [read_json(Path(entry["draft_specification"])) for entry in entries]
    output = Path(plan["output_directory"])
    output.mkdir(parents=True, exist_ok=False)
    questions = freeze_questions(cases, specs, output / "questions.json")
    reviews, provenance = [], []
    for entry, case, spec in zip(entries, cases, specs, strict=True):
        qs = [q for q in questions if q["document_id"] == case["document_id"]]
        items = audited_review(entry, qs)
        for item in items:
            view = copy.deepcopy(item)
            if spec["source_verdict"] != "accept" and item["source_scope"]["verdict"] == "accept":
                view["source_disagreement"] = {"verdict": "uncertain", "reason_zh":
                    "初筛：" + spec["source_reason_zh"] + "；独立复核：" + item["source_scope"]["reason_zh"]}
            reviews.append(view)
        provenance.append({"document_id": case["document_id"], "case_id": case["id"],
                           "source_sha256": case["source_sha256"], "source_urls": case["source_urls"],
                           "drafter_source_verdict": spec["source_verdict"],
                           "source_disagreement": any("source_disagreement" in r for r in reviews[-2:]),
                           "files_sha256": {entry[key]: digest(Path(entry[key]).read_bytes()) for key in (
                               "draft_specification", "review_input", "review_output")}})
    ai = validate_ai_reviews(questions, reviews)
    cov = coverage(cases, questions)
    write_json(output / "cases.json", cases)
    write_json(output / "ai_reviews.json", {"schema": "supplement_ai_aggregation_v1", "items": reviews,
                                           "provenance": provenance, "human_gold": False})
    write_json(output / "coverage.json", cov)
    web = output / "review"
    batches = build_collection(cases, questions, ai, Path(plan["frontend"]), web)
    body = '<table><tr><th>语言</th><th>文章 / 问题</th><th>小 / 中 / 大 / 特大修改</th></tr>'
    for lang, name in (("zh", "中文"), ("en", "英文")):
        row = cov[lang]
        sizes = " / ".join(str(row["size_bands"].get(b, 0)) for b in ("small", "medium", "large", "extreme"))
        body += f'<tr><td>{name}</td><td>{row["documents"]} / {row["questions"]}</td><td>{sizes}</td></tr>'
    body += '</table><p>' + html.escape(plan["coverage_note_zh"]) + '</p>'
    finish_collection(web, batches, body, plan["human_note_zh"])
    summary = {"schema": "revision_supplement_summary_v1", "status": "ai_review_complete_human_pending",
               "documents": len(cases), "questions": len(questions), "version_labels": len(questions) * 2,
               "coverage": cov, "batch_count": len(batches), "model_requested": "gpt-5.6-luna",
               "actual_token_usage": None, "human_reviews_generated": 0, "human_gold": False,
               "new_method_runs": 0, "G2_alignment_audit": False,
               "independent_label_verdicts": dict(Counter(r["labels"][s]["verdict"] for r in reviews for s in ("old", "new"))),
               "human_attention_version_items": dict(Counter(attention_verdict(r, s) for r in reviews for s in ("old", "new"))),
               "source_disagreement_documents": sum(p["source_disagreement"] for p in provenance),
               "provenance": provenance}
    write_json(output / "summary.json", summary)
    write_json(output / "manifest.json", {"schema": "revision_supplement_delivery_v1", "status": "success",
               "plan_sha256": digest(plan_path.read_bytes()), "human_reviews_generated": 0,
               "source_manifest_sha256": digest((source_run / "manifest.json").read_bytes()),
               "code_sha256": {f"scripts/{p}.py": digest(Path(f"scripts/{p}.py").read_bytes()) for p in (
                   "supplement_delivery", "supplement_review", "review_server")},
               "output_sha256": {str(p.relative_to(output)): digest(p.read_bytes()) for p in sorted(output.rglob("*")) if p.is_file()}})
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--curate", action="store_true")
    args = parser.parse_args()
    result = curate_sources(args.plan) if args.curate else build(args.plan)
    print(f"Prepared {result['documents']} documents; human review remains pending.")
