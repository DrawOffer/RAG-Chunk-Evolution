"""Local, self-contained inspection page; source text is never committed to Git."""

import html


def render(records, summary, output):
    keyed = {(r["document_id"], r["method"], r["version_id"]): r for r in records}
    esc = html.escape
    names = {"fixed": "固定长度", "recursive": "递归分块"}
    cards, table = [], []
    for item in summary["comparisons"]:
        doc, method = item["document_id"], item["method"]
        old, new = (keyed[doc, method, version] for version in ("1", "2"))
        anchor = f"{doc}-{method}"
        table.append(
            f'<tr><td><a href="#{esc(anchor)}">{esc(doc)}</a></td><td>{names[method]}</td>'
            f"<td>{item['old_chunks']} → {item['new_chunks']}</td>"
            f"<td>{item['reusable_new_occurrences']}</td>"
            f"<td>{item['cache_miss_occurrences']}</td>"
            f"<td>{item['miss_input_tokens_estimated']:,} / "
            f"{item['full_new_input_tokens_estimated']:,}</td></tr>"
        )
        columns = []
        for record in (old, new):
            blocks = []
            for chunk in record["chunks"]:
                number = chunk["index"] + 1
                state = chunk.get("reuse_status", "old")
                if state == "reusable":
                    matches = "、".join(str(i + 1) for i in chunk["old_matching_indices"])
                    status = f"可复用 · 与旧块 {matches} 完全一致"
                elif state == "cache_miss":
                    status = "需计算 · 旧版没有完全相同的块"
                    if not chunk["compute_once_here"]:
                        status += " · 本版重复，只计算一次"
                else:
                    status = "旧版缓存候选"
                start, end = chunk["source_spans"][0]
                blocks.append(
                    f'<details class="chunk {state}" data-status="{state}">'
                    f"<summary><strong>块 {number:02d}</strong> · {chunk['content_tokens']} tokens"
                    f"<span>{status}</span></summary>"
                    f'<div class="coordinates">原文字符 [{start}, {end}) · '
                    f"含特殊 token 的输入长度 {chunk['input_tokens_with_special']}</div>"
                    f"<pre>{esc(chunk['payload'])}</pre></details>"
                )
            columns.append(
                f"<div><h3>v{record['version_id']} · {len(record['chunks'])} 块 "
                f'<a href="{esc(record["source_url"], quote=True)}">原论文 ↗</a></h3>'
                + "".join(blocks)
                + "</div>"
            )
        cards.append(
            f'<section id="{esc(anchor)}" data-method="{method}"><header>'
            f'<div class="eyebrow">{names[method]} · v1 → v2</div><h2>{esc(doc)}</h2>'
            f"<p>新版 {item['new_chunks']} 块中，{item['reusable_new_occurrences']} 块可复用，"
            f"{item['cache_miss_occurrences']} 块需要计算。正文字符覆盖率：两版均为 100%。</p>"
            '<p class="hint">左右同一行不表示内容已对齐。点击块标题查看完整文本；'
            '绿色块会注明它对应的旧版块号。</p></header><div class="columns">'
            + "".join(columns)
            + "</div></section>"
        )
    failures = "".join(
        f"<p>{esc(f['document_id'])} / {esc(f['method'])}：{esc(f['error'])}</p>"
        for f in summary["failures"]
    )
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>五篇论文的分块与复用检查</title><style>
:root{font-family:system-ui,-apple-system,sans-serif;color:#202824;background:#f4f4ee}
*{box-sizing:border-box}body{margin:0}main{max-width:1260px;margin:auto;padding:40px 26px 80px}
h1{font-size:36px;letter-spacing:-1px;margin:10px 0 20px}h2{margin:8px 0;font-size:26px}
h3{font-size:18px}p{line-height:1.8}.eyebrow{font-size:12px;font-weight:700;color:#64725b;letter-spacing:2px}
.intro{max-width:950px}.notice{background:#e9ecdf;border-left:4px solid #778657;padding:12px 20px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:25px 0}
.stat{background:white;padding:20px;border:1px solid #dcdfd4;border-radius:10px}
.stat b{display:block;font-size:30px;margin-bottom:5px}.stat span{font-size:14px;color:#586356}
.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;background:white;font-size:14px}
th,td{padding:13px 12px;text-align:left;border-bottom:1px solid #e3e6de;white-space:nowrap}
th{color:#57614f;background:#ebeee5}a{color:#426837;text-underline-offset:3px}
.toolbar{position:sticky;top:0;background:#f4f4eef5;padding:14px 0;z-index:1;display:flex;gap:12px;align-items:center}
select,button{padding:9px 13px;background:white;border:1px solid #aeb8a4;border-radius:6px;font:inherit}
section{scroll-margin-top:75px;background:white;border:1px solid #d6ddcf;border-radius:12px;padding:24px;margin:18px 0 32px}
.columns{display:grid;grid-template-columns:1fr 1fr;gap:24px}.columns>div{min-width:0}
h3 a{float:right;font-size:13px;font-weight:400}.hint{color:#6a7165;font-size:13px}
.chunk{margin:10px 0;border:1px solid #dce0d7;border-left:4px solid #bec5b6;border-radius:5px;background:#fafbf8}
.chunk.reusable{border-left-color:#408556;background:#f0f7ee}.chunk.cache_miss{border-left-color:#c89445;background:#fffaf0}
summary{cursor:pointer;padding:12px;font-size:14px}summary span{display:block;margin-top:6px;font-size:12px;color:#586255}
.coordinates{font-size:11px;color:#6c7267;padding:0 12px 8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.8 ui-monospace,monospace;margin:0;padding:12px;border-top:1px solid #e1e6da}
[hidden]{display:none!important}.legend{font-size:14px}.green{color:#30713d}.amber{color:#916215}
footer{color:#707767;font-size:13px;margin-top:30px}
@media(max-width:750px){main{padding:24px 14px}h1{font-size:28px}.stats{grid-template-columns:1fr 1fr}.columns{grid-template-columns:1fr}.toolbar{flex-wrap:wrap}section{padding:16px}}
</style><main><div class="eyebrow">RAG CHUNK EVOLUTION · 开发试水 001</div>
<h1>文章更新后，哪些块能沿用？</h1><p class="intro">这次把 5 篇论文的旧版和新版，分别用固定长度、递归两种方法切块。
目标上限为每块 512 个正文 tokens，无重叠。tokens 是分词器的计数单位，不等于字数或单词数。
递归方法优先在段落、换行和句子附近切分，因此实际块长可能更短。</p>
<div class="notice"><strong>读结果时先记住：</strong>“需计算”只表示旧版没有完全相同的整块文本。
它可能只改了几个字，或仅仅改变了切块位置。本页没有测量真正改写了多少正文，也没有执行向量模型或检索。
输入仍是经过初查的抽取文本，人工正式审核尚未完成。</div>
<div class="stats"><div class="stat"><b>5 / 10</b><span>论文 / 原文版本</span></div>
<div class="stat"><b>2</b><span>基础分块方法</span></div>
<div class="stat"><b>PARTITIONS</b><span>成功分块的文档版本 × 方法</span></div>
<div class="stat"><b>0</b><span>模型调用与向量生成</span></div></div>
<h2>先看每篇的结果</h2><p class="hint">“预计新输入 / 全量输入”按唯一文本去重，包含分词器特殊 token。
假设未来使用相同的 embedding 配置；这是计划工作量，不是实测时间或费用。点击论文编号跳到详细分块。</p>
<div class="table-wrap"><table><thead><tr><th>论文</th><th>方法</th><th>块数：旧 → 新</th>
<th>新版可复用块</th><th>新版需计算块</th><th>预计新输入 / 全量输入 tokens</th></tr></thead><tbody>ROWS</tbody></table></div>
FAILURES<div class="toolbar"><label>查看方法 <select id="method"><option value="all">两种方法</option>
<option value="fixed">固定长度</option><option value="recursive">递归分块</option></select></label>
<button id="collapse">收起所有正文</button><span class="legend"><span class="green">绿色：可复用</span> ·
<span class="amber">黄色：需计算</span> · 灰色：旧版</span></div>CARDS
<footer>只检查已筛选的 5 篇 development 文档。隔离样本未参与。完整原文、分块和本页仅保存在本地。
两列按各自的块号排列；没有建立自然修订的字符对齐真值。样本规模和块长差异不足以支持方法优劣结论。</footer>
</main><script>
document.querySelector('#method').addEventListener('change', e => {
 document.querySelectorAll('section[data-method]').forEach(s => s.hidden = e.target.value !== 'all' && s.dataset.method !== e.target.value);
});
document.querySelector('#collapse').addEventListener('click', () => document.querySelectorAll('details').forEach(d => d.open = false));
document.querySelectorAll('table a').forEach(a => a.addEventListener('click', () => {
 document.querySelector('#method').value='all'; document.querySelectorAll('section[data-method]').forEach(s => s.hidden=false);
}));
</script></html>"""
    # Substitute the template once; corpus text may itself contain template-like words.
    import re

    replacements = {
        "PARTITIONS": str(summary["successful_partitions"]),
        "ROWS": "".join(table),
        "CARDS": "".join(cards),
        "FAILURES": failures,
    }
    output.write_text(re.sub(r"PARTITIONS|ROWS|CARDS|FAILURES", lambda m: replacements[m[0]], page))
