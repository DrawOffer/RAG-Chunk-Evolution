"""Reproduce a bounded revision case; keep source text and PDF previews in ignored runs.

Natural revisions, controlled replacements and a no-edit control are separate cohorts.
Exact substring witnesses do not depend on the diagnostic alignment. No models are run.
"""

import argparse
import difflib
import html
import importlib.metadata
import json
import os
import platform
import subprocess
from pathlib import Path

from chunking_pilot import chunk_text, compare_payloads, git_state, load_inputs
from dataset_pilot import digest, read_json, write_json
from pilot_sources import normalized_words
from update_amplification_pilot import SMALL_DIFF_LIMIT, diagnose, equal_intervals


def line_offsets(lines):
    result = [0]
    for line in lines:
        result.append(result[-1] + len(line))
    return result


def alignment_inventory(old, new):
    """Expose both coordinates of the existing small-region diagnostic, with checks.

    This case uses no large-region fallback. Refuse large regions instead of silently
    changing the alignment policy. Groups/edits are algorithm outputs, not author actions.
    """
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    ao, bo = line_offsets(old_lines), line_offsets(new_lines)
    groups, pairs = [], []
    for tag, old_i, old_j, new_i, new_j in difflib.SequenceMatcher(
        None, old_lines, new_lines, autojunk=False
    ).get_opcodes():
        a, b, c, d = ao[old_i], ao[old_j], bo[new_i], bo[new_j]
        if tag == "equal":
            pairs.append([a, b, c, d])
            continue
        if b - a + d - c > SMALL_DIFF_LIMIT:
            raise ValueError("Case exceeds audited small-region inventory scope")
        edits = []
        for t, x, y, u, v in difflib.SequenceMatcher(
            None, old[a:b], new[c:d], autojunk=False
        ).get_opcodes():
            if t == "equal":
                pairs.append([a + x, a + y, c + u, c + v])
            else:
                edits.append({"tag": t, "old_span": [a + x, a + y], "new_span": [c + u, c + v]})
        groups.append(
            {"id": len(groups) + 1, "old_span": [a, b], "new_span": [c, d], "edits": edits}
        )
    old_end = new_end = 0
    for a, b, c, d in pairs:
        assert a >= old_end and c >= new_end and old[a:b] == new[c:d]
        old_end, new_end = b, d
    matched = sum(b - a for a, b, c, d in pairs)
    _, reference_matched = equal_intervals(old, new)
    assert matched == reference_matched
    assert matched + sum(
        e["old_span"][1] - e["old_span"][0] for g in groups for e in g["edits"]
    ) == len(old)
    assert matched + sum(
        e["new_span"][1] - e["new_span"][0] for g in groups for e in g["edits"]
    ) == len(new)
    return groups, pairs


def occurrences(text, needle):
    if not needle:
        return []
    found, start = [], 0
    while (position := text.find(needle, start)) >= 0:
        found.append([position, position + len(needle)])
        start = position + 1
    return found


def unchanged_miss_witnesses(old, old_chunks, new_chunks):
    """Find whole new miss payloads literally in old text, independently of alignment."""
    result = []
    for chunk in new_chunks:
        if chunk["reuse_status"] != "cache_miss":
            continue
        matches = occurrences(old, chunk["payload"])
        if not matches:
            continue
        parts = []
        for a, b in matches:
            old_parts = []
            for prior in old_chunks:
                x, y = prior["source_spans"][0]
                start, end = max(a, x), min(b, y)
                if start < end:
                    old_parts.append(
                        {
                            "old_chunk_number": prior["index"] + 1,
                            "old_span": [start, end],
                            "chars": end - start,
                        }
                    )
            assert sum(p["chars"] for p in old_parts) == b - a
            assert (
                "".join(old[p["old_span"][0] : p["old_span"][1]] for p in old_parts)
                == chunk["payload"]
            )
            parts.append(old_parts)
        result.append(
            {
                "new_chunk_number": chunk["index"] + 1,
                "new_span": chunk["source_spans"][0],
                "chars": len(chunk["payload"]),
                "payload_sha256": digest(chunk["payload"]),
                "old_occurrences": matches,
                "occurrence_count": len(matches),
                "old_chunk_intersections": parts,
            }
        )
    return result


def replace_span(old, new, spec):
    a, b = spec["old_span"]
    c, d = spec["new_span"]
    if not (0 <= a <= b <= len(old) and 0 <= c <= d <= len(new)):
        raise ValueError("Replacement outside source")
    return old[:a] + new[c:d] + old[b:]


def probe(text, pages):
    words = normalized_words(text)
    needle = " " + " ".join(words) + " "
    hits = [
        i + 1
        for i, page in enumerate(pages)
        if words and needle in " " + " ".join(normalized_words(page)) + " "
    ]
    return {
        "normalized_probe_sha256": digest(needle),
        "word_count": len(words),
        "matched_pages": hits,
        "matched": bool(hits),
    }


def source_checks(old, new, pdf_pages, config):
    spans = config["source_spans"]
    abstract = {}
    for side, text, version in [("old", old, "1"), ("new", new, "2")]:
        a, b = spans["abstract_sentence"][side]
        abstract[side] = probe(" ".join(text[a:b].split()[:12]), pdf_pages[version])
    a, b = spans["omitted_acronym"]["old"]
    acronym = old[a:b]
    acronym_check = {
        "old_span": [a, b],
        "new_anchor": spans["omitted_acronym"]["new_anchor"],
        "old_canonical_occurrences": len(occurrences(old, acronym)),
        "new_canonical_occurrences": len(occurrences(new, acronym)),
        "old_pdf": probe(acronym, pdf_pages["1"]),
        "new_pdf": probe(acronym, pdf_pages["2"]),
        "interpretation": "agent_reviewed_extraction_difference_not_author_deletion",
    }
    a, b = spans["late_insert"]["new"]
    late = {side: probe(new[a:b], pdf_pages[v]) for side, v in [("old", "1"), ("new", "2")]}
    # Probes spanning the stripped section number may fail. Preserve failures as diagnostics.
    suffix_probes = {}
    for version, text in [("1", old), ("2", new)]:
        words = normalized_words(text[-2456:])
        suffix_probes[version] = [
            {"start_word": start, **probe(" ".join(words[start : start + 12]), pdf_pages[version])}
            for start in [0, len(words) // 2, len(words) - 12]
        ]
    return {
        "abstract_anchors": abstract,
        "omitted_acronym": acronym_check,
        "late_insert": late,
        "suffix_probes": suffix_probes,
    }


def marked_group(text, start, end, edits, side):
    parts, cursor = [], start
    for edit in edits:
        a, b = edit[side + "_span"]
        parts.append(html.escape(text[cursor:a]))
        tag = "del" if side == "old" else "ins"
        content = html.escape(text[a:b]) if a < b else "∅"
        parts.append(f"<{tag}>{content}</{tag}>")
        cursor = b
    parts.append(html.escape(text[cursor:end]))
    return "".join(parts)


def render_review(summary, groups, chunks, old, new):
    e = html.escape
    parts = [
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>1309.7626：小修改为何牵连重算</title><style>
body{font:16px/1.7 system-ui,sans-serif;color:#24313a;background:#f5f5f0;margin:0}
main{max-width:1140px;margin:auto;padding:36px 24px}h1{font-size:30px}h2{margin-top:40px}
a{color:#185f69}table{border-collapse:collapse;width:100%;background:white}
th,td{text-align:left;border-bottom:1px solid #d8dedc;padding:9px 12px;vertical-align:top}
th{background:#e8eeeb}details{background:white;border:1px solid #d8dedc;padding:12px;margin:12px 0}
summary{cursor:pointer;font-weight:650}.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.text{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.8 ui-monospace,monospace}
del{background:#ffe3df;text-decoration:none}ins{background:#dceee0;text-decoration:none}
.note{padding:16px;background:#fff2db;border-left:4px solid #bd8a37}
.proof{padding:18px;background:#e4efea}code{overflow-wrap:anywhere}img{width:100%;height:auto}
@media(max-width:760px){.cols{grid-template-columns:1fr}main{padding:20px 12px}table{font-size:13px}}
</style><main><p>开发案例 · 代理核查 · 尚非双人人工审核</p>
<h1>文字没变，为什么还要重新计算？</h1>
<p>本例是论文 1309.7626 的 v1 → v2。固定切块的 24 个新版块都不能完整复用旧块；
其中 8 个块的全文能在旧版直接找到，原因在于旧版将相同文字切在了不同位置。</p>
<p class="note">0.69% 是抽取正文的自动字符诊断，不是经过人工确认的全文修改比例。
本例有多处修改，也发现了引用处理造成的文字遗漏。没有实际运行向量或检索。</p>
<p><a href="#proof">先看一个确定的例子</a> · <a href="#controls">只改一处的对照</a> ·
<a href="#pdf">原 PDF 核查</a> · <a href="#edits">全部变化区域</a></p>"""
    ]
    parts.append('<h2 id="proof">相同文字被切在不同位置</h2>')
    fixed = summary["natural"]["fixed"]
    witnesses = fixed["exact_unchanged_miss_witnesses"]
    parts.append(
        "<table><tr><th>新版块号</th><th>新版字符区间</th><th>旧版相同文字区间</th>"
        "<th>旧版涉及块号</th><th>相同字符数</th></tr>"
    )
    for row in witnesses:
        old_parts = row["old_chunk_intersections"][0]
        numbers = ", ".join(str(p["old_chunk_number"]) for p in old_parts)
        parts.append(
            f"<tr><td>{row['new_chunk_number']}</td><td>{row['new_span']}</td>"
            f"<td>{row['old_occurrences']}</td><td>{numbers}</td><td>{row['chars']}</td></tr>"
        )
    parts.append(
        "</table><p>块号从 1 开始；字符区间从 0 开始，含左端、不含右端。"
        "逐字查找独立于自动对齐；多处匹配会全部保留。</p>"
    )
    example = next(row for row in witnesses if row["new_chunk_number"] == 22)
    parts.append(
        '<div class="proof"><b>看第 22 块：</b>新版把 2,555 个字符放在同一块里；'
        "旧版把相同文字分在第 21、22 块里（641 + 1,914 个字符）。"
        "文字完整相同，但找不到一个完整相同的旧块。</div>"
    )
    old_parts = example["old_chunk_intersections"][0]
    text = chunks["fixed"]["new"][21]["payload"]
    cuts = [p["chars"] for p in old_parts]
    parts.append(
        '<details><summary>展开第 22 块的原文与旧切点</summary><div class="cols">'
        '<div><b>旧版：内部有切点</b><div class="text">'
    )
    cursor = 0
    for part, length in zip(old_parts, cuts):
        parts.append(
            f"<p>旧块 {part['old_chunk_number']}</p>{e(text[cursor : cursor + length])}<hr>"
        )
        cursor += length
    parts.append(
        f'</div></div><div><b>新版：一个完整块</b><div class="text">{e(text)}</div>'
        "</div></div></details>"
    )
    parts.append(
        '<h2 id="controls">只改一处，会发生什么？</h2><p>下面是人为构造的机制对照：'
        "把真实摘要中的指定修改放入旧版，其余文字逐字保持旧版。它们不是额外的自然版本。</p>"
        "<table><tr><th>输入</th><th>固定切块可复用</th><th>递归切块可复用</th></tr>"
    )
    for row in summary["controls"]:
        cells = [
            f"{row['methods'][m]['reusable_new_occurrences']} / {row['methods'][m]['new_chunks']}"
            for m in ["fixed", "recursive"]
        ]
        parts.append(f"<tr><td>{e(row['label'])}</td><td>{cells[0]}</td><td>{cells[1]}</td></tr>")
    parts.append(
        "</table><p>这说明当前固定切块实现能将前部修改传播到后续切点；"
        "尚不能给方法排名，也没有测试搜索质量。</p>"
    )
    parts.append('<h2 id="pdf">原 PDF 中核对了什么？</h2>')
    for note in summary["recorded_agent_review"]["observations"]:
        parts.append(f"<p>{e(note)}</p>")
    parts.append(
        '<p class="note">第 24 块的首个文字探针跨越结论标题，因 PDF 中有章节编号而未匹配；'
        "两版的中部与尾部探针匹配第 14 页。保留 2 次失败，不将局部探针当作全文完整证明。</p>"
    )
    for page in [1, 12, 14]:
        parts.append(f'<details><summary>查看两版原 PDF 第 {page} 页</summary><div class="cols">')
        for version in [1, 2]:
            parts.append(
                f'<div><b>v{version}</b><img loading="lazy" '
                f'src="v{version}-page-{page:02}.png" alt="v{version} 第 {page} 页"></div>'
            )
        parts.append("</div></details>")
    parts.append(
        '<h2 id="edits">26 组变化区域</h2><p>红色为旧侧差异，绿色为新侧差异。'
        "细碎字符匹配只用于定位；这些分组不是作者修改次数，也不证明语义是否保持。</p>"
    )
    for group in groups:
        parts.append(
            f"<details><summary>变化组 {group['id']} · 旧 {group['old_span']} → "
            f'新 {group["new_span"]}</summary><div class="cols">'
        )
        for side, text in [("old", old), ("new", new)]:
            a, b = group[side + "_span"]
            parts.append(
                f'<div><b>{"旧版" if side == "old" else "新版"}</b><div class="text">'
                f"{marked_group(text, a, b, group['edits'], side)}</div></div>"
            )
        parts.append("</div></details>")
    parts.append(
        '<p>复现信息：<a href="summary.json">汇总</a> · '
        '<a href="manifest.json">运行身份与文件校验</a>。原文、PDF 页面与此网页仅保存在本地。</p>'
        "</main></html>"
    )
    return "".join(parts)


def build(root, pack, config_path, output):
    # Source-bearing artifacts must remain under the repository's ignored run directory.
    if not output.resolve().is_relative_to((root / "runs").resolve()):
        raise ValueError("Source-bearing case artifacts must stay under runs/")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "revision_case_manifest_v1",
        "status": "running",
        "protocol_version": "v0.2",
        "metric_version": "v0.2 (not implemented here)",
        "measurement": "development_character_diagnostic_and_exact_substring_witnesses",
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "tokenizers_version": importlib.metadata.version("tokenizers"),
        "execution": "tokenization_and_pdf_extraction_only_no_models_or_index",
        "seed": None,
        "seed_na_reason": "deterministic_methods_and_controls",
        "config_sha256": digest(config_path.read_bytes()),
        "dependency_lock_sha256": digest((root / "uv.lock").read_bytes()),
        "code_sha256": {
            name: digest((root / name).read_bytes())
            for name in [
                "scripts/revision_case_audit.py",
                "scripts/chunking_pilot.py",
                "scripts/dataset_pilot.py",
                "scripts/update_amplification_pilot.py",
                "scripts/pilot_sources.py",
            ]
        },
        **git_state(root),
    }
    try:
        config = read_json(config_path)
        if config["schema"] != "revision_case_config_v1" or config["document_id"] != "1309.7626":
            raise ValueError("Only the frozen 1309.7626 case is supported")
        cc = read_json(root / config["chunking_config"])
        keyed, _, meter = load_inputs(root, cc, pack)
        docs = [keyed[config["document_id"], v] for v in ["1", "2"]]
        old, new = [d["text"] for d in docs]
        manifest.update(
            config=config,
            chunking_config=cc,
            canonical_sha256={d["version_id"]: d["text_sha256"] for d in docs},
            split_registry_sha256=digest((pack / "split_registry.json").read_bytes()),
            pack_manifest_sha256=digest((pack / "manifest.json").read_bytes()),
            pdf_assets_manifest_sha256=digest((root / config["pdf_assets"]).read_bytes()),
        )
        assets = [
            a
            for a in read_json(root / config["pdf_assets"])["assets"]
            if a["document_id"] == config["document_id"]
        ]
        if sorted(a["version"] for a in assets) != [1, 2]:
            raise ValueError("Expected both pinned PDFs")
        manifest["pdf_assets"] = assets
        pdf_pages = {}
        for asset in assets:
            pdf = root / asset["path"]
            if digest(pdf.read_bytes()) != asset["sha256"]:
                raise ValueError("PDF hash mismatch")
            version = str(asset["version"])
            extracted = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
            pages = extracted.split("\f")
            if not pages[-1].strip():
                pages.pop()
            pdf_pages[version] = pages
            (output / f"v{version}-pdf.txt").write_text(extracted, encoding="utf-8")
            for page in config["pdf_pages_to_render"]:
                subprocess.run(
                    [
                        "pdftoppm",
                        "-f",
                        str(page),
                        "-l",
                        str(page),
                        "-scale-to",
                        "1800",
                        "-png",
                        "-singlefile",
                        str(pdf),
                        str(output / f"v{version}-page-{page:02}"),
                    ],
                    check=True,
                )
        manifest["pdf_tools"] = {}
        for tool in ["pdftotext", "pdftoppm"]:
            result = subprocess.run([tool, "-v"], capture_output=True, text=True, check=True)
            manifest["pdf_tools"][tool] = (result.stderr or result.stdout).splitlines()[0]
        groups, pairs = alignment_inventory(old, new)
        chunks, natural = {}, {}
        for method in cc["methods"]:
            oc = chunk_text(old, meter, method, cc["target_content_tokens"])
            nc = chunk_text(new, meter, method, cc["target_content_tokens"])
            reuse = compare_payloads(oc, nc)
            witnesses = unchanged_miss_witnesses(old, oc, nc)
            natural[method] = {
                "reuse": reuse,
                "diagnostic": diagnose(old, new, oc, nc),
                "exact_unchanged_miss_witnesses": witnesses,
                "exact_unchanged_miss_chars": sum(w["chars"] for w in witnesses),
            }
            chunks[method] = {"old": oc, "new": nc}
        controls = []
        variants = [("noop", "无修改对照", old, None)]
        variants.extend(
            (s["id"], s["label"], replace_span(old, new, s), s)
            for s in config["controlled_replacements"]
        )
        for name, label, text, replacement in variants:
            results = {}
            for method in cc["methods"]:
                modified = chunk_text(text, meter, method, cc["target_content_tokens"])
                results[method] = compare_payloads(chunks[method]["old"], modified)
            controls.append(
                {
                    "id": name,
                    "label": label,
                    "cohort": "no_edit_control" if name == "noop" else "controlled_edit",
                    "constructed_not_natural_version": True,
                    "replacement": replacement,
                    "input_sha256": digest(text),
                    "chars": len(text),
                    "methods": results,
                }
            )
            (output / f"control-{name}.txt").write_text(text, encoding="utf-8")
        suffix_chars = len(os.path.commonprefix([old[::-1], new[::-1]]))
        summary = {
            "schema": "revision_case_summary_v1",
            "document_id": config["document_id"],
            "status": "agent_reviewed_development_case_not_human_gold",
            "natural_cohort": "arxivedits_development_v1_to_v2",
            "old_chars": len(old),
            "new_chars": len(new),
            "changed_groups": len(groups),
            "character_edit_runs": sum(len(g["edits"]) for g in groups),
            "first_new_edit_start": min(e["new_span"][0] for g in groups for e in g["edits"]),
            "last_new_edit_end": max(e["new_span"][1] for g in groups for e in g["edits"]),
            "exact_common_suffix_chars": suffix_chars,
            "natural": natural,
            "controls": controls,
            "source_checks": source_checks(old, new, pdf_pages, config),
            "recorded_agent_review": config["recorded_agent_review"],
        }
        write_json(output / "summary.json", summary)
        write_json(output / "alignment.json", {"groups": groups, "equal_pairs": pairs})
        write_json(output / "chunks.json", chunks)
        (output / "review.html").write_text(
            render_review(summary, groups, chunks, old, new), encoding="utf-8"
        )
        manifest["status"] = "success"
        return summary
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            p.name: digest(p.read_bytes())
            for p in sorted(output.iterdir())
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=Path("data/processed/pilot_001"))
    parser.add_argument(
        "--config", type=Path, default=Path("configs/revision_case_1309_7626_001.json")
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(Path(__file__).resolve().parents[1], args.pack, args.config, args.output)
    print(
        json.dumps(
            {
                "status": result["status"],
                "changed_groups": result["changed_groups"],
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
