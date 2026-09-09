"""Build a six-item, source-bound human review batch without generating human decisions."""

import argparse
import json
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import validate_questions
from revision_coverage import verify_run
from simplewiki_pilot import change_groups


def build(comparison, questions_path, config_path, output):
    verify_run(comparison)
    cases = read_json(comparison / "cases.json")
    questions = read_json(questions_path)["questions"]
    validate_questions(questions, cases)
    config = read_json(config_path)
    by_id, by_case = {q["id"]: q for q in questions}, {c["id"]: c for c in cases}
    chosen = [by_id[qid] for qid in config["question_ids"]]
    if len({q["document_id"] for q in chosen}) != len(chosen):
        raise ValueError("Small batch requires one question per document")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "comparison_review_packet_v1", "status": "running",
                "comparison_manifest_sha256": digest((comparison / "manifest.json").read_bytes()),
                "questions_sha256": digest(questions_path.read_bytes()),
                "config_sha256": digest(config_path.read_bytes()), "human_reviews_generated": 0,
                "code_sha256": {"scripts/comparison_review.py": digest(Path(__file__).read_bytes())}}
    try:
        records, tasks = [], []
        for q in chosen:
            case = by_case[q["case_id"]]
            pair = []
            for i, side in enumerate(("old", "new"), 1):
                label = q["labels"][side]
                if not label["answerable"] or len(label["evidence_sets"]) != 1 or len(label["evidence_sets"][0]) != 1:
                    raise ValueError("This small UI batch requires one positive sufficient span per version")
                a, b = label["evidence_sets"][0][0]
                did = case["document_id"]
                name = f"sources/{did}-{case[f'{side}_revision']}.txt"
                path = output / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(case[f"{side}_text"], encoding="utf-8")
                record = {"id": f"{did}:v{i}", "document_id": did, "version_id": str(i),
                          "source_type": "text", "text": case[f"{side}_text"], "source_file": name,
                          "source_url": case["source_urls"][i-1], "canonical_sha256": case["source_sha256"][i-1],
                          "source_sha256": case["source_sha256"][i-1], "source_revision_id": case[f"{side}_revision"],
                          "version_label": case["timestamps"][i-1][:10], "counterpart_id": f"{did}:v{3-i}",
                          "pdf_sha256": None, "pdf_file": "", "page_images": [], "evidence_pages": [], "segments": [],
                          "topic": case["topic"], "language": case["language"], "site_name": "中文维基百科" if case["language"] == "zh" else "English Wikipedia",
                          "query_id": q["id"], "query_text": q["query_text"], "question_zh": q["question_zh"],
                          "answer_draft": label["answer_draft"], "answer_zh": label["answer_zh"],
                          "evidence": {"start": a, "end": b}, "annotation_provenance": "agent_draft_not_human_gold",
                          "reading_hint": "只需核对黄色文字是否足以支持答案。可以展开全文；不确定就直接记录，不必查询专业资料。",
                          "edit_description": "真实相邻版本；改动高亮只是阅读辅助，不是正式对齐答案。"}
                pair.append(record)
                tasks.append({"id": f"{did}:v{i}:evidence", "record_id": record["id"], "kind": "evidence"})
            pair[1]["change_groups"] = change_groups(pair[0]["text"], pair[1]["text"], cjk=True)
            records.extend(pair)
        packet = {"schema": "human_review_packet_v2", "packet_name": "下一步 · 3 个问题",
                  "document_order": [q["document_id"] for q in chosen], "records": records, "tasks": tasks,
                  "human_reviewers_at_build": 0, "scope": "draft_evidence_review_not_final_gold_or_G2",
                  "selection_reason": config["selection_reason"], "retrieval_results_used_for_batch_selection": False}
        packet["packet_id"] = digest(json.dumps(packet, ensure_ascii=False, sort_keys=True))
        write_json(output / "packet.json", packet)
        write_json(output / "summary.json", {"packet_id": packet["packet_id"], "documents": len(chosen),
                   "versions": len(records), "tasks": len(tasks), "human_reviews_at_build": 0,
                   "formal_comparison_eligible": False})
        manifest.update(status="success", packet_id=packet["packet_id"])
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes()) for p in sorted(output.rglob("*"))
                                     if p.is_file() and p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.comparison, args.questions, args.config, args.output)
