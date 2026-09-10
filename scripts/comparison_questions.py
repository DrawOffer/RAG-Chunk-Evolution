"""Bind manually drafted questions to exact source spans before retrieval."""

import argparse
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import validate_questions
from revision_coverage import verify_run


def locate(text, start, end, offset=0, allow_repeated=False):
    if not text.count(start) or (text.count(start) != 1 and not allow_repeated):
        raise ValueError(f"Evidence start is absent or ambiguous: {start[:70]}")
    a = text.index(start, offset)
    if end is None:
        b = text.find("\n\n", a)
        b = len(text) if b < 0 else b
    else:
        if end not in text[a:]:
            raise ValueError(f"Evidence end missing: {end}")
        b = text.index(end, a) + len(end)
    return [a, b]


def build(source_folders, specs_path, output):
    cases = []
    for folder in source_folders:
        verify_run(folder)
        ids = set(read_json(folder / "selected_ids.json"))
        cases.extend(c for c in read_json(folder / "cases.json") if c["id"] in ids)
    specs = read_json(specs_path)
    by_doc = {c["document_id"]: c for c in cases}
    if set(by_doc) != {s["document_id"] for s in specs}:
        raise ValueError("Every selected comparison document needs a draft specification")
    questions = []
    for spec in specs:
        case = by_doc[spec["document_id"]]
        for i, draft in enumerate(spec["questions"], 1):
            labels = {}
            for side in ("old", "new"):
                label = {**draft, **draft.get(side, {})}
                answerable = label.get("answerable", True)
                alternatives = []
                if answerable:
                    text = case[f"{side}_text"]
                    span = locate(text, label["start"], label.get("end"), allow_repeated=label.get("allow_repeated", False))
                    alternatives.append([span])
                    while label.get("allow_repeated", False) and label["start"] in text[span[1]:]:
                        span = locate(text, label["start"], label.get("end"), offset=span[1], allow_repeated=True)
                        alternatives.append([span])
                labels[side] = {"answerable": answerable, "evidence_sets": alternatives,
                                "answer_draft": label["answer"], "answer_zh": label.get("answer_zh", label["answer"]),
                                "na_reason": label.get("na_reason") if not answerable else None}
            questions.append({"id": f"{case['document_id']}:q{i}", "case_id": case["id"],
                              "document_id": case["document_id"], "language": case["language"],
                              "query_text": draft["query"], "question_zh": draft.get("question_zh", draft["query"]),
                              "source_sha256": case["source_sha256"], "labels": labels,
                              "annotation_provenance": "agent_draft_not_human_gold",
                              "human_review": "pending"})
    validate_questions(questions, cases)
    if output.exists():
        raise ValueError("Question output already exists; freeze a new version")
    write_json(output, {"schema": "comparison_question_drafts_v1", "questions": questions,
                       "specs_sha256": digest(specs_path.read_bytes()), "retrieval_results_used": False,
                       "source_manifests": {str(f): digest((f / "manifest.json").read_bytes()) for f in source_folders}})
    print(f"Froze {len(questions)} draft questions over {len(cases)} documents")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", action="append", type=Path, required=True)
    parser.add_argument("--specs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.sources, args.specs, args.output)
