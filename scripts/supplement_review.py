"""Freeze source-bound draft questions and deliver independently reviewed small batches."""

import argparse
import html
import itertools
import json
import math
import shutil
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from dense_retrieval import validate_questions
from revision_coverage import verify_run
from simplewiki_pilot import change_groups


def bind_quotes(text, quote_sets):
    """Bind every exact occurrence; OR across sets, AND across spans in one set."""
    result = []
    for quotes in quote_sets:
        if not quotes:
            raise ValueError("Empty evidence group")
        choices = []
        for quote in quotes:
            if not isinstance(quote, str) or not quote.strip():
                raise ValueError("Empty evidence quote")
            occurrences, at = [], 0
            while True:
                start = text.find(quote, at)
                if start < 0:
                    break
                occurrences.append([start, start + len(quote)])
                at = start + 1
            if not occurrences:
                raise ValueError(f"Evidence quote missing: {quote[:90]}")
            choices.append(occurrences)
        if math.prod(len(c) for c in choices) > 64:
            raise ValueError("Too many ambiguous alternatives; provide a more specific quote")
        for combination in itertools.product(*choices):
            spans = sorted(combination)
            if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
                continue
            if spans not in result:
                result.append(spans)
    if quote_sets and not result:
        raise ValueError("No valid non-overlapping evidence alternative")
    return sorted(result)


def freeze_questions(cases, specs, output):
    by_doc = {c["document_id"]: c for c in cases}
    if len(by_doc) != len(cases) or set(by_doc) != {s["document_id"] for s in specs}:
        raise ValueError("Question specifications must match unique source documents")
    questions = []
    for spec in specs:
        case = by_doc[spec["document_id"]]
        if spec.get("source_case_id", case["id"]) != case["id"]:
            raise ValueError("Draft refers to another revision pair")
        if len(spec["questions"]) != 2:
            raise ValueError("Each source needs two distinct draft questions")
        if len({q["query_text"] for q in spec["questions"]}) != 2:
            raise ValueError("Duplicate questions for the same source")
        for index, draft in enumerate(spec["questions"], 1):
            if type(draft["direct_edit_related"]) is not bool or type(draft.get("evidence_moved", False)) is not bool:
                raise ValueError("Evidence change flags must be explicit booleans")
            if draft.get("evidence_moved") and not draft["direct_edit_related"]:
                raise ValueError("Moved evidence must be edit-related")
            if not all(isinstance(draft.get(k), str) and draft[k].strip() for k in (
                    "query_text", "question_zh", "change_explanation_zh")):
                raise ValueError("Question text and change explanation must not be empty")
            labels = {}
            for side in ("old", "new"):
                label = draft["labels"][side]
                if type(label["answerable"]) is not bool:
                    raise ValueError("Answerability must be explicit")
                evidence_sets = bind_quotes(case[f"{side}_text"], label.get("evidence_quotes", []))
                if label["answerable"] != bool(evidence_sets):
                    raise ValueError("Evidence/answerability disagreement")
                if not label["answerable"]:
                    search = label.get("absence_search", {})
                    if (not label.get("absence_reason") or search.get("scope") != "full_document"
                            or not search.get("terms") or not search.get("alternatives_checked")):
                        raise ValueError("Absent-answer draft needs a full-source check and reason")
                labels[side] = {"answerable": label["answerable"], "evidence_sets": evidence_sets,
                                "answer_draft": label["answer_draft"], "answer_zh": label["answer_zh"],
                                "na_reason": label.get("absence_reason"),
                                "absence_search": label.get("absence_search")}
            old, new = labels["old"]["answerable"], labels["new"]["answerable"]
            state = draft["answer_state"]
            if state not in {"stable", "changed", "introduced", "removed"}:
                raise ValueError("Invalid answer-state label")
            if (state in {"stable", "changed"} and not (old and new)
                    or state == "introduced" and (old or not new)
                    or state == "removed" and (not old or new)):
                raise ValueError("Answer state disagrees with version answerability")
            questions.append({"id": f"{case['document_id']}:supplement-q{index}",
                              "case_id": case["id"], "document_id": case["document_id"], "language": case["language"],
                              "query_text": draft["query_text"], "question_zh": draft["question_zh"],
                              "source_sha256": case["source_sha256"], "labels": labels,
                              "answer_state": state, "direct_edit_related": draft["direct_edit_related"],
                              "evidence_moved": draft.get("evidence_moved", False),
                              "change_explanation_zh": draft["change_explanation_zh"],
                              "annotation_provenance": "agent_draft_not_human_gold", "human_review": "pending"})
    validate_questions(questions, cases)
    if output.exists():
        raise ValueError("Freeze a new question output; existing versions are immutable")
    write_json(output, {"schema": "supplement_question_drafts_v1", "questions": questions,
                       "source_method_results_used": False, "human_gold": False})
    return questions


def make_packet(cases, questions, ai_by_question, output, batch_number):
    if not 1 <= len(questions) <= 3 or len({q["document_id"] for q in questions}) != len(questions):
        raise ValueError("Each batch needs at most three questions from distinct documents")
    validate_questions(questions, cases)
    by_id = {c["id"]: c for c in cases}
    output.mkdir(parents=True, exist_ok=False)
    (output / "sources").mkdir()
    records, tasks = [], []
    for question in questions:
        case = by_id[question["case_id"]]
        ai = ai_by_question[question["id"]]
        pair = []
        for i, side in enumerate(("old", "new"), 1):
            label = question["labels"][side]
            rid = f"{question['id']}:v{i}"
            source_file = f"sources/{case['document_id']}-{case[side + '_revision']}.txt"
            (output / source_file).write_text(case[side + "_text"], encoding="utf-8")
            evidence = label["evidence_sets"][0][0] if label["evidence_sets"] else None
            review = ai["labels"][side]
            broader_issues = [f"{title}：{ai[key]['reason_zh']}" for key, title in (
                ("source_scope", "来源疑点"), ("source_disagreement", "两次来源判断有分歧"),
                ("answer_state", "答案变化分类"), ("edit_relatedness", "与改动的关系"))
                if key in ai and ai[key]["verdict"] != "accept"]
            pair.append({"id": rid, "document_id": case["document_id"], "version_id": str(i),
                         "counterpart_id": f"{question['id']}:v{3-i}", "source_type": "text",
                         "text": case[side + "_text"], "source_file": source_file, "source_url": case["source_urls"][i-1],
                         "canonical_sha256": case["source_sha256"][i-1], "source_sha256": case["source_sha256"][i-1],
                         "source_revision_id": case[side + "_revision"], "version_label": case["timestamps"][i-1][:10],
                         "pdf_sha256": None, "pdf_file": "", "page_images": [], "evidence_pages": [], "segments": [],
                         "topic": case["topic"], "language": case["language"],
                         "site_name": "中文维基百科" if case["language"] == "zh" else "English Wikipedia",
                         "query_id": question["id"], "query_text": question["query_text"], "question_zh": question["question_zh"],
                         "answer_draft": label["answer_draft"], "answer_zh": label["answer_zh"],
                         "answerable": label["answerable"], "evidence_sets": label["evidence_sets"],
                         "evidence": {"start": evidence[0], "end": evidence[1]} if evidence else None,
                         "absence_reason": label.get("na_reason"), "absence_search": label.get("absence_search"),
                         "answer_state": question["answer_state"], "edit_description": question["change_explanation_zh"],
                         "ai_review": {"reviewer_model": "gpt-5.6-luna", "verdict": attention_verdict(ai, side),
                                       "reason_zh": "；".join([*broader_issues, "本版依据：" + review["reason_zh"]])},
                         "annotation_provenance": "agent_draft_not_human_gold",
                         "reading_hint": "逐版检查；多段依据需共同支持答案。AI 意见仅供参考，人工判断没有默认值。"})
            tasks.append({"id": rid + ":evidence", "record_id": rid, "kind": "evidence"})
        pair[1]["change_groups"] = change_groups(pair[0]["text"], pair[1]["text"], cjk=case["language"] == "zh")
        records.extend(pair)
    packet = {"schema": "human_review_packet_v2", "packet_name": f"补充数据 · 第 {batch_number} 批",
              "document_order": [q["document_id"] for q in questions], "records": records, "tasks": tasks,
              "scope": "ai_assisted_draft_evidence_review_not_human_gold_or_G2", "human_reviewers_at_build": 0,
              "retrieval_results_used_for_batch_selection": False}
    packet["packet_id"] = digest(json.dumps(packet, ensure_ascii=False, sort_keys=True))
    write_json(output / "packet.json", packet)
    write_json(output / "summary.json", {"packet_id": packet["packet_id"], "questions": len(questions),
                                        "tasks": len(tasks), "human_reviews_at_build": 0})
    return packet


def attention_verdict(review, side=None):
    verdicts = [review[key]["verdict"] for key in (
        "source_scope", "source_disagreement", "answer_state", "edit_relatedness") if key in review]
    verdicts.extend(review["labels"][s]["verdict"] for s in ([side] if side else ("old", "new")))
    return "revise" if "revise" in verdicts else "uncertain" if "uncertain" in verdicts else "accept"


def group_batches(questions, ai):
    def priority(q):
        return ({"revise": 0, "uncertain": 1, "accept": 2}[attention_verdict(ai[q["id"]])],
                q["document_id"], q["id"])
    remaining = sorted(questions, key=priority)
    batches = []
    while remaining:
        batch, seen = [], set()
        for q in list(remaining):
            if q["document_id"] not in seen:
                batch.append(q)
                seen.add(q["document_id"])
                remaining.remove(q)
            if len(batch) == 3:
                break
        batches.append(batch)
    return batches


def validate_ai_reviews(questions, reviews):
    """Check completeness and contract, not the truth of the AI's judgments."""
    expected = {q["id"] for q in questions}
    if len(reviews) != len(expected) or {r["question_id"] for r in reviews} != expected:
        raise ValueError("AI review must cover every question exactly once")
    for review in reviews:
        if review.get("actor_type") != "ai_reviewer" or review.get("human_gold") is not False:
            raise ValueError("AI review cannot be recorded as human gold")
        if set(review["labels"]) != {"old", "new"}:
            raise ValueError("Both versions require an AI judgment")
        for side in ("old", "new"):
            label = review["labels"][side]
            if label["verdict"] not in {"accept", "revise", "uncertain"}:
                raise ValueError("Invalid AI verdict")
            if set(label["decisions"]) != {"source_match", "sufficiency", "answer_accuracy"}:
                raise ValueError("Missing AI review dimensions")
            values = set(label["decisions"].values())
            if not values <= {"yes", "issue", "unsure"} or not label["reason_zh"].strip():
                raise ValueError("Invalid AI decisions or missing explanation")
            if label["verdict"] == "accept" and values != {"yes"}:
                raise ValueError("AI acceptance conflicts with its dimension judgments")
        for key in ("source_scope", "answer_state", "edit_relatedness"):
            if review[key]["verdict"] not in {"accept", "revise", "uncertain"} or not review[key]["reason_zh"]:
                raise ValueError("Missing source, answer-state or edit-relatedness review")
    return {r["question_id"]: r for r in reviews}


def build_collection(cases, questions, ai, frontend, output):
    if set(ai) != {q["id"] for q in questions}:
        raise ValueError("Every delivered question needs an AI review")
    output.mkdir(parents=True, exist_ok=False)
    entries = []
    for i, group in enumerate(group_batches(questions, ai), 1):
        name = f"batch-{i:03d}"
        folder = output / name
        packet = make_packet(cases, group, ai, folder, i)
        for source in frontend.rglob("*"):
            if source.is_file():
                target = folder / source.relative_to(frontend)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    raise ValueError("Frontend/source asset collision")
                shutil.copyfile(source, target)
        write_json(folder / "manifest.json", {"schema": "supplement_review_batch_v1", "status": "success",
                   "packet_id": packet["packet_id"], "human_reviews_generated": 0,
                   "output_sha256": {str(p.relative_to(folder)): digest(p.read_bytes()) for p in folder.rglob("*") if p.is_file()}})
        entries.append({"directory": name, "packet_id": packet["packet_id"], "question_ids": [q["id"] for q in group],
                        "topics": [next(c["topic"] for c in cases if c["id"] == q["case_id"])
                                   + ("（中）" if q["language"] == "zh" else "（英）") for q in group],
                        "tasks": len(packet["tasks"]), "issues": sum(attention_verdict(ai[q["id"]], s) != "accept" for q in group for s in ("old", "new"))})
    write_json(output / "collection.json", {"schema": "supplement_review_collection_v1", "batches": entries,
               "questions": len(questions), "version_tasks": len(questions) * 2, "human_gold": False})
    return entries


def finish_collection(output, entries, coverage, note):
    """Write a small index; AI decisions never create human progress."""
    cards = []
    for i, entry in enumerate(entries, 1):
        title = " · ".join(entry["topics"])
        role = f"{entry['issues']} 个版本项有疑点" if entry["issues"] else "AI 判为可接受 · 供抽查"
        cards.append(f'<a class="batch" href="{entry["directory"]}/"><span>第 {i} 批 · {entry["tasks"]} 项</span>'
                     f'<h2>{html.escape(title)}</h2><p>{role}</p>'
                     f'<small data-progress="{entry["directory"]}">正在读取共享进度…</small></a>')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>补充数据 · 人工核对入口</title><style>
body{margin:0;background:#f3f5f4;color:#22372e;font:16px/1.65 system-ui,sans-serif}main{max-width:1080px;margin:auto;padding:32px 24px 80px}nav{display:flex;gap:20px}a{color:inherit}h1{font-size:32px;line-height:1.3;margin:30px 0 12px}.lead{max-width:800px}.note{padding:16px 20px;border-left:4px solid #bd995e;background:#fff7e9}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:24px}.batch{text-decoration:none;display:block;background:white;padding:20px;border:1px solid #d5ded8;border-radius:12px}.batch:hover{border-color:#537868;box-shadow:0 4px 12px #243f3210}.batch h2{font-size:18px;margin:10px 0}.batch span,.batch small{font-size:13px;color:#53645b}.batch p{font-size:14px}.coverage{padding:18px;background:white;border:1px solid #d5ded8;border-radius:12px;margin:24px 0}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px;border-bottom:1px solid #e2e8e4}details{margin:20px 0}summary{cursor:pointer}@media(max-width:700px){.grid{grid-template-columns:1fr}main{padding:20px 16px}h1{font-size:26px}table{font-size:13px}}
</style><main><nav><a href="/?view=study">研究进度</a><a href="/next/">上一批记录</a></nav>
<h1>先看 AI 疑点，再抽查通过项</h1><p class="lead">每批最多 3 道题、6 个版本项。先读这道题改了什么，再分别核对旧版和新版。AI 已做初审，所有人工选项仍由你填写；进度保存在本地，所有人共用。</p>
<p class="note">__NOTE__</p><section class="coverage"><b>本轮材料覆盖</b>__COVERAGE__</section>
<p><a href="batch-001/" style="display:inline-block;background:#244b3b;color:white;padding:10px 22px;border-radius:8px;text-decoration:none">先核对第 1 批 →</a> <span style="font-size:14px">先看 3 道题；其余批次可以之后再查。</span></p>
<details><summary>遇到无答案、多段依据时怎么核对</summary><p>“没有充分依据”只针对这篇文章的当前版本。请展开全文，检查是否还有其他表述；拿不准就选不确定。多段依据要合起来支持完整答案；可替代证据组则任选完整的一组。AI 的看法可以展开查看，但不会自动记为人工通过。</p></details>
<div class="grid">__CARDS__</div><p>这一轮只补数据和核验草稿，尚未运行新分片或检索实验。</p></main>
<script>for(const el of document.querySelectorAll('[data-progress]')){fetch(el.dataset.progress+'/api/export',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(d=>{el.textContent='人工已保存 '+d.reviews.length+' 项';}).catch(()=>{el.textContent='共享进度暂未读取，请打开本批确认';});}</script></html>'''
    page = page.replace("__NOTE__", html.escape(note)).replace("__COVERAGE__", coverage).replace("__CARDS__", "".join(cards))
    (output / "index.html").write_text(page, encoding="utf-8")
    write_json(output / "manifest.json", {"schema": "supplement_review_collection_build_v1", "status": "success",
               "human_reviews_generated": 0, "human_gold": False,
               "output_sha256": {str(p.relative_to(output)): digest(p.read_bytes()) for p in sorted(output.rglob("*")) if p.is_file()}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--specs", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    verify_run(args.sources)
    selected = set(read_json(args.sources / "selected_ids.json"))
    source_cases = [c for c in read_json(args.sources / "cases.json") if c["id"] in selected]
    all_specs = [s for path in args.specs for s in read_json(path)["specs"]]
    freeze_questions(source_cases, all_specs, args.output)
