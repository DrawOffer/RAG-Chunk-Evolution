"""Audit two frozen development cases and trace one extraction loss. No model calls."""

import argparse
import ast
import html
import importlib.metadata
import io
import json
import logging
import platform
import string
import subprocess
import tarfile
from pathlib import Path

from chunking_pilot import chunk_text, compare_payloads, git_state, load_inputs
from dataset_pilot import DEV_SHA, digest, fetch_asset, read_json, reconstruct, write_json
from revision_case_audit import (
    alignment_inventory,
    marked_group,
    probe,
    replace_span,
    unchanged_miss_witnesses,
)
from update_amplification_pilot import diagnose


def chunk_change_inventory(chunks, groups, pairs):
    """Keep zero-width deletions visible; a deletion exactly at a cut is not inside it.

    These are diagnostic alignment coordinates, not independently verified author edits.
    Exact whole-payload witnesses are computed separately without these coordinates.
    """
    rows = []
    for chunk in chunks:
        a, b = chunk["source_spans"][0]
        equal = sum(max(0, min(b, d) - max(a, c)) for _, _, c, d in pairs)
        deletions = [
            e
            for g in groups
            for e in g["edits"]
            if e["tag"] == "delete" and a < e["new_span"][0] < b
        ]
        rows.append(
            {
                "new_chunk_number": chunk["index"] + 1,
                "new_span": [a, b],
                "reuse_status": chunk["reuse_status"],
                "unmatched_new_chars": b - a - equal,
                "internal_deletions": deletions,
                "deleted_old_chars_inside": sum(
                    e["old_span"][1] - e["old_span"][0] for e in deletions
                ),
            }
        )
    return rows


def checked_reconstruction(record, document_id, version, expected):
    result = reconstruct(document_id, version, record)
    if result["text"] != expected["text"] or result["text_sha256"] != expected["text_sha256"]:
        raise ValueError("Released sentence reconstruction differs from frozen input")
    return result


def upstream_remove_citation(code, text):
    """Run only the two reviewed, pinned pure functions; never import the upstream package."""
    tree = ast.parse(code)
    functions = [
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in {"find_pair", "remove_tag"}
    ]
    if {n.name for n in functions} != {"find_pair", "remove_tag"}:
        raise ValueError("Expected reviewed citation-removal functions")
    # Postpone annotations that reference the upstream package. Function bodies are unchanged.
    module = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)]
        + functions,
        type_ignores=[],
    )
    namespace = {"string": string, "logging": logging}
    exec(compile(ast.fix_missing_locations(module), "pinned_upstream_functions", "exec"), namespace)
    return namespace["remove_tag"](r"\citep", text)


def source_sentence_from_bytes(tex_bytes):
    # The archive contains non-UTF-8 bytes elsewhere. This reviewed sentence is ASCII;
    # decode only its original byte range, never silently replace unreadable characters.
    start = tex_bytes.index(b"The electricity sector emits")
    end = tex_bytes.index(b". Investment planning", start) + 1
    return tex_bytes[start:end].decode("ascii")


def trace_source(root, spec, keyed, meter, cc, output):
    raw_path = root / spec["released_dev_path"]
    if digest(raw_path.read_bytes()) != DEV_SHA:
        raise ValueError("Expected pinned original development release")
    did = spec["document_id"]
    record = read_json(raw_path)[did]
    docs = {v: checked_reconstruction(record, did, int(v), keyed[did, v]) for v in ["1", "2"]}
    assets = spec["assets"]
    for asset in assets:
        if digest((root / asset["path"]).read_bytes()) != asset["sha256"]:
            raise ValueError("Source-trace asset hash mismatch")
    archive = root / assets[spec["archive_asset_index"]]["path"]
    with tarfile.open(fileobj=io.BytesIO(archive.read_bytes())) as source:
        member = source.getmember(spec["tex_member"])
        if not member.isfile() or member.size > 4_000_000:
            raise ValueError("Unexpected source member")
        tex_bytes = source.extractfile(member).read()
    if digest(tex_bytes) != spec["tex_sha256"]:
        raise ValueError("TeX member hash mismatch")
    sentence = source_sentence_from_bytes(tex_bytes)
    code = (root / assets[spec["latex_asset_index"]]["path"]).read_text()
    cleaned = upstream_remove_citation(code, sentence).replace(r"\%", "%")
    released = record["2"][spec["source_sentence_id"]["2"]]
    if cleaned != released:
        raise ValueError("Isolated citation removal did not reproduce released sentence")
    constants = ast.parse((root / assets[spec["constants_asset_index"]]["path"]).read_text())
    removal_tags = next(
        ast.literal_eval(n.value)
        for n in constants.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "CITE_TAGS_REMOVE" for t in n.targets)
    )
    if r"\citep" not in removal_tags:
        raise ValueError("Citation command is not in the upstream removal list")
    old, new = docs["1"]["text"], docs["2"]["text"]
    control = spec["sensitivity_control"]
    a, b = control["old_span"]
    anchor = control["new_anchor"]
    if old[a:b] != "(GHGs)" or not 0 <= anchor <= len(new):
        raise ValueError("Unexpected acronym control coordinates")
    restored = new[:anchor] + old[a:b] + new[anchor:]
    methods = {}
    for method in cc["methods"]:
        oc = chunk_text(old, meter, method, cc["target_content_tokens"])
        nc = chunk_text(restored, meter, method, cc["target_content_tokens"])
        methods[method] = {
            "reuse": compare_payloads(oc, nc),
            "diagnostic": diagnose(old, restored, oc, nc),
        }
    (output / "source-trace.txt").write_text(
        "Original TeX sentence:\n" + sentence + "\n\nIsolated removal result:\n" + cleaned + "\n"
    )
    (output / "control-restored-acronym.txt").write_text(restored)
    return {
        "document_id": did,
        "dev_sha256": DEV_SHA,
        "canonical_sha256": {v: d["text_sha256"] for v, d in docs.items()},
        "released_sentence_sha256": {
            v: digest(record[v][spec["source_sentence_id"][v]]) for v in ["1", "2"]
        },
        "released_acronym_occurrences": {
            v: sum(t.count("GHGs") for t in record[v].values()) for v in ["1", "2"]
        },
        "reconstruction_equal": True,
        "tex_sentence_sha256": digest(sentence),
        "tex_decoding": "strict ASCII on selected sentence bytes only; rest not decoded",
        "isolated_removal_matches_released_sentence": True,
        "cleanup_after_isolated_function": "unescape LaTeX percent only",
        "release_extractor_commit_proven": False,
        "interpretation": "Mechanism reproduced on actual versioned TeX; release build identity unknown",
        "sensitivity_control": {
            "cohort": "controlled_extraction_sensitivity_not_repaired_canonical",
            "replacement": control,
            "inserted_chars": b - a,
            "input_sha256": digest(restored),
            "methods": methods,
        },
    }


def analyze_case(old, new, meter, cc, spec):
    groups, pairs = alignment_inventory(old, new)
    natural, chunks = {}, {}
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
            "chunk_changes": chunk_change_inventory(nc, groups, pairs),
        }
        chunks[method] = {"old": oc, "new": nc}
    controls, texts = [], {}
    for name, text in [
        ("noop", old),
        ("first_edit_only", replace_span(old, new, spec["first_edit"])),
    ]:
        methods = {}
        for method in cc["methods"]:
            nc = chunk_text(text, meter, method, cc["target_content_tokens"])
            methods[method] = compare_payloads(chunks[method]["old"], nc)
        controls.append(
            {
                "id": name,
                "cohort": "no_edit_control" if name == "noop" else "controlled_edit",
                "constructed_not_natural_version": True,
                "replacement": None if name == "noop" else spec["first_edit"],
                "input_sha256": digest(text),
                "methods": methods,
            }
        )
        texts[name] = text
    summary = {
        "document_id": spec["document_id"],
        "old_chars": len(old),
        "new_chars": len(new),
        "changed_groups": len(groups),
        "character_edit_runs": sum(len(g["edits"]) for g in groups),
        "natural": natural,
        "controls": controls,
        "agent_observations": spec["agent_observations"],
    }
    return summary, {"groups": groups, "equal_pairs": pairs}, chunks, texts


def render_case(summary, alignment, old, new, spec):
    e = html.escape
    parts = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        f"<title>{e(spec['document_id'])} · 修订核查</title>",
        "<style>body{font:16px/1.65 system-ui;max-width:1150px;margin:32px auto;padding:0 24px}",
        "table{border-collapse:collapse;width:100%}td,th{padding:8px;border:1px solid #bbb}",
        "details{margin:16px 0}pre,.text{white-space:pre-wrap;overflow-wrap:anywhere}",
        ".pair{display:grid;grid-template-columns:1fr 1fr;gap:24px}img{width:100%}",
        "del{background:#ffe2e2}ins{background:#d8f1de}summary{cursor:pointer}</style>",
        f"<h1>{e(spec['document_id'])}：逐块核查</h1>",
        "<p>仅为开发诊断与代理核查。人工审核 0 人，未运行向量计算或检索。</p>",
        '<p><a href="../review.html">返回汇总</a> · <a href="summary.json">机器汇总</a></p>',
    ]
    for method, result in summary["natural"].items():
        r = result["reuse"]
        parts += [
            f"<h2>{method}：{r['reusable_new_occurrences']}/{r['new_chunks']} 块可复用</h2>",
            "<table><tr><th>新版块</th><th>未匹配的新版字符</th><th>块内删除的旧字符</th><th>复用状态</th></tr>",
        ]
        for row in result["chunk_changes"]:
            parts.append(
                f"<tr><td>{row['new_chunk_number']}</td><td>{row['unmatched_new_chars']}</td>"
                f"<td>{row['deleted_old_chars_inside']}</td><td>{e(row['reuse_status'])}</td></tr>"
            )
        parts.append(
            "</table><p>上表来自自动对齐；删除也会改变整块文本。下方逐字证据独立于对齐。</p>"
        )
        for w in result["exact_unchanged_miss_witnesses"]:
            a, b = w["new_span"]
            parts.append(
                f"<details><summary>新版第 {w['new_chunk_number']} 块：{w['chars']} 字符在旧文完整存在</summary>"
                f"<pre>{e(json.dumps(w, ensure_ascii=False, indent=2))}</pre>"
                f'<div class="text">{e(new[a:b])}</div></details>'
            )
    parts.append(
        "<h2>单独的受控对照</h2><pre>"
        + e(json.dumps(summary["controls"], ensure_ascii=False, indent=2))
        + "</pre>"
    )
    parts.append("<h2>原 PDF 局部核查</h2>")
    for note in spec["agent_observations"]:
        parts.append(f"<p>{e(note)}</p>")
    for page in spec["pdf_pages"]:
        parts.append(f'<details><summary>两版原 PDF 第 {page} 页</summary><div class="pair">')
        for v in [1, 2]:
            parts.append(
                f'<div>v{v}<img loading="lazy" src="v{v}-page-{page:02}.png" alt="v{v} 第 {page} 页"></div>'
            )
        parts.append("</div></details>")
    parts.append("<h2>全部自动变化区域</h2>")
    for g in alignment["groups"]:
        parts.append(
            f'<details><summary>区域 {g["id"]}：旧 {g["old_span"]} → 新 {g["new_span"]}</summary><div class="pair">'
        )
        for side, text in [("old", old), ("new", new)]:
            a, b = g[side + "_span"]
            parts.append(
                '<div class="text">' + marked_group(text, a, b, g["edits"], side) + "</div>"
            )
        parts.append("</div></details>")
    return "".join(parts) + "</html>"


def build(root, pack, config_path, output):
    if not output.resolve().is_relative_to((root / "runs").resolve()):
        raise ValueError("Source-bearing artifacts must stay under runs/")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "revision_followup_manifest_v1", "status": "running"}
    try:
        config = read_json(config_path)
        manifest.update(git_state(root))
        if config["schema"] != "revision_followup_config_v1":
            raise ValueError("Unsupported case config")
        if [c["document_id"] for c in config["cases"]] != ["hep-lat-0108006", "hep-ph-9812485"]:
            raise ValueError("Only the frozen development follow-up cases are supported")
        cc = read_json(root / config["chunking_config"])
        keyed, _, meter = load_inputs(root, cc, pack)
        manifest.update(
            config=config,
            config_sha256=digest(config_path.read_bytes()),
            chunking_config=cc,
            protocol_version="v0.2",
            metric_version="v0.2 (not implemented here)",
            execution="tokenization_pdf_extraction_and_isolated_source_rule_only_no_models",
            python_version=platform.python_version(),
            platform=platform.platform(),
            tokenizers_version=importlib.metadata.version("tokenizers"),
            dependency_lock_sha256=digest((root / "uv.lock").read_bytes()),
            pack_manifest_sha256=digest((pack / "manifest.json").read_bytes()),
            split_registry_sha256=digest((pack / "split_registry.json").read_bytes()),
            pdf_assets_manifest_sha256=digest((root / config["pdf_assets"]).read_bytes()),
            code_sha256={
                f"scripts/{name}.py": digest((root / f"scripts/{name}.py").read_bytes())
                for name in [
                    "revision_followup_audit",
                    "revision_case_audit",
                    "chunking_pilot",
                    "dataset_pilot",
                    "pilot_sources",
                    "update_amplification_pilot",
                ]
            },
        )
        assets = read_json(root / config["pdf_assets"])["assets"]
        cases = []
        for spec in config["cases"]:
            did = spec["document_id"]
            docs = [keyed[did, v] for v in ["1", "2"]]
            old, new = [d["text"] for d in docs]
            folder = output / did
            folder.mkdir()
            summary, alignment, chunks, controls = analyze_case(old, new, meter, cc, spec)
            summary["canonical_sha256"] = {d["version_id"]: d["text_sha256"] for d in docs}
            selected = [a for a in assets if a["document_id"] == did]
            if sorted(a["version"] for a in selected) != [1, 2]:
                raise ValueError("Expected both pinned PDFs")
            summary["pdf_assets"] = selected
            pages = {}
            for asset in selected:
                pdf = root / asset["path"]
                if digest(pdf.read_bytes()) != asset["sha256"]:
                    raise ValueError("PDF hash mismatch")
                v = str(asset["version"])
                extracted = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
                (folder / f"v{v}-pdf.txt").write_text(extracted)
                pages[v] = extracted.split("\f")
                if not pages[v][-1].strip():
                    pages[v].pop()
                for p in spec["pdf_pages"]:
                    subprocess.run(
                        [
                            "pdftoppm",
                            "-f",
                            str(p),
                            "-l",
                            str(p),
                            "-scale-to",
                            "1800",
                            "-png",
                            "-singlefile",
                            str(pdf),
                            str(folder / f"v{v}-page-{p:02}"),
                        ],
                        check=True,
                    )
            summary["source_probes"] = [
                {
                    **s,
                    **probe(
                        keyed[did, s["version"]]["text"][slice(*s["span"])], pages[s["version"]]
                    ),
                }
                for s in spec["source_probes"]
            ]
            for name, text in controls.items():
                (folder / f"control-{name}.txt").write_text(text)
            write_json(folder / "summary.json", summary)
            write_json(folder / "alignment.json", alignment)
            write_json(folder / "chunks.json", chunks)
            (folder / "review.html").write_text(render_case(summary, alignment, old, new, spec))
            cases.append(summary)
        result = {
            "schema": "revision_followup_summary_v1",
            "natural_cohort": "arxivedits_development_v1_to_v2",
            "agent_review": config["agent_review"],
            "cases": cases,
            "source_trace": trace_source(root, config["source_trace"], keyed, meter, cc, output),
        }
        write_json(output / "summary.json", result)
        (output / "review.html").write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>修订核查 · 后续两篇</title>'
            "<style>body{font:18px/1.8 system-ui;max-width:850px;margin:50px auto;padding:24px}</style>"
            "<h1>两篇修订核查与缩写丢失追踪</h1><p>两篇已做局部代理核查；人工审核仍为 0。</p>"
            + "".join(
                f'<p><a href="{c["document_id"]}/review.html">{c["document_id"]}：切块、删除、原稿证据</a></p>'
                for c in cases
            )
            + "<p>第二篇有 14 个未改完整块因边界不同而不能复用。第三篇修改分散，且删除也改变整块内容。</p>"
            "<p>GHGs 缩写位于新版引用命令的附加说明中；上游移除整个命令，可重现发布句子的缺失。</p>"
            '<p><a href="source-trace.txt">本地原始命令与处理结果</a> · <a href="summary.json">机器汇总</a></p></html>'
        )
        manifest["pdf_tools"] = {}
        for tool in ["pdftotext", "pdftoppm"]:
            r = subprocess.run([tool, "-v"], capture_output=True, text=True, check=True)
            manifest["pdf_tools"][tool] = (r.stderr or r.stdout).splitlines()[0]
        manifest["status"] = "success"
        return result
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            str(p.relative_to(output)): digest(p.read_bytes())
            for p in sorted(output.rglob("*"))
            if p.is_file() and p != output / "manifest.json"
        }
        write_json(output / "manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=Path("data/processed/pilot_001"))
    parser.add_argument("--config", type=Path, default=Path("configs/revision_followup_001.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--fetch-sources", action="store_true", help="Fetch only hash-pinned trace assets"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.fetch_sources:
        for asset in read_json(args.config)["source_trace"]["assets"]:
            fetch_asset(root, asset)
    result = build(root, args.pack, args.config, args.output)
    print(json.dumps({"cases": len(result["cases"]), "output": str(args.output)}))


if __name__ == "__main__":
    main()
