"""Manual spot check of AI-reviewed evidence labels (paper phase 3, task A).

Two steps, both deterministic and both refusing to overwrite:

  sample     draw N version-labels per language from the frozen question inputs and
             write a fill-in file (items.json) plus a readable form (form.md);
  summarise  read the filled items.json and write reports/label_spot_check_NNN.{md,json}
             with agreement counts by language and answerability.

The check never edits labels or reruns experiments. A "yes" judgment means the
label is right as written: the quoted evidence supports the drafted answer, or an
unanswerable label really has no answer anywhere in that version.
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_pilot import digest, read_json, write_json  # noqa: E402

JUDGMENTS = ("yes", "no", "uncertain")
SIDES = ("old", "new")


def version_labels(inputs: Path, cohort: str):
    """One record per (question, version) with the text needed to judge it."""
    questions = read_json(inputs / cohort / "questions.json")["questions"]
    cases = {c["document_id"]: c for c in read_json(inputs / cohort / "cases.json")}
    reviews = ai_reviews(inputs, cohort)
    items = []
    for q in questions:
        case = cases[q["document_id"]]
        for i, side in enumerate(SIDES, 1):
            label = q["labels"][side]
            text = case[f"{side}_text"]
            excerpts = [" … ".join(text[a:b] for a, b in alternative) for alternative in label["evidence_sets"]]
            items.append({
                "id": f"{q['id']}:v{i}", "question_id": q["id"], "document_id": q["document_id"],
                "language": q["language"], "cohort": cohort, "version": side, "version_id": str(i),
                "revision": case[f"{side}_revision"], "source_url": case["source_urls"][i - 1],
                "query_text": q["query_text"], "question_zh": q.get("question_zh"),
                "answer_state": q["answer_state"], "answerable": label["answerable"],
                "answer_draft": label.get("answer_draft"), "answer_zh": label.get("answer_zh"),
                "evidence_excerpts": excerpts, "na_reason": label.get("na_reason"),
                "ai_verdict": reviews.get((q["id"], side), "not_found"),
                "judgment": None, "note": ""})
    return items


def ai_reviews(inputs: Path, cohort: str):
    """question_id, side -> AI verdict, from whichever review file the inputs carry (optional)."""
    found = {}
    for path in sorted(list((inputs / cohort).glob("*review*.json")) + list(inputs.glob("*review*.json"))):
        data = read_json(path)
        rows = data.get("reviews", data if isinstance(data, list) else [])
        for r in rows:
            if isinstance(r, dict) and "question_id" in r and isinstance(r.get("labels"), dict):
                for side in SIDES:
                    if side in r["labels"] and "verdict" in r["labels"][side]:
                        found[(r["question_id"], side)] = r["labels"][side]["verdict"]
    return found


def stratified_sample(items, per_language, seed):
    """Round-robin over (answer_state, answerable) strata so every label kind is represented."""
    rng = random.Random(seed)
    chosen = []
    for language in sorted({i["language"] for i in items}):
        strata = defaultdict(list)
        for item in sorted((i for i in items if i["language"] == language), key=lambda i: i["id"]):
            strata[(item["answer_state"], item["answerable"])].append(item)
        keys = sorted(strata)
        for key in keys:
            rng.shuffle(strata[key])
        picked = []
        while len(picked) < per_language and any(strata[k] for k in keys):
            for key in keys:
                if strata[key] and len(picked) < per_language:
                    picked.append(strata[key].pop())
        chosen.extend(sorted(picked, key=lambda i: i["id"]))
    return chosen


def render_form(items, seed):
    lines = [f"# 标签人工抽查表（seed {seed}，{len(items)} 项）", "",
             "每项只回答一个问题：**这个标签写得对吗？** 有答案的项：引文能否支持草拟答案的每个要点；",
             "无答案的项：打开全文确认该版本确实没有信息。把判断填进 `items.json` 的 `judgment`（yes / no / uncertain），",
             "`note` 写不同意或拿不准的原因。不要改标签本身。", ""]
    for n, item in enumerate(items, 1):
        lines += [f"## {n}. `{item['id']}`", "",
                  f"- 语言 {item['language']} · 版本 {item['version']}（revision {item['revision']}）· 答案变化 {item['answer_state']} · AI 复核 {item['ai_verdict']}",
                  f"- 原文：{item['source_url']}", f"- 问题：{item['query_text']}"]
        if item["question_zh"] and item["question_zh"] != item["query_text"]:
            lines.append(f"- 问题（中）：{item['question_zh']}")
        if item["answerable"]:
            lines.append(f"- 草拟答案：{item['answer_draft']}")
            for k, ex in enumerate(item["evidence_excerpts"], 1):
                lines.append(f"- 引文 {k}：{ex}")
        else:
            lines.append(f"- 标签：本版无答案。理由：{item['na_reason']}")
        lines += ["- 判断：______  备注：______", ""]
    return "\n".join(lines)


def sample(inputs: Path, cohorts, per_language, seed, output: Path):
    if output.exists():
        raise ValueError("Spot-check sample already exists; use a new numbered directory")
    items = [it for cohort in cohorts for it in version_labels(inputs, cohort)]
    chosen = stratified_sample(items, per_language, seed)
    output.mkdir(parents=True)
    write_json(output / "items.json", {"schema": "label_spot_check_items_v1", "seed": seed, "cohorts": list(cohorts),
                                       "per_language": per_language, "population": len(items),
                                       "inputs_manifest_sha256": digest((inputs / "manifest.json").read_bytes())
                                       if (inputs / "manifest.json").exists() else None,
                                       "items": chosen})
    (output / "form.md").write_text(render_form(chosen, seed), encoding="utf-8")
    return chosen


def summarise_items(data):
    items = data["items"]
    bad = [i["id"] for i in items if i.get("judgment") not in JUDGMENTS]
    if bad:
        raise ValueError(f"Every item needs a judgment in {JUDGMENTS}; missing or invalid: {bad}")

    def block(rows):
        c = Counter(r["judgment"] for r in rows)
        return {"items": len(rows), "yes": c["yes"], "no": c["no"], "uncertain": c["uncertain"],
                "agreement": round(c["yes"] / len(rows), 4) if rows else None}

    by_language = {lang: block([i for i in items if i["language"] == lang]) for lang in sorted({i["language"] for i in items})}
    by_answerable = {"answerable": block([i for i in items if i["answerable"]]),
                     "unanswerable": block([i for i in items if not i["answerable"]])}
    by_state = {s: block([i for i in items if i["answer_state"] == s]) for s in sorted({i["answer_state"] for i in items})}
    disagreements = [{"id": i["id"], "language": i["language"], "judgment": i["judgment"], "note": i["note"]}
                     for i in items if i["judgment"] != "yes"]
    return {"schema": "label_spot_check_report_v1", "seed": data["seed"], "cohorts": data["cohorts"],
            "population": data["population"], "overall": block(items), "by_language": by_language,
            "by_answerable": by_answerable, "by_answer_state": by_state, "disagreements": disagreements,
            "labels_modified": False, "experiments_rerun": False, "human_gold": False,
            "scope": "single-author spot check of AI-reviewed labels; reported as a rate, not used to change labels"}


def render_report(rep, items_path):
    o = rep["overall"]
    lines = [f"# 标签人工抽查 {items_path.parent.name}", "",
             f"抽样 seed {rep['seed']}，总体 {rep['population']} 个版本标签（{', '.join(rep['cohorts'])}），抽 {o['items']} 项。",
             "判断由作者逐项完成；标签本身未修改，实验未重跑，不构成人工金标准。", "",
             f"**总体**：同意 {o['yes']} / {o['items']}（{100 * o['agreement']:.0f}%），不同意 {o['no']}，不确定 {o['uncertain']}。", "",
             "| 分组 | 项数 | 同意 | 不同意 | 不确定 | 同意率 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for title, table in (("语言", rep["by_language"]), ("可答性", rep["by_answerable"]), ("答案变化", rep["by_answer_state"])):
        for key, b in table.items():
            rate = f"{100 * b['agreement']:.0f}%" if b["agreement"] is not None else "NA"
            lines.append(f"| {title}：{key} | {b['items']} | {b['yes']} | {b['no']} | {b['uncertain']} | {rate} |")
    lines += ["", "## 不同意或不确定的项", ""]
    lines += [f"- `{d['id']}`（{d['language']}，{d['judgment']}）：{d['note'] or '无备注'}" for d in rep["disagreements"]] or ["无。"]
    lines += ["", f"逐项判断见 `{items_path}`。"]
    return "\n".join(lines) + "\n"


def summarise(items_path: Path, output_stem: Path):
    md, js = output_stem.with_suffix(".md"), output_stem.with_suffix(".json")
    if md.exists() or js.exists():
        raise ValueError("Report exists; historical reports are not overwritten")
    rep = summarise_items(read_json(items_path))
    md.parent.mkdir(parents=True, exist_ok=True)
    rep["items_sha256"] = digest(items_path.read_bytes())
    write_json(js, rep)
    md.write_text(render_report(rep, items_path), encoding="utf-8")
    return rep


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--inputs", type=Path, default=Path("runs/supplement_experiment_inputs_001"))
    s.add_argument("--cohort", action="append", default=None, help="repeatable; default primary_ai_consistent")
    s.add_argument("--per-language", type=int, default=10)
    s.add_argument("--seed", type=int, default=20260911)
    s.add_argument("--output", type=Path, default=Path("runs/label_spot_check_001"))
    r = sub.add_parser("summarise")
    r.add_argument("--items", type=Path, default=Path("runs/label_spot_check_001/items.json"))
    r.add_argument("--output", type=Path, default=Path("reports/label_spot_check_001"), help="stem; .md and .json are written")
    args = parser.parse_args()
    if args.command == "sample":
        chosen = sample(args.inputs, args.cohort or ["primary_ai_consistent"], args.per_language, args.seed, args.output)
        print(f"sampled {len(chosen)} items -> {args.output}/items.json and form.md")
    else:
        rep = summarise(args.items, args.output)
        print(f"agreement {rep['overall']['yes']}/{rep['overall']['items']} -> {args.output}.md")


if __name__ == "__main__":
    main()
