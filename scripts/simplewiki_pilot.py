"""Build an immutable readability pilot from pinned, adjacent Simple English Wiki revisions.

HTML snapshots are local inputs, not live DOM. No method outputs or alignment labels
are used to select samples. Display diffs are never promoted to alignment gold.
"""

import argparse
import difflib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from chunking_pilot import TokenMeter, git_state
from dataset_pilot import digest, read_json, write_json
from review_workbench import offset_audit
from tokenizers import Tokenizer

VOID = {
    "br",
    "img",
    "hr",
    "meta",
    "link",
    "input",
    "wbr",
    "source",
    "area",
    "base",
    "embed",
    "param",
    "track",
    "col",
}
BLOCKS = {"p", "h2", "h3", "h4", "li"}
SKIP = {"table", "figure", "sup", "script", "style", "nav"}
SKIP_CLASSES = {
    "mw-editsection",
    "reflist",
    "navbox",
    "metadata",
    "thumb",
    "toc",
    "sistersitebox",
    "mw-references-wrap",
}
END_SECTIONS = {
    "references",
    "other websites",
    "related pages",
    "external links",
    "external link",
    "sources",
    "further reading",
    "notes",
    "photos",
    "gallery",
}


WIKI_END_SECTIONS = END_SECTIONS | {
    "see also",
    "citations",
    "works cited",
    "bibliography",
    "notes and references",
    "參考資料",
    "参考资料",
    "參考文獻",
    "参考文献",
    "參見",
    "参见",
    "相關條目",
    "相关条目",
    "外部連結",
    "外部链接",
    "註釋",
    "注释",
    "注釋",
    "備註",
    "备注",
    "參考",
    "参考",
    "參考來源",
    "参考来源",
    "來源",
    "来源",
    "注解及資料來源",
    "注解及资料来源",
    "註解及資料來源",
    "註解及资料来源",
    "延伸閱讀",
    "延伸阅读",
    "書籍",
    "书籍",
    "圖集",
    "图集",
}


class ProseParser(HTMLParser):
    """Ordered visible prose; no figure/table/reference or navigation content."""

    def __init__(self, end_sections=END_SECTIONS):
        super().__init__(convert_charrefs=True)
        self.end_sections = end_sections
        self.stack = []
        self.blocks = []
        self.buffer = None
        self.block_tag = None
        self.block_depth = None
        self.stop = False
        self.saw_root = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = set(attr.get("class", "").split())
        root = "mw-parser-output" in classes or bool(self.stack and self.stack[-1][2])
        self.saw_root |= "mw-parser-output" in classes
        file_node = "mw:File" in attr.get("typeof", "")
        broken_template_link = (
            tag == "a"
            and "new" in classes
            and attr.get("title", "").lower().startswith("template:")
        )
        citation_error = bool(classes & {"cs1-visible-error", "citation-comment"})
        skip = (
            bool(self.stack and self.stack[-1][1])
            or tag in SKIP
            or bool(classes & SKIP_CLASSES)
            or file_node
            or broken_template_link
            or citation_error
        )
        if tag not in VOID:
            self.stack.append((tag, skip, root))
        if not skip and root and tag in BLOCKS and self.buffer is None and not self.stop:
            self.buffer, self.block_tag, self.block_depth = [], tag, len(self.stack)
        if tag == "br" and self.buffer is not None and not skip:
            self.buffer.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.buffer is not None and self.stack and not self.stack[-1][1]:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if (
            self.buffer is not None
            and tag == self.block_tag
            and len(self.stack) == self.block_depth
        ):
            text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
            if tag.startswith("h") and text.casefold() in self.end_sections:
                self.stop = True
            elif text and not self.stop:
                self.blocks.append((tag, text))
            self.buffer = self.block_tag = self.block_depth = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def canonical(html, end_sections=END_SECTIONS):
    parser = ProseParser(end_sections)
    parser.feed(html)
    parser.close()
    if not parser.saw_root or not parser.blocks or parser.buffer is not None:
        raise ValueError("Incomplete or unrecognized article HTML")
    return "\n\n".join(text for _, text in parser.blocks), parser.blocks


def change_groups(old, new, context=180, cjk=False):
    # Word/space tokens produce readable edits while offsets remain Python code points.
    def tokens(text):
        pattern = (
            r"[\u3400-\u9fff\U00020000-\U0003134f]|[^\W\u3400-\u9fff\U00020000-\U0003134f]+|\s+|[^\w\s]"
            if cjk
            else r"\w+|\s+|[^\w\s]"
        )
        matches = list(re.finditer(pattern, text))
        return [m.group() for m in matches], [m.start() for m in matches] + [len(text)]

    a, ap = tokens(old)
    b, bp = tokens(new)
    changes = [
        {
            "kind": tag,
            "old_start": ap[i],
            "old_end": ap[j],
            "new_start": bp[k],
            "new_end": bp[end_b],
        }
        for tag, i, j, k, end_b in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
        if tag != "equal"
    ]
    groups = []
    for c in changes:
        start_a, start_b = max(0, c["old_start"] - context), max(0, c["new_start"] - context)
        end_a, end_b = min(len(old), c["old_end"] + context), min(len(new), c["new_end"] + context)
        if groups and start_a <= groups[-1]["old_end"] and start_b <= groups[-1]["new_end"]:
            groups[-1]["old_end"], groups[-1]["new_end"] = end_a, end_b
            groups[-1]["changes"].append(c)
        else:
            groups.append(
                {
                    "old_start": start_a,
                    "old_end": end_a,
                    "new_start": start_b,
                    "new_end": end_b,
                    "changes": [c],
                }
            )
    return groups


def evidence_span(text, anchor, end_anchor=None):
    if text.count(anchor) != 1:
        raise ValueError("Evidence anchor must occur exactly once in this version")
    at = text.index(anchor)
    if end_anchor is not None:
        if text.count(end_anchor) != 1:
            raise ValueError("Evidence end anchor must occur exactly once in this version")
        end = text.index(end_anchor) + len(end_anchor)
        if end < at + len(anchor):
            raise ValueError("Evidence end precedes its start")
        return {"start": at, "end": end}
    # Keep a complete paragraph so evidence does not lose its subject or qualifiers.
    return {
        "start": text.rfind("\n\n", 0, at) + 2 if "\n\n" in text[:at] else 0,
        "end": text.find("\n\n", at) if "\n\n" in text[at:] else len(text),
    }


def build(root, config_path, output):
    root, config_path, output = Path(root), Path(config_path), Path(output)
    config = read_json(config_path)
    multilingual = "collections" in config
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "wikipedia_readability_build_v1"
        if multilingual
        else "simplewiki_readability_build_v1",
        "status": "running",
        "protocol_version": config.get("protocol_version", "v0.4"),
        "metric_version": "v0.2",
        "human_reviews_generated": 0,
        "methods_run": [],
    }
    try:
        if multilingual and not (root / "docs/research_protocol.md").read_text().startswith(
            f"# 实验协议 {config['protocol_version']}\n"
        ):
            raise ValueError("Protocol snapshot version does not match the selected configuration")
        for name, sha in config["input_sha256"].items():
            if digest((root / name).read_bytes()) != sha:
                raise ValueError(f"Input snapshot hash mismatch: {name}")
        tokenizer = root / config["tokenizer"]["path"]
        if digest(tokenizer.read_bytes()) != config["tokenizer"]["sha256"]:
            raise ValueError("Tokenizer hash mismatch")
        meter = TokenMeter(Tokenizer.from_file(str(tokenizer)))
        collections = config.get("collections") or {
            "simplewiki": {
                "revisions_file": config["revisions_file"],
                "raw_dir": config["raw_dir"],
                "language": "en",
                "site_name": "Simple English Wikipedia",
                "hostname": "simple.wikipedia.org",
            }
        }
        versions = {}
        for wiki, collection in collections.items():
            if collection["revisions_file"] not in config["input_sha256"]:
                raise ValueError("Revision metadata must have a pinned input hash")
            pages = read_json(root / collection["revisions_file"])["query"]["pages"]
            for page in pages:
                for revision in page["revisions"]:
                    versions[wiki, revision["revid"]] = page, revision
        if (
            not config.get("require_formal_attribution", True)
            and config.get("cohort") != "development_readability_only"
        ):
            raise ValueError(
                "Unsupported offsets are permitted only in an explicit readability pilot"
            )
        records, tasks, summaries = [], [], []
        for sample in config["samples"]:
            wiki = sample.get("wiki", "simplewiki")
            collection = collections[wiki]
            did = f"{wiki}-{sample['page_id']}"
            if any(r["document_id"] == did for r in records):
                raise ValueError("Only one pair per document in this review packet")
            old_id, new_id = sample["old_revision"], sample["new_revision"]
            if versions[wiki, new_id][1]["parentid"] != old_id:
                raise ValueError("Selected revisions must be truly adjacent")
            pair = []
            for label, rid in enumerate((old_id, new_id), 1):
                page, revision = versions[wiki, rid]
                if page["pageid"] != sample["page_id"] or page["title"] != sample["title"]:
                    raise ValueError("Revision belongs to another document")
                parsed_path = f"{collection['raw_dir']}/{rid}-parse.json"
                if parsed_path not in config["input_sha256"]:
                    raise ValueError("HTML snapshot must have a pinned input hash")
                parsed = read_json(root / parsed_path)["parse"]
                if parsed["revid"] != rid:
                    raise ValueError("HTML snapshot is from a different revision")
                if multilingual and parsed.get("pageid") != sample["page_id"]:
                    raise ValueError("HTML snapshot belongs to another document")
                text, blocks = canonical(
                    parsed["text"], WIKI_END_SECTIONS if multilingual else END_SECTIONS
                )
                doc = {
                    "document_id": did,
                    "version_id": str(label),
                    "text": text,
                    "text_sha256": digest(text),
                }
                audit = offset_audit(doc, meter)
                if audit["source_tokens"] < config["min_source_tokens"]:
                    raise ValueError("Article too short for multiple chunks")
                if not audit["formal_attribution_available"] and config.get(
                    "require_formal_attribution", True
                ):
                    raise ValueError(
                        "Source offsets are not supported; preserve NA before adding this sample"
                    )
                source_file = f"sources/{did}-{rid}.txt"
                target = output / source_file
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
                answer = {**sample, **sample.get("version_answers", {}).get(str(label), {})}
                ev = evidence_span(
                    text, answer["evidence_anchor"], answer.get("evidence_end_anchor")
                )
                r = {
                    **doc,
                    "id": f"{did}:v{label}",
                    "canonical_sha256": digest(text),
                    "source_type": "text",
                    "source_file": source_file,
                    "source_url": f"https://{collection['hostname']}/w/index.php?oldid={rid}",
                    "source_sha256": digest(revision["slots"]["main"]["content"]),
                    "source_revision_id": rid,
                    "source_timestamp": revision["timestamp"],
                    "source_parent_id": revision["parentid"],
                    "html_snapshot_sha256": config["input_sha256"][parsed_path],
                    "version_label": revision["timestamp"][:10],
                    "counterpart_id": f"{did}:v{3 - label}",
                    "pdf_sha256": None,
                    "pdf_file": "",
                    "page_images": [],
                    "evidence_pages": [],
                    "segments": [],
                    "topic": sample["topic"],
                    "query_id": f"{did}:q1",
                    "query_text": sample["query_text"],
                    "question_zh": sample["question_zh"],
                    "answer_draft": answer["answer_draft"],
                    "answer_zh": answer["answer_zh"],
                    "reading_hint": sample["reading_hint"],
                    "evidence": ev,
                    "annotation_provenance": "agent_draft_not_human_gold",
                    "offset_audit": audit,
                    "canonical_block_count": len(blocks),
                    "license": config["license"],
                }
                if multilingual:
                    r.update(
                        wiki=wiki,
                        language=collection["language"],
                        site_name=collection["site_name"],
                        language_variant=collection.get("variant"),
                        topic_group=sample["topic_group"],
                        edit_description=sample["edit_description"],
                        edit_tags=sample["edit_tags"],
                        metric_readiness="offset_check_passed_only"
                        if audit["formal_attribution_available"]
                        else "attribution_NA",
                        answer_relation=sample["answer_relation"],
                    )
                pair.append(r)
            groups = change_groups(pair[0]["text"], pair[1]["text"], cjk=multilingual)
            if not groups:
                raise ValueError("This readability pilot requires visible prose changes")
            pair[1]["change_groups"] = groups
            records.extend(pair)
            tasks.append(
                {"id": f"{did}:v2:revision", "record_id": pair[1]["id"], "kind": "revision"}
            )
            tasks.extend(
                {"id": f"{r['id']}:evidence", "record_id": r["id"], "kind": "evidence"}
                for r in pair
            )
            summaries.append(
                {
                    "document_id": did,
                    **(
                        {
                            "language": collection["language"],
                            "wiki": wiki,
                            "edit_tags": sample["edit_tags"],
                            "answer_relation": sample["answer_relation"],
                        }
                        if multilingual
                        else {}
                    ),
                    "topic": sample["topic"],
                    "revision_ids": [old_id, new_id],
                    "adjacent": True,
                    "source_tokens": [r["offset_audit"]["source_tokens"] for r in pair],
                    "canonical_sha256": [r["canonical_sha256"] for r in pair],
                    "change_groups": len(groups),
                    "offset_audits": [r["offset_audit"] for r in pair],
                }
            )
        packet = {
            "schema": "human_review_packet_v2",
            "packet_name": config.get("packet_name", "日常百科试审 001"),
            "document_order": [
                f"{s.get('wiki', 'simplewiki')}-{s['page_id']}" for s in config["samples"]
            ],
            "records": records,
            "tasks": tasks,
            "scope": "development_readability_and_draft_evidence_not_G2",
            "translation_provenance": "agent_reading_aid",
            "human_reviewers_at_build": 0,
        }
        packet["packet_id"] = digest(json.dumps(packet, ensure_ascii=False, sort_keys=True))
        write_json(output / "packet.json", packet)
        summary = {
            "packet_id": packet["packet_id"],
            "documents": len(summaries),
            "versions": len(records),
            "tasks": len(tasks),
            "samples": summaries,
            "human_reviews_at_build": 0,
            "formal_comparison_eligible": False,
        }
        write_json(output / "summary.json", summary)
        manifest.update(
            status="success",
            packet_id=packet["packet_id"],
            config_sha256=digest(config_path.read_bytes()),
            input_sha256=config["input_sha256"],
            **git_state(root),
        )
        manifest["code_sha256"] = {
            p: digest((root / p).read_bytes())
            for p in (
                "scripts/simplewiki_pilot.py",
                "scripts/review_workbench.py",
                "scripts/core_metrics.py",
                "scripts/chunking_pilot.py",
                "scripts/dataset_pilot.py",
            )
        }
        for name in ("research_protocol", "metric_definitions"):
            source = root / "docs" / f"{name}.md"
            (output / f"{name}.md").write_bytes(source.read_bytes())
        return summary
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            str(p.relative_to(output)): digest(p.read_bytes())
            for p in sorted(output.rglob("*"))
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=Path("configs/simplewiki_pilot_001.json"))
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = build(Path(__file__).resolve().parents[1], args.config, args.output)
    print(json.dumps({k: result[k] for k in ("documents", "versions", "tasks", "packet_id")}))


if __name__ == "__main__":
    main()
