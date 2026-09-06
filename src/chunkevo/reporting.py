"""Raw text is rendered only in ignored runs; exported summaries exclude it."""

import html
import json
from pathlib import Path


def sanitized(result):
    return {key: value for key, value in result.items() if key != "trace"}


def _number(value, digits=4):
    return "NA" if value is None else f"{value:.{digits}f}"


def summary_markdown(summary, manifest):
    documents = len({r["document_id"] for r in summary["results"]})
    methods = len(summary["aggregates"])
    lines = [
        f"# 首轮诊断：{documents} 篇真实文档 × {methods} 种分块方法",
        "",
        "这是测量链路诊断，尚未完成协议中的 R1 人工审计或 P0 smoke。",
        "仅使用发布的抽取句子和真实 tokenizer，工作量为 estimated_workload；没有模型调用或检索质量评测。",
        "",
        f"运行：`{manifest['run_id']}`；状态：`{manifest['status']}`。",
        f"代码提交：`{manifest['git']['sha']}`；工作区 dirty：`{manifest['git']['dirty']}`。",
        f"计算输入快照 SHA-256：`{manifest['implementation_sha256']}`。",
        f"指标版本：`{manifest['metric_version']}`；对齐：`{manifest['alignment_version']}`。",
        "",
        "## 逐文档结果",
        "",
        "ER/UAF 依赖自动字符对齐；RER_compute 使用完整 payload 的精确缓存身份。",
        "URBC 分母是可比较字符 gap，所以同时给出变化边界数和 BCR。",
        "",
        "| 文档 | 方法 | ER | 变化边界 / 可比 gap | BCR | RER_compute | UAF | 可比覆盖 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary["results"]:
        if row["status"] != "success":
            lines.append(f"| {row['document_id']} | {row['method']} | FAILED | — | — | — | — | — |")
            continue
        m = row["metrics"]
        boundary = m["URBC_char"]
        lines.append(
            f"| {row['document_id']} | {row['method']} | {_number(m['ER']['value'])} | "
            f"{boundary['numerator']} / {boundary['denominator']} | "
            f"{_number(m['BCR']['value'])} | {_number(m['RER_compute']['value'])} | "
            f"{_number(m['UAF']['value'], 2)} | "
            f"{_number(m['comparable_gap_coverage']['value'])} |"
        )
    lines += [
        "",
        "## 等权文档均值",
        "",
        "每篇仅一个 transition；仅为五篇开发文档的描述统计，没有置信区间或优劣推断。",
        "NA 不填零，各项均值的有效样本量分别给出。",
        "",
        "| 方法 | RER_compute 均值（n） | UAF 均值（n） | 计划输入 tokens 合计 | 失败 / 计划 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for method, aggregate in summary["aggregates"].items():
        r, u = aggregate["RER_compute"], aggregate["UAF"]
        lines.append(
            f"| {method} | {_number(r['mean'])} ({r['valid']}) | "
            f"{_number(u['mean'], 2)} ({u['valid']}) | "
            f"{aggregate['planned_embedding_tokens']} | "
            f"{aggregate['failed']} / {aggregate['planned']} |"
        )
    lines += [
        "",
        "## 对齐敏感性与来源限制",
        "",
        "以下比较使用/停用发布的句子对齐候选，两个版本都只接受精确字符匹配。",
        "这衡量算法敏感性，不能代替人工 precision/recall 或证明两种对齐都正确。",
        "",
        "| 文档 | 方法 | 无 hints 的 ER | 无 hints 的 UAF | 主对齐歧义字符（旧/新） | 跳过 diff 区域（主/无 hints） |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in summary["results"]:
        if row["status"] != "success":
            continue
        s, q = row["sensitivity_no_hints"], row["alignment_quality"]
        lines.append(
            f"| {row['document_id']} | {row['method']} | {_number(s['ER']['value'])} | "
            f"{_number(s['UAF']['value'], 2)} | "
            f"{q['ambiguous_old_characters']} / {q['ambiguous_new_characters']} | "
            f"{q['skipped_diff_regions']} / "
            f"{row['sensitivity_alignment_quality']['skipped_diff_regions']} |"
        )
    lines += [
        "",
        "**跳过的 diff 区域会使未匹配量包含计算限制的影响，不能据此直接判断大改写。**",
        "对齐候选改变引起的 ER/UAF 差异，以及低可比覆盖的文档，是下一轮人工审计的优先对象。",
    ]
    lines += [
        "",
        "## 输入与分块检查",
        "",
        "| 文档 | 方法 | 原文 tokens 旧/新 | 新块数 | 新块输入 tokens P10/P50/P90 | 超 target core |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in summary["results"]:
        if row["status"] != "success":
            continue
        c, s = row["counts"], row["chunk_statistics"]
        size = s["new_payload_tokens"]
        lines.append(
            f"| {row['document_id']} | {row['method']} | "
            f"{c['old_source_tokens']} / {c['new_source_tokens']} | {c['new_occurrences']} | "
            f"{size['p10']:.1f}/{size['p50']:.1f}/{size['p90']:.1f} | "
            f"{s['core_over_target']} |"
        )
    lines += [
        "",
        "传播半径（新旧坐标、字符/token/句子起点距离）、索引逻辑操作、NA 原因、",
        "source/core 覆盖和 offset 诊断保存在同名 JSON。原文、逐字符映射和 payload 缓存决策仅在本地 runs。",
        "",
        "使用的 arXivEdits 文本含公式/引用占位符；不能据此判断原论文公式与语义是否变化。",
        "重复候选和受限字符 diff 区域会进入歧义记录；未匹配部分暂计 changed，可能影响 ER/UAF。",
        "fixed 采用全文 token 窗口，局部重分词后 core 可能略超 target；recursive 用局部计数约束。",
        "完整输入均计特殊 token，超过模型上下文即失败，禁止截断。",
        "",
        "## 复现",
        "",
        "```bash",
        "uv sync --locked",
        "uv run chunkevo fetch-assets --config configs/diagnostic_001.json",
        "uv run pytest -q",
        "uv run chunkevo diagnose --config configs/diagnostic_001.json",
        "```",
        "",
        "历史 run 不覆盖；原文数据与 tokenizer 按配置 hash 核验。",
        "[实现范围与口径](../docs/diagnostic_harness.md) · [配置](../configs/diagnostic_001.json)",
        "",
    ]
    return "\n".join(lines)


def aggregate_results(rows, methods):
    result = {}
    for method in methods:
        selected = [r for r in rows if r["method"] == method]
        good = [r for r in selected if r["status"] == "success"]
        aggregate = {
            "planned": len(selected),
            "successful": len(good),
            "failed": len(selected) - len(good),
            "planned_embedding_tokens": sum(r["counts"]["planned_embedding_tokens"] for r in good),
        }
        for name in ["ER", "URBC_char", "BCR", "RER_compute", "RER_coverage", "UAF"]:
            values = [
                r["metrics"][name]["value"] for r in good if r["metrics"][name]["value"] is not None
            ]
            aggregate[name] = {
                "mean": sum(values) / len(values) if values else None,
                "valid": len(values),
                "na": len(good) - len(values),
            }
        result[method] = aggregate
    return result


def write_local_html(path: Path, pairs):
    sections = []
    for old, new, alignment, rows in pairs:

        def render_text(text, mapping, ambiguous):
            uncertain = {i for span in ambiguous for i in range(span.start, span.end)}
            parts, start, last = [], 0, None
            for i in range(len(text) + 1):
                state = (
                    ("ambiguous" if i in uncertain else "changed" if mapping[i] is None else "same")
                    if i < len(text)
                    else None
                )
                if i and state != last:
                    parts.append(f'<span class="{last}">{html.escape(text[start:i])}</span>')
                    start = i
                last = state
            return "".join(parts)

        left = render_text(old.text, alignment.old_to_new, alignment.ambiguous_old)
        right = render_text(new.text, alignment.new_to_old, alignment.ambiguous_new)
        chunks = []
        for row in rows:
            chunks.append(f"<h3>{html.escape(row['method'])}</h3>")
            for chunk in row["trace"]["new_chunks"]:
                label = (
                    f"#{chunk['occurrence']} · core {chunk['core']} · "
                    f"{chunk['input_tokens']} tokens · {chunk['cache_decision']}"
                )
                chunks.append(
                    f"<details><summary>{html.escape(label)}</summary>"
                    f"<pre>{html.escape(chunk['payload'])}</pre></details>"
                )
        sections.append(
            f"<section><h2>{html.escape(old.id)} · v{old.version} → v{new.version}</h2>"
            f'<div class="pair"><article><h3>旧版本</h3><pre>{left}</pre></article>'
            f"<article><h3>新版本</h3><pre>{right}</pre></article></div>"
            + "".join(chunks)
            + "</section>"
        )
    page = (
        """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chunk Evolution · 本地诊断</title><style>
body{font:16px system-ui;margin:2rem auto;max-width:1400px;padding:0 1rem;color:#23303b}
h1,h2{line-height:1.4}section{border-top:1px solid #bbc8d4;margin:2rem 0}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem}pre{white-space:pre-wrap;
overflow-wrap:anywhere;font:13px/1.7 ui-monospace,monospace}.pair pre{max-height:70vh;overflow:auto}
.changed{background:#ffe1e0}.ambiguous{background:#ffedb5}summary{cursor:pointer;padding:.5rem}
details{border:1px solid #dce3ea;margin:.4rem 0;padding:.4rem}details pre{padding:1rem}
@media(max-width:800px){.pair{grid-template-columns:1fr}}</style>
<h1>Chunk Evolution · 本地诊断</h1><p>红色：自动对齐未匹配；黄色：未解决歧义。
显示的是发布的抽取文本，不是人工真值。原文和 payload 仅保存于本地 runs。</p>
"""
        + "".join(sections)
        + "</html>"
    )
    path.write_text(page, encoding="utf-8")


def write_json(path: Path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
