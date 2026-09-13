"""Run the frozen AI-reviewed supplement without generating human annotations."""

import argparse
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from dense_retrieval import validate_questions
from revision_coverage import verify_run
from supplement_delivery import audited_review
from supplement_review import validate_ai_reviews
from tokenizers import Tokenizer


def checked_file(path, expected):
    if digest(path.read_bytes()) != expected:
        raise ValueError(f"Frozen input hash mismatch: {path}")


def validate_cohorts(workflow, cases, questions, reviews, provenance):
    """Reject silent omissions, duplicates and changes to source-based selection."""
    by_doc = {c["document_id"]: c for c in cases}
    if len(by_doc) != len(cases):
        raise ValueError("Duplicate source document")
    validate_questions(questions, cases)
    ai = validate_ai_reviews(questions, reviews)
    provenance = {p["document_id"]: p for p in provenance}
    expected_primary = set()
    for doc in by_doc:
        qs = [q for q in questions if q["document_id"] == doc]
        if len(qs) != 2:
            raise ValueError("Each frozen source must retain both questions")
        p = provenance[doc]
        if (p["drafter_source_verdict"] == "accept" and not p["source_disagreement"]
                and all(ai[q["id"]]["source_scope"]["verdict"] == "accept" for q in qs)):
            expected_primary.add(doc)
        if any(ai[q["id"]]["labels"][s]["verdict"] != "accept" for q in qs for s in ("old", "new")):
            raise ValueError("Unaccepted AI evidence label cannot be silently used")
    expected = {"primary_ai_consistent": expected_primary,
                "source_uncertain_diagnostic": set(by_doc) - expected_primary}
    if set(workflow["cohorts"]) != set(expected):
        raise ValueError("Unexpected source cohorts")
    for name, ids in expected.items():
        cohort = workflow["cohorts"][name]
        actual = cohort["document_ids"]
        qids = {q["id"] for q in questions if q["document_id"] in ids}
        if (len(actual) != len(set(actual)) or set(actual) != ids
                or set(cohort["question_ids"]) != qids or len(cohort["question_ids"]) != len(qids)
                or cohort["documents"] != len(ids) or cohort["questions"] != len(qids)
                or cohort["version_labels"] != 2 * len(qids)
                or cohort["languages"] != dict(Counter(by_doc[d]["language"] for d in ids))):
            raise ValueError("Frozen cohort membership/count mismatch")
    return expected


def prepare(plan_path):
    plan = read_json(plan_path)
    workflow_path = Path(plan["workflow_path"])
    checked_file(workflow_path, plan["workflow_sha256"])
    workflow = read_json(workflow_path)
    source = Path(workflow["source_run"])
    checked_file(source / "manifest.json", workflow["source_manifest_sha256"])
    source_manifest = verify_run(source)
    cases = read_json(source / "cases.json")
    question_file = read_json(source / "questions.json")
    questions = question_file["questions"]
    reviews = read_json(source / "ai_reviews.json")
    cohorts = validate_cohorts(workflow, cases, questions, reviews["items"], reviews["provenance"])
    cal = Path(plan["calibration_run"])
    checked_file(cal / "manifest.json", plan["calibration_manifest_sha256"])
    cal_manifest = verify_run(cal)
    calibration = read_json(cal / "calibration.json")
    if calibration["selection"]["status"] != "passed" or plan["method_settings"] != calibration["selection"]["chosen"]:
        raise ValueError("Frozen calibration settings changed")
    for path, sha in cal_manifest["code_sha256"].items():
        checked_file(Path(path), sha)
    excluded = read_json(Path(plan["prior_exclusion_plan"]))
    docs = set(excluded["excluded_document_ids"]) | set(calibration["source_document_ids"])
    topics = set(excluded["excluded_topic_groups"]) | set(calibration["source_topic_groups"])
    config = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    checked_file(Path(config["path"]), config["sha256"])
    meter = TokenMeter(Tokenizer.from_file(config["path"]))
    for c in cases:
        if c["document_id"] in docs or c["topic_group"] in topics:
            raise ValueError("Previously exposed document/topic leaked into supplement")
        if c["cohort"] != "natural" or not c["eligible_for_development"] or c["exclusion_reasons"]:
            raise ValueError("Ineligible or non-natural source")
        if c["source_sha256"] != [digest(c[s + "_text"]) for s in ("old", "new")]:
            raise ValueError("Source hash mismatch")
        for asset, sha in c["assets_sha256"].items():
            checked_file(Path(asset), sha)
        # The adjacent-version metadata is bound to the frozen source assets.
        revision_asset = next(Path(p) for p in c["assets_sha256"] if p.endswith("-revisions.json"))
        revision_data = read_json(revision_asset)
        pages = revision_data["query"]["pages"]
        if len(pages) != 1 or pages[0]["pageid"] != c["page_id"]:
            raise ValueError("Revision metadata belongs to another article")
        metadata = pages[0]["revisions"]
        new = next(r for r in metadata if r["revid"] == c["new_revision"])
        if new["parentid"] != c["old_revision"]:
            raise ValueError("Source versions are not adjacent")
        lengths = [meter.count(c[s + "_text"]) for s in ("old", "new")]
        if lengths != c["source_tokens"] or any(not 1024 <= n <= 20000 for n in lengths):
            raise ValueError("Frozen text length gate failed")
    delivery_path = Path(plan["source_delivery_plan"])
    checked_file(delivery_path, source_manifest["plan_sha256"])
    for provenance in reviews["provenance"]:
        for path, sha in provenance.get("files_sha256", {}).items():
            checked_file(Path(path), sha)
    for batch in reviews.get("batch_provenance", []):
        checked_file(Path(batch["draft_specification"]), batch["draft_sha256"])
        checked_file(Path(batch["review_output"]), batch["review_sha256"])
        if batch.get("document_scope_questions"):
            checked_file(
                Path(batch["document_scope_questions"]),
                batch["document_scope_sha256"],
            )
    delivery_plan = read_json(delivery_path)
    if "documents" in delivery_plan:
        for entry in delivery_plan["documents"]:
            audited_review(entry, [q for q in questions if q["case_id"] == entry["case_id"]])
    elif "review_batches" not in delivery_plan:
        raise ValueError("Unsupported source delivery plan")
    output = Path(plan["input_output"])
    output.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(plan_path, output / "plan.json")
    shutil.copyfile(workflow_path, output / "workflow.json")
    shutil.copyfile(Path("docs/research_protocol.md"), output / "research_protocol.md")
    shutil.copyfile(source / "questions.json", output / "questions.json")
    for name, ids in cohorts.items():
        folder = output / name
        folder.mkdir()
        selected = [c for c in cases if c["document_id"] in ids]
        qs = [q for q in questions if q["document_id"] in ids]
        write_json(folder / "cases.json", selected)
        write_json(folder / "selected_ids.json", [c["id"] for c in selected])
        write_json(folder / "questions.json", {**question_file, "questions": qs})
        write_json(folder / "ai_reviews.json", {**reviews,
                   "items": [r for r in reviews["items"] if r["question_id"] in {q["id"] for q in qs}],
                   "provenance": [p for p in reviews["provenance"] if p["document_id"] in ids]})
        write_json(folder / "manifest.json", {"schema": "supplement_experiment_sources_v1", "status": "success",
                   "split": "supplement_comparison", "cohort": name, "label_provenance": workflow["label_provenance"],
                   "human_gold": False, "question_sha256": digest((folder / "questions.json").read_bytes()),
                   "source_manifest_sha256": workflow["source_manifest_sha256"],
                   "plan_sha256": digest(plan_path.read_bytes()),
                   "output_sha256": {p.name: digest(p.read_bytes()) for p in folder.glob("*.json")}})
    code = ["scripts/supplement_experiment.py", "scripts/comparison_run.py", "scripts/dense_retrieval.py",
            "scripts/length_calibration.py", "scripts/chunking_pilot.py", "scripts/steadlith_adapter.py",
            "scripts/supplement_delivery.py", "scripts/supplement_review.py"]
    (output / "code").mkdir()
    for path in code:
        shutil.copyfile(path, output / "code" / Path(path).name)
    write_json(output / "manifest.json", {"schema": "supplement_experiment_input_v1", "status": "success",
               "protocol_version": plan["protocol_version"], "metric_version": plan["metric_version"],
               "human_gold": False, "human_reviews_generated": 0, "final_held_out_used": False,
               "source_manifest_sha256": workflow["source_manifest_sha256"],
               "plan_sha256": digest(plan_path.read_bytes()), "code_sha256": {p: digest(Path(p).read_bytes()) for p in code},
               "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
               "tracked_diff_sha256": digest(subprocess.check_output(["git", "diff"])),
               "checks": {"documents": len(cases), "question_objects_unchanged": len(questions),
                          "source_versions": len(cases)*2, "independent_ai_version_labels": len(questions)*2,
                          "calibration_and_prior_exposure_disjoint": True, "method_parameters_unchanged": True},
               "output_sha256": {str(p.relative_to(output)): digest(p.read_bytes()) for p in output.rglob("*") if p.is_file()}})
    return {"status": "prepared", "documents": len(cases), "questions": len(questions)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.plan))
