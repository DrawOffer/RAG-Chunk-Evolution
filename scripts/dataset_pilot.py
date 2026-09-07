"""Build a small, auditable development dataset. No chunkers or model calls."""

import argparse
import csv
import difflib
import hashlib
import html
import json
import re
import subprocess
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

DEV_SHA = "2252147b738a52133f7617b352c7e77639b0efe951adeacb3e371a4cd6dbfadf"
PLACEHOLDERS = re.compile(r"\[(?:MATH|EQUATION|REF|CITATION)\]")
STRATA = (
    "changed_short",
    "changed_medium",
    "changed_long",
    "placeholder_risk",
    "identical_control",
)


def digest(value):
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def write_jsonl(path, values):
    path.write_text(
        "".join(json.dumps(v, ensure_ascii=False, sort_keys=True) + "\n" for v in values)
    )


def load_config(path):
    config = read_json(path)
    if config["schema"] != "dataset_pilot_config_v1":
        raise ValueError("Unsupported config schema")
    if config["source_split"] != "dev" or config["study_split"] != "development":
        raise ValueError("Pilot can only use development documents")
    if config["dataset"]["sha256"] != DEV_SHA:
        raise ValueError("Pilot must use the pinned original dev release")
    ids = [r["document_id"] for r in config["transitions"]]
    if len(ids) != 10 or len(set(ids)) != 10:
        raise ValueError("Pilot requires ten distinct source documents")
    expected = {
        "algorithm": "sha256(seed + colon + document_id), ascending within each stratum, first two",
        "seed": "20260907",
        "version_pair": [1, 2],
        "minimum_source_tokens": 1024,
        "length_boundaries": [4096, 8192],
        "placeholder_risk_threshold": 0.15,
        "priority": ["identical_control", "placeholder_risk", "changed_by_length"],
        "strata_counts": dict.fromkeys(STRATA, 2),
    }
    if config["selection"] != expected:
        raise ValueError("Selection policy has changed; use a new schema and cohort")
    for row in config["transitions"]:
        if (row["old_version"], row["new_version"]) != (1, 2):
            raise ValueError("Pilot requires consecutive versions v1 and v2")
        if not re.fullmatch(r"https://arxiv.org/abs/[a-zA-Z0-9./-]+", row["source_url"]):
            raise ValueError("Unexpected source URL")
    return config


def verified_asset(root, asset):
    path = root / asset["path"]
    if digest(path.read_bytes()) != asset["sha256"]:
        raise ValueError(f"Asset SHA-256 mismatch: {asset['path']}")
    return path


def fetch_asset(root, asset):
    path = root / asset["path"]
    if path.exists():
        verified_asset(root, asset)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            with urllib.request.urlopen(asset["url"], timeout=45) as response:
                while block := response.read(1024 * 1024):
                    handle.write(block)
        if digest(temporary.read_bytes()) != asset["sha256"]:
            raise ValueError("Downloaded asset SHA-256 mismatch")
        path.hardlink_to(temporary)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def sentence_coordinates(sentence_id):
    try:
        doc, v, p, s = sentence_id.rsplit("-", 3)
        version, paragraph, sentence = int(v), int(p), int(s)
        if not doc or version < 1 or min(paragraph, sentence) < 0:
            raise ValueError
        return doc, version, paragraph, sentence
    except (ValueError, AttributeError) as exc:
        raise ValueError("Malformed sentence coordinate") from exc


def reconstruct(doc_id, version, record):
    rows, seen = [], set()
    for sid, raw in record[str(version)].items():
        doc, v, p, s = sentence_coordinates(sid)
        if (doc, v) != (doc_id, version) or (p, s) in seen or not isinstance(raw, str):
            raise ValueError("Inconsistent or duplicated sentence coordinate")
        seen.add((p, s))
        rows.append((p, s, sid, raw.replace("\r\n", "\n").replace("\r", "\n")))
    rows.sort()
    text, sentences, separators, paragraphs = "", [], [], []
    previous, paragraph_start = None, 0
    for p, s, sid, value in rows:
        if previous is not None:
            separator = " " if previous == p else "\n\n"
            if p != previous:
                paragraphs.append({"start": paragraph_start, "end": len(text)})
            separators.append({"start": len(text), "end": len(text) + len(separator)})
            text += separator
            if p != previous:
                paragraph_start = len(text)
        sentences.append(
            {
                "source_sentence_id": sid,
                "paragraph_index": p,
                "sentence_index": s,
                "start": len(text),
                "end": len(text) + len(value),
                "text_sha256": digest(value),
            }
        )
        text += value
        previous = p
    if rows:
        paragraphs.append({"start": paragraph_start, "end": len(text)})
    if not text.strip():
        raise ValueError("Empty reconstructed document")
    matches = list(PLACEHOLDERS.finditer(text))
    return {
        "schema": "canonical_document_v1",
        "document_id": doc_id,
        "version_id": str(version),
        "study_split": "development",
        "source_split": "dev",
        "coordinate_system": "Unicode code points; zero-based half-open intervals",
        "reconstruction": "released_sentence_reconstruction_v1",
        "text": text,
        "text_sha256": digest(text),
        "sentences": sentences,
        "paragraphs": paragraphs,
        "generated_separators": separators,
        "license_url": record.get("license", {}).get(str(version)),
        "source_url": record["arxiv_link"] + "v" + str(version),
        "placeholder_count": len(matches),
        "placeholder_char_fraction": sum(m.end() - m.start() for m in matches) / len(text),
    }


def measure_tokens(doc, tokenizer):
    encoded = tokenizer.encode(doc["text"], add_special_tokens=False)
    coverage = bytearray(len(doc["text"]))
    for start, end in encoded.offsets:
        if not 0 <= start <= end <= len(coverage):
            raise ValueError("Invalid tokenizer offsets")
        coverage[start:end] = b"\1" * (end - start)
    gaps = sum(not covered and not char.isspace() for covered, char in zip(coverage, doc["text"]))
    doc["source_tokens"] = len(encoded.ids)
    doc["tokenizer_uncovered_nonwhitespace"] = gaps
    if gaps:
        raise ValueError("Tokenizer normalization leaves uncovered source characters")


def classify(old, new):
    if min(old["source_tokens"], new["source_tokens"]) < 1024:
        return None
    if old["text_sha256"] == new["text_sha256"]:
        return "identical_control"
    if max(old["placeholder_char_fraction"], new["placeholder_char_fraction"]) >= 0.15:
        return "placeholder_risk"
    length = min(old["source_tokens"], new["source_tokens"])
    return (
        "changed_short" if length < 4096 else "changed_medium" if length < 8192 else "changed_long"
    )


def validate_document(doc):
    if digest(doc["text"]) != doc["text_sha256"]:
        raise ValueError("Canonical text hash mismatch")
    if doc["study_split"] != "development" or doc["source_split"] != "dev":
        raise ValueError("Unexpected data split")
    spans = []
    coords = set()
    for unit in doc["sentences"]:
        a, b = unit["start"], unit["end"]
        if not 0 <= a <= b <= len(doc["text"]):
            raise ValueError("Sentence span out of bounds")
        if digest(doc["text"][a:b]) != unit["text_sha256"]:
            raise ValueError("Sentence span does not preserve source text")
        source_doc, version, p, s = sentence_coordinates(unit["source_sentence_id"])
        if (source_doc, str(version)) != (doc["document_id"], doc["version_id"]):
            raise ValueError("Sentence belongs to another document/version")
        if (p, s) in coords or (p, s) != (unit["paragraph_index"], unit["sentence_index"]):
            raise ValueError("Duplicate or inconsistent coordinates")
        coords.add((p, s))
        spans.append((a, b))
    for unit in doc["generated_separators"]:
        a, b = unit["start"], unit["end"]
        if doc["text"][a:b] not in (" ", "\n\n"):
            raise ValueError("Invalid generated separator")
        spans.append((a, b))
    cursor = 0
    for a, b in sorted(spans):
        if a != cursor or b < a:
            raise ValueError("Text has overlapping spans or unaccounted content")
        cursor = b
    if cursor != len(doc["text"]):
        raise ValueError("Text has unaccounted suffix")
    order = [(s["paragraph_index"], s["sentence_index"]) for s in doc["sentences"]]
    if order != sorted(order):
        raise ValueError("Sentence metadata is out of source order")
    expected_paragraphs = []
    for paragraph in sorted({s["paragraph_index"] for s in doc["sentences"]}):
        units = [s for s in doc["sentences"] if s["paragraph_index"] == paragraph]
        expected_paragraphs.append({"start": units[0]["start"], "end": units[-1]["end"]})
    if doc["paragraphs"] != expected_paragraphs:
        raise ValueError("Paragraph spans do not match sentence groups")
    if not doc["license_url"]:
        raise ValueError("Missing source license")


def validate_pack(documents, transitions, config):
    keyed = {(d["document_id"], d["version_id"]): d for d in documents}
    if len(keyed) != len(documents) or len(documents) != 20 or len(transitions) != 10:
        raise ValueError("Incomplete or duplicate pilot records")
    expected_ids = {r["document_id"] for r in config["transitions"]}
    if {d["document_id"] for d in documents} != expected_ids:
        raise ValueError("Unexpected document in pilot")
    for row, planned in zip(transitions, config["transitions"], strict=True):
        if row["document_id"] != planned["document_id"]:
            raise ValueError("Transition order differs from frozen config")
        if row["old_version"] != 1 or row["new_version"] != 2:
            raise ValueError("Nonconsecutive transition")
        old, new = (keyed[(row["document_id"], str(v))] for v in (1, 2))
        for doc in (old, new):
            validate_document(doc)
            if doc["text_sha256"] != planned["expected_canonical_sha256"][doc["version_id"]]:
                raise ValueError("Reconstruction differs from frozen source hash")
        if classify(old, new) != planned["stratum"] or row["stratum"] != planned["stratum"]:
            raise ValueError("Pilot stratum mismatch")
        if row["identical_extracted_text"] != (old["text_sha256"] == new["text_sha256"]):
            raise ValueError("Incorrect extracted-text-change label")
    return {"status": "passed", "documents": 10, "versions": 20, "transitions": 10}


def render_review(documents, transitions, output, curation, questions):
    keyed = {(d["document_id"], d["version_id"]): d for d in documents}
    cards, links = [], []
    decisions = {r["document_id"]: r for r in curation["documents"]}
    labels = {
        "changed_short": "正文变化 · 较短",
        "changed_medium": "正文变化 · 中等长度",
        "changed_long": "正文变化 · 较长",
        "placeholder_risk": "占位符风险",
        "identical_control": "抽取文本相同对照",
    }
    for index, row in enumerate(transitions, 1):
        old, new = (keyed[(row["document_id"], str(v))] for v in (1, 2))
        texts = [[d["text"][s["start"] : s["end"]] for s in d["sentences"]] for d in (old, new)]
        diff = []
        for tag, a, b, c, d in difflib.SequenceMatcher(None, *texts, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            diff.append(
                '<div class="change"><div class="before">'
                + html.escape("\n".join(texts[0][a:b]))
                + '</div><div class="after">'
                + html.escape("\n".join(texts[1][c:d]))
                + "</div></div>"
            )
        identifier = html.escape(row["document_id"])
        decision = decisions[row["document_id"]]
        use_labels = {
            "smoke_candidate": "进入开发试水",
            "stress_only": "仅压力检查",
            "identical_control": "文本相同对照",
            "quarantine": "隔离待修复",
        }
        draft = next((q for q in questions if q["source_document_id"] == row["document_id"]), None)
        question_html = ""
        if draft:
            question_html = (
                "<details><summary>问答草稿 · 待人工审核</summary><p>"
                + html.escape(draft["query_text"])
                + "</p>"
            )
            for version, answer in draft["answers_by_version"].items():
                question_html += f"<p><b>v{version}</b> " + html.escape(answer) + "</p>"
            question_html += (
                "<p>证据见 qrels.draft.jsonl，绑定版本和字符坐标。当前不是金标准。</p></details>"
            )
        links.append(f'<a href="#doc{index}">{index:02d} · {identifier}</a>')
        panes = []
        for doc in (old, new):
            paragraphs = []
            for unit in doc["sentences"]:
                value = html.escape(doc["text"][unit["start"] : unit["end"]])
                sid = html.escape(unit["source_sentence_id"])
                paragraphs.append(
                    f"<p><small>{sid} · [{unit['start']}, {unit['end']})</small>{value}</p>"
                )
            panes.append(
                f"<div><h3>v{doc['version_id']} · {doc['source_tokens']:,} tokens</h3>"
                f'<a target="_blank" rel="noopener" href="{html.escape(doc["source_url"])}">原论文版本 ↗</a>'
                + "".join(paragraphs)
                + "</div>"
            )
        cards.append(
            f'<article id="doc{index}"><div class="eyebrow">{labels[row["stratum"]]}</div>'
            f"<h2>{index:02d} / {identifier}</h2>"
            f"<p>v1 → v2 · 占位符字符占比 {old['placeholder_char_fraction']:.1%} → "
            f"{new['placeholder_char_fraction']:.1%} · 审核状态：待人工复核</p>"
            + f'<p class="note"><b>{use_labels[decision["disposition"]]}</b> · '
            + html.escape(decision["reason"])
            + "</p>"
            + question_html
            + "<details><summary>查看逐句文本差异（阅读辅助，非编辑真值）</summary>"
            + ("".join(diff) or "<p>两版本抽取文本完全相同；不能据此认定原论文没有修改。</p>")
            + '</details><details><summary>打开全文、句子来源和字符坐标</summary><div class="panes">'
            + "".join(panes)
            + "</div></details></article>"
        )
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Dataset Pilot 001</title>
<style>
:root{color-scheme:light}*{box-sizing:border-box}body{margin:0;background:#f5f3ed;color:#23352e;
font:16px/1.65 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:60px 28px}
.eyebrow{font-size:12px;letter-spacing:.12em;color:#607b6a}h1{font-size:44px;line-height:1.2;
letter-spacing:-.04em;max-width:850px}h2{font-size:24px}a{color:#315f50}header{padding-bottom:30px}
.stats{display:flex;gap:12px;flex-wrap:wrap;margin:28px 0}.stats div{background:#e4eadd;
border-radius:8px;padding:16px 28px}.stats b{display:block;font-size:28px}nav{display:flex;
flex-wrap:wrap;gap:8px}nav a{background:white;padding:6px 12px;border:1px solid #ddd;text-decoration:none}
article{margin:24px 0;padding:28px;background:#fffefa;border:1px solid #d9dfd3;border-radius:12px}
details{margin:14px 0;border-top:1px solid #e4e7dd;padding-top:12px}summary{cursor:pointer;font-weight:600}
.panes,.change{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panes{margin-top:16px}
.panes>div{max-height:600px;overflow:auto;border:1px solid #ddd;padding:16px;overflow-wrap:anywhere}
small{display:block;color:#687b73;font-size:11px;margin-bottom:6px}.change{font:13px/1.6 ui-monospace,
monospace;margin:12px 0;white-space:pre-wrap;overflow-wrap:anywhere}.before{background:#fff0e8;
padding:12px}.after{background:#edf4e7;padding:12px}.note{border-left:3px solid #b98d55;padding:4px 16px}
@media(max-width:700px){h1{font-size:32px}.panes,.change{grid-template-columns:1fr}main{padding:30px 16px}}
</style><main><header><div class="eyebrow">RAG CHUNK EVOLUTION / DATASET PILOT 001</div>
<h1>先确认数据可靠，<br>再开始比较方法。</h1>
<p>10 篇开发文档的真实修订试水包。保留来源、版本、正文坐标和风险样本，可逐条检查。</p>
<div class="stats"><div><b>10</b>独立文档</div><div><b>20</b>版本</div>
<div><b>5</b>正文试水</div><div><b>3</b>隔离样本</div><div><b>0</b>已完成人工审核</div></div>
<p class="note">这批只用于开发。公式与引用可能被占位符替代；文本一致不代表原论文一致。
本页不展示方法排名，也不把机器核验计作人工审核。请在 review_tasks.csv 记录审核结果。</p></header>"""
    (output / "review.html").write_text(
        page + "<nav>" + "".join(links) + "</nav>" + "".join(cards) + "</main></html>"
    )


def build(root, config_path, output):
    from pilot_annotations import materialize
    from tokenizers import Tokenizer

    config = load_config(config_path)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "dataset_pilot_manifest_v1", "status": "building"}
    try:
        release = read_json(verified_asset(root, config["dataset"]))
        tokenizer = Tokenizer.from_file(str(verified_asset(root, config["tokenizer"])))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        candidates, selected_docs = {s: [] for s in STRATA}, {}
        for doc_id, record in sorted(release.items()):
            old, new = (reconstruct(doc_id, v, record) for v in (1, 2))
            for doc in (old, new):
                measure_tokens(doc, tokenizer)
            stratum = classify(old, new)
            if stratum:
                candidates[stratum].append(doc_id)
            if doc_id in {r["document_id"] for r in config["transitions"]}:
                selected_docs[doc_id] = (old, new)
        expected = []

        def rank(doc_id):
            return digest(config["selection"]["seed"] + ":" + doc_id)

        for stratum in STRATA:
            expected.extend(
                (doc_id, stratum) for doc_id in sorted(candidates[stratum], key=rank)[:2]
            )
        if expected != [(r["document_id"], r["stratum"]) for r in config["transitions"]]:
            raise ValueError("Frozen sample does not match deterministic selection")
        documents, transitions = [], []
        for planned in config["transitions"]:
            old, new = selected_docs[planned["document_id"]]
            if release[planned["document_id"]]["arxiv_link"] != planned["source_url"]:
                raise ValueError("Source URL differs from frozen config")
            documents.extend((old, new))
            transitions.append(
                {
                    "schema": "revision_pair_v1",
                    "document_id": planned["document_id"],
                    "old_version": 1,
                    "new_version": 2,
                    "study_split": "development",
                    "stratum": planned["stratum"],
                    "identical_extracted_text": old["text_sha256"] == new["text_sha256"],
                    "source_pdf_review": "pending",
                    "human_review": "pending",
                }
            )
        validation = validate_pack(documents, transitions, config)
        curation = read_json(verified_asset(root, config["curation"]))
        seeds = read_json(verified_asset(root, config["question_seeds"]))
        roles, questions, qrels = materialize(documents, curation, seeds)
        write_jsonl(output / "documents.jsonl", documents)
        write_jsonl(output / "transitions.jsonl", transitions)
        write_json(output / "curation.json", curation)
        write_jsonl(
            output / "smoke_documents.jsonl",
            [d for d in documents if roles[d["document_id"]] == "smoke_candidate"],
        )
        write_jsonl(
            output / "smoke_transitions.jsonl",
            [r for r in transitions if roles[r["document_id"]] == "smoke_candidate"],
        )
        write_jsonl(output / "questions.jsonl", questions)
        write_jsonl(output / "qrels.draft.jsonl", qrels)
        write_json(
            output / "split_registry.json",
            {
                "schema": "study_split_registry_v1",
                "source_sha256": DEV_SHA,
                "assignments": {doc_id: "development" for doc_id in sorted(release)},
                "train_test": "not opened by this pilot",
            },
        )
        with (output / "review_tasks.csv").open("w", newline="") as handle:
            fields = [
                "document_id",
                "old_version",
                "new_version",
                "stratum",
                "reviewer_1",
                "reviewer_1_status",
                "reviewer_2",
                "reviewer_2_status",
                "source_order",
                "missing_content",
                "formula_loss",
                "decision",
                "notes",
            ]
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in transitions:
                writer.writerow(
                    {
                        **{k: row[k] for k in fields if k in row},
                        "reviewer_1_status": "pending",
                        "reviewer_2_status": "pending",
                        "decision": "candidate_not_approved",
                    }
                )
        summary = {
            "schema": "dataset_pilot_summary_v1",
            **validation,
            "source_split": "dev",
            "study_split": "development",
            "source_documents_reserved_as_development": len(release),
            "strata": dict(Counter(r["stratum"] for r in transitions)),
            "source_tokens": {
                d["document_id"] + "_v" + d["version_id"]: d["source_tokens"] for d in documents
            },
            "candidate_pool_counts": {s: len(v) for s, v in candidates.items()},
            "agent_source_review": "separate record; not completed by builder",
            "human_approved_documents": 0,
            "quality_qrels_human_approved": 0,
            "draft_queries": len(questions),
            "draft_version_evidence_records": len(qrels),
            "dispositions": dict(Counter(roles.values())),
            "model_calls": 0,
            "qualification": "ingestion_contract_passed; source/human review required",
        }
        write_json(output / "summary.json", summary)
        render_review(documents, transitions, output, curation, questions)
        manifest.update(
            status="success",
            config_sha256=digest(config_path.read_bytes()),
            config=config,
            implementation_sha256=digest(Path(__file__).read_bytes()),
            annotation_script_sha256=digest((root / "scripts/pilot_annotations.py").read_bytes()),
            dependency_lock_sha256=digest((root / "uv.lock").read_bytes()),
            git_sha=subprocess.check_output(
                ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
            ).strip(),
            git_dirty=bool(
                subprocess.check_output(
                    ["git", "-C", str(root), "status", "--porcelain"], text=True
                ).strip()
            ),
        )
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["outputs"] = {
            p.name: digest(p.read_bytes())
            for p in sorted(output.iterdir())
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "build", "validate"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--config", type=Path, default=Path("configs/dataset_pilot_001.json"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = load_config(args.config)
    if args.action == "fetch":
        for asset in (config["dataset"], config["tokenizer"]):
            fetch_asset(args.root, asset)
        print("Pinned development assets verified")
    elif args.output is None:
        parser.error("--output is required for build/validate")
    elif args.action == "build":
        print(json.dumps(build(args.root, args.config, args.output), indent=2))
    else:
        from pilot_annotations import materialize

        docs = [
            json.loads(line) for line in (args.output / "documents.jsonl").read_text().splitlines()
        ]
        pairs = [
            json.loads(line)
            for line in (args.output / "transitions.jsonl").read_text().splitlines()
        ]
        manifest = read_json(args.output / "manifest.json")
        if manifest["status"] != "success" or manifest["config_sha256"] != digest(
            args.config.read_bytes()
        ):
            raise ValueError("Manifest status or configuration mismatch")
        for name, expected in manifest["outputs"].items():
            if digest((args.output / name).read_bytes()) != expected:
                raise ValueError(f"Output file hash mismatch: {name}")
        curation = read_json(verified_asset(args.root, config["curation"]))
        seeds = read_json(verified_asset(args.root, config["question_seeds"]))
        roles, expected_questions, expected_qrels = materialize(docs, curation, seeds)

        def lines(name):
            return [json.loads(line) for line in (args.output / name).read_text().splitlines()]

        if (
            lines("qrels.draft.jsonl") != expected_qrels
            or lines("questions.jsonl") != expected_questions
        ):
            raise ValueError("Draft evidence differs from validated version-bound seeds")
        if lines("smoke_documents.jsonl") != [
            d for d in docs if roles[d["document_id"]] == "smoke_candidate"
        ]:
            raise ValueError("Smoke documents contain an incorrect disposition")
        print(json.dumps(validate_pack(docs, pairs, config)))


if __name__ == "__main__":
    main()
