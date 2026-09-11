"""Independent model review of the first-batch (comparison_002) evidence labels.

The first batch's 52 questions were drafted by an agent and program-checked only;
batches two and three carry an independent model review. This script gives batch
one the same review contract without touching a single label:

  packets    write one review packet per document (question, both version texts,
             bound evidence excerpts, drafted answers, derived answer state) plus
             reviewer instructions, into a local run directory;
  summarise  validate the reviewer's output with the batch-two contract
             (supplement_review.validate_ai_reviews) and write acceptance rates.

Labels, retrieval results and historical scores are never modified.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from supplement_review import validate_ai_reviews  # noqa: E402

SIDES = ("old", "new")
DIMENSIONS = ("source_match", "sufficiency", "answer_accuracy")

INSTRUCTIONS = """# 第一批标签独立复核说明

每个 packet 一篇文章、两道题。对每题的每个版本判断三项：`source_match`（引文是否逐字来自该版本、坐标是否正确）、
`sufficiency`（引文是否足以支持草拟答案的每个要点）、`answer_accuracy`（草拟答案是否与引文一致、无多说）。
每项答 yes / issue / unsure；`verdict` 取 accept（三项都 yes）/ revise / uncertain，并写 `reason_zh`。
无答案的版本：打开全文确认确实没有信息，`source_match` 与 `sufficiency` 针对"缺失理由"判断。
另外每题给 `source_scope`（两版是否同一文章、正文是否可用）、`answer_state`（与 `derived_answer_state` 是否一致）、
`edit_relatedness`（题目是否与两版差异相关；第一批未声明，按实际判断）三项 verdict 与 reason_zh。

输出一个 reviews.json，形如：
[{"question_id": "...", "actor_type": "ai_reviewer", "human_gold": false,
  "labels": {"old": {"verdict": "accept", "decisions": {"source_match": "yes", "sufficiency": "yes", "answer_accuracy": "yes"}, "reason_zh": "..."},
             "new": {...}},
  "source_scope": {"verdict": "accept", "reason_zh": "..."},
  "answer_state": {"verdict": "accept", "reason_zh": "..."},
  "edit_relatedness": {"verdict": "accept", "reason_zh": "..."}}]
不要改任何标签；只输出判断。
"""


def derived_state(labels):
    old, new = labels["old"]["answerable"], labels["new"]["answerable"]
    return "stable_or_changed" if old and new else "introduced" if new else "removed" if old else "unanswerable_both"


def build_packets(questions, cases, output: Path):
    if output.exists():
        raise ValueError("Packet directory exists; use a new numbered directory")
    by_doc = {c["document_id"]: c for c in cases}
    output.mkdir(parents=True)
    (output / "sources").mkdir()
    (output / "README.md").write_text(INSTRUCTIONS, encoding="utf-8")
    index = []
    for doc_id in sorted({q["document_id"] for q in questions}):
        case = by_doc[doc_id]
        files = {}
        for side in SIDES:
            files[side] = f"sources/{doc_id}-{side}.txt"
            (output / files[side]).write_text(case[f"{side}_text"], encoding="utf-8")
        packet = {"document_id": doc_id, "language": case["language"], "title": case.get("title"),
                  "source_files": files, "questions": []}
        for q in (x for x in questions if x["document_id"] == doc_id):
            item = {"question_id": q["id"], "query_text": q["query_text"], "question_zh": q.get("question_zh"),
                    "derived_answer_state": derived_state(q["labels"]), "labels": {}}
            for side in SIDES:
                label, text = q["labels"][side], case[f"{side}_text"]
                item["labels"][side] = {
                    "answerable": label["answerable"], "answer_draft": label.get("answer_draft"),
                    "answer_zh": label.get("answer_zh"), "na_reason": label.get("na_reason"),
                    "evidence_excerpts": [" … ".join(text[a:b] for a, b in alt) for alt in label["evidence_sets"]]}
            packet["questions"].append(item)
        write_json(output / f"{doc_id}.json", packet)
        index.append({"document_id": doc_id, "questions": len(packet["questions"])})
    write_json(output / "index.json", {"schema": "batch1_review_packets_v1", "documents": index,
                                       "labels_modified": False})
    return index


def acceptance(questions, reviews):
    ai = validate_ai_reviews(questions, reviews)
    by_lang = {q["id"]: q["language"] for q in questions}
    answerable = {(q["id"], s): q["labels"][s]["answerable"] for q in questions for s in SIDES}

    def block(keys):
        c = Counter(ai[qid]["labels"][s]["verdict"] for qid, s in keys)
        dims = {d: Counter(ai[qid]["labels"][s]["decisions"][d] for qid, s in keys) for d in DIMENSIONS}
        return {"version_labels": len(keys), "accept": c["accept"], "revise": c["revise"], "uncertain": c["uncertain"],
                "acceptance": round(c["accept"] / len(keys), 4) if keys else None,
                "dimension_yes": {d: dims[d]["yes"] for d in DIMENSIONS}}

    keys = [(q["id"], s) for q in questions for s in SIDES]
    result = {"overall": block(keys),
              "by_language": {lang: block([k for k in keys if by_lang[k[0]] == lang]) for lang in sorted(set(by_lang.values()))},
              "by_answerable": {"answerable": block([k for k in keys if answerable[k]]),
                                "unanswerable": block([k for k in keys if not answerable[k]])},
              "question_level": {key: Counter(r[key]["verdict"] for r in reviews)
                                 for key in ("source_scope", "answer_state", "edit_relatedness")},
              "flagged": [{"question_id": qid, "version": s, "verdict": ai[qid]["labels"][s]["verdict"],
                           "reason_zh": ai[qid]["labels"][s]["reason_zh"]}
                          for qid, s in keys if ai[qid]["labels"][s]["verdict"] != "accept"]}
    return result


def render(rep, meta):
    o = rep["overall"]
    lines = [f"# 第一批标签独立模型复核 {meta['name']}", "",
             f"对象：`{meta['questions_path']}` 的 {meta['questions']} 道题、{o['version_labels']} 个版本标签（comparison_002 批次）。"
             f"复核模型：{meta['reviewer_model']}。合同与第二批相同（`supplement_review.validate_ai_reviews`）。标签未修改，检索未重跑。", "",
             f"**总体**：接受 {o['accept']} / {o['version_labels']}（{100 * o['acceptance']:.0f}%），修订 {o['revise']}，不确定 {o['uncertain']}。", "",
             "| 分组 | 版本标签 | 接受 | 修订 | 不确定 | 接受率 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for title, table in (("语言", rep["by_language"]), ("可答性", rep["by_answerable"])):
        for k, b in table.items():
            rate = f"{100 * b['acceptance']:.0f}%" if b["acceptance"] is not None else "NA"
            lines.append(f"| {title}：{k} | {b['version_labels']} | {b['accept']} | {b['revise']} | {b['uncertain']} | {rate} |")
    lines += ["", "题级判断（accept / revise / uncertain）：" + "；".join(
        f"{k} {dict(v)}" for k, v in rep["question_level"].items()), "", "## 未接受的版本标签", ""]
    lines += [f"- `{f['question_id']}` {f['version']}（{f['verdict']}）：{f['reason_zh']}" for f in rep["flagged"]] or ["无。"]
    lines += ["", "用途：只作为三批标签口径一致的说明与接受率报告；不据此改标签或重跑，如需修订另出新编号。"]
    return "\n".join(lines) + "\n"


def summarise(questions_path: Path, reviews_path: Path, output_stem: Path, reviewer_model: str):
    md, js = output_stem.with_suffix(".md"), output_stem.with_suffix(".json")
    if md.exists() or js.exists():
        raise ValueError("Report exists; historical reports are not overwritten")
    questions = read_json(questions_path)["questions"]
    reviews = read_json(reviews_path)
    reviews = reviews.get("reviews", reviews) if isinstance(reviews, dict) else reviews
    rep = acceptance(questions, reviews)
    meta = {"name": output_stem.name, "questions_path": str(questions_path), "questions": len(questions),
            "questions_sha256": digest(questions_path.read_bytes()), "reviews_sha256": digest(reviews_path.read_bytes()),
            "reviewer_model": reviewer_model, "labels_modified": False, "human_gold": False}
    md.parent.mkdir(parents=True, exist_ok=True)
    write_json(js, {"schema": "batch1_label_review_report_v1", **meta, **rep})
    md.write_text(render(rep, meta), encoding="utf-8")
    return rep


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("packets")
    p.add_argument("--questions", type=Path, default=Path("runs/dense_retrieval_002/questions.json"))
    p.add_argument("--cases", type=Path, default=Path("runs/comparison_002/cases.json"))
    p.add_argument("--output", type=Path, default=Path("runs/comparison_label_review_001/packets"))
    s = sub.add_parser("summarise")
    s.add_argument("--questions", type=Path, default=Path("runs/dense_retrieval_002/questions.json"))
    s.add_argument("--reviews", type=Path, default=Path("runs/comparison_label_review_001/reviews.json"))
    s.add_argument("--reviewer-model", required=True)
    s.add_argument("--output", type=Path, default=Path("reports/comparison_label_review_001"), help="stem")
    args = parser.parse_args()
    if args.command == "packets":
        index = build_packets(read_json(args.questions)["questions"], read_json(args.cases), args.output)
        print(f"{len(index)} packets -> {args.output}")
    else:
        rep = summarise(args.questions, args.reviews, args.output, args.reviewer_model)
        print(f"accepted {rep['overall']['accept']}/{rep['overall']['version_labels']} -> {args.output}.md")


if __name__ == "__main__":
    main()
