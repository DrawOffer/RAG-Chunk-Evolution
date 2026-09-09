import { useState, type ReactNode } from "react";
import type { SourceRecord, Task } from "./lib/contracts";
import { Button } from "@/components/ui/button";
import { ChevronLeft, ChevronRight, ArrowUpRight } from "lucide-react";

function marked(text: string, start: number, end: number, ranges: { start: number; end: number }[], color: string) {
  const chars = Array.from(text), cuts = new Set([start, end]);
  const visible = ranges.map(r => ({ start: Math.max(start, r.start), end: Math.min(end, r.end) })).filter(r => r.start < r.end);
  visible.forEach(r => { cuts.add(r.start); cuts.add(r.end); });
  const sorted = [...cuts].sort((a, b) => a - b);
  const nodes: ReactNode[] = sorted.slice(0, -1).map((a, i) => {
    const b = sorted[i + 1], value = chars.slice(a, b).join("");
    return visible.some(r => r.start <= a && r.end >= b)
      ? <mark className={color} key={a}>{value}</mark> : <span key={a}>{value}</span>;
  });
  return <>{start > 0 && <span className="omitted">{"… 前文已收起 …\n\n"}</span>}{nodes}{end < chars.length && <span className="omitted">{"\n\n… 后文已收起 …"}</span>}</>;
}

export default function TextReading({ record, counterpart, task, inspect }: {
  record: SourceRecord; counterpart: SourceRecord; task: Task; inspect: (section: string) => void;
}) {
  const [view, setView] = useState(task.kind === "revision" ? "changes" : "evidence");
  const [group, setGroup] = useState(0);
  const [alternative, setAlternative] = useState(0);
  const [part, setPart] = useState(0);
  const old = record.version_id === "1" ? record : counterpart;
  const next = record.version_id === "2" ? record : counterpart;
  const groups = next.change_groups || [];
  const current = groups[group];
  function changeView(value: string) { setView(value); inspect(value); }
  return <section className="text-reading">
    <div className="reading-brief">
      <span className="overline">{task.kind === "revision" ? "第一步 · 看修改是否容易理解" : `核对${record.version_id === "1" ? "旧版" : "新版"} · 看答案有没有依据`}</span>
      <h2>{task.kind === "revision" ? "对照两边，看看高亮处改了什么" : record.question_zh}</h2>
      {task.kind === "revision" ? <p>{record.edit_description || "先看这一处，再用“下一处改动”浏览其余变化。不需要懂专业知识，也不用判断哪一版写得更好。"}</p> : <p className="text-answer"><b>答案草稿：</b>{record.answer_zh}</p>}
      {record.answer_state && <p className="supplement-change"><b>这道题的变化：</b>{record.edit_description}</p>}
      {record.ai_review && <details className="ai-review-note"><summary>查看 Luna 初审意见 · {record.ai_review.verdict === "accept" ? "可接受，供抽查" : "有疑点，优先核对"}</summary><p>{record.ai_review.reason_zh}</p><p>这是 AI 意见，未替你填写人工判断。</p></details>}
      {record.answerable === false && <div className="absence-note"><b>本版草稿：没有充分依据</b><p>{record.absence_reason}</p><p>请展开全文核查其他表述和位置；“没有依据”仅限这篇文章的这一版。</p>{record.absence_search && <details><summary>AI 查找过哪些内容</summary><p>查找词：{record.absence_search.terms.join("、")}</p><p>{record.absence_search.alternatives_checked}</p></details>}</div>}
      <details><summary>{task.kind === "revision" ? "阅读提示与材料来源" : "原始问题、答案与材料来源"}</summary>
        {task.kind === "evidence" && <><p>{record.query_text}</p><p>{record.answer_draft}</p></>}
        <p>{record.reading_hint} {record.language === "zh" ? "保留来源中的繁简写法；请按本版原文判断。" : "中文是辅助释义，判断以英文原文为准。"}</p>
        <p>正文按固定规则保留段落、标题和列表，图片、表格、参考文献另行排除。历史版本链接可查看原页面；本地副本保留本次实际使用的文字。来源：{record.site_name || "Simple English Wikipedia"} 贡献者，按 CC BY-SA 4.0 使用；此处是经过上述处理的正文。</p>
        {record.metric_readiness === "attribution_NA" && <p>本篇文字计量检查尚未通过，目前用于内容试审，不能直接进入正式指标比较。</p>}
      </details>
    </div>
    <div className="reading-toolbar">
      <div className="reading-modes" aria-label="阅读范围">
        <Button size="sm" variant={view === "changes" ? "default" : "outline"} onClick={() => changeView("changes")}>只看修改</Button>
        {task.kind === "evidence" && <Button size="sm" variant={view === "evidence" ? "default" : "outline"} onClick={() => changeView("evidence")}>答案依据</Button>}
        <Button size="sm" variant={view === "full" ? "default" : "outline"} onClick={() => changeView("full")}>展开全文</Button>
      </div>
      {view === "changes" && <div className="change-nav">
        <Button size="icon-sm" variant="ghost" aria-label="上一处改动" disabled={!group} onClick={() => { setGroup(group - 1); inspect("changes"); }}><ChevronLeft /></Button>
        <span>改动 {group + 1} / {groups.length}</span>
        <Button size="icon-sm" variant="ghost" aria-label="下一处改动" disabled={group >= groups.length - 1} onClick={() => { setGroup(group + 1); inspect("changes"); }}><ChevronRight /></Button>
      </div>}
      <span className="reading-legend">{view === "evidence" ? "黄色：待确认的答案依据" : "红色：旧文字 · 绿色：新文字"}</span>
    </div>
    {view === "evidence" && Math.max(old.evidence_sets?.length || 0, next.evidence_sets?.length || 0) > 1 && <div className="evidence-navigation"><label>可替代的证据组 <select aria-label="证据组" value={alternative} onChange={e => { setAlternative(Number(e.target.value)); setPart(0); inspect("evidence"); }}>{Array.from({ length: Math.max(old.evidence_sets?.length || 0, next.evidence_sets?.length || 0) }, (_, i) => <option key={i} value={i}>第 {i + 1} 组</option>)}</select></label><span>任意一组完整包含所需内容即可。</span></div>}
    {view === "evidence" && Math.max(old.evidence_sets?.[alternative]?.length || 0, next.evidence_sets?.[alternative]?.length || 0) > 1 && <div className="evidence-navigation"><b>本组需要合看多段：</b>{Array.from({ length: Math.max(old.evidence_sets?.[alternative]?.length || 0, next.evidence_sets?.[alternative]?.length || 0) }, (_, i) => <Button key={i} size="sm" variant={part === i ? "default" : "outline"} onClick={() => { setPart(i); inspect("evidence"); }}>依据 {i + 1}</Button>)}<span>只找到其中一段不算完整。</span></div>}
    <div className="text-pair" key={`${task.id}:${view}:${group}`}>
      {[old, next].map((r, side) => {
        const isOld = side === 0, total = Array.from(r.text).length;
        const evidenceView = view === "evidence";
        const sets = r.evidence_sets || (r.evidence ? [[[r.evidence.start, r.evidence.end]]] : []);
        const chosenSet = sets[alternative] || sets[0] || [];
        const chosenPart = chosenSet[part] || chosenSet[0];
        let start = 0, end = total;
        if (evidenceView && chosenPart) { start = Math.max(0, chosenPart[0] - 180); end = Math.min(total, chosenPart[1] + 240); }
        else if (evidenceView && r.answerable === false) end = Math.min(total, 800);
        else if (view === "changes" && current) { start = isOld ? current.old_start : current.new_start; end = isOld ? current.old_end : current.new_end; }
        // Avoid cutting the visible context halfway through a sentence or a word.
        if (view !== "full") {
          const chars = Array.from(r.text), left = Math.max(0, start - 200), right = Math.min(total, end + 200);
          while (start > left && !/[.!?。！？\n]/.test(chars[start - 1])) start--;
          while (start > 0 && /\w/.test(chars[start - 1]) && /\w/.test(chars[start])) start--;
          while (start < end && /\s/.test(chars[start])) start++;
          while (end < right && !/[.!?。！？\n]/.test(chars[end - 1])) end++;
          while (end < total && /\w/.test(chars[end - 1]) && /\w/.test(chars[end])) end++;
        }
        const edits = view === "full" ? groups.flatMap(g => g.changes) : current?.changes || [];
        const ranges = evidenceView ? chosenSet.map(([start, end]) => ({ start, end })) : edits.map(c => ({ start: isOld ? c.old_start : c.new_start, end: isOld ? c.old_end : c.new_end }));
        const active = task.kind === "revision" || r.id === record.id;
        return <article className={`text-version ${active ? "active-version" : "reference-version"}`} key={r.id}>
          <header><div><b>{isOld ? "旧版" : "新版"}</b><span>{r.version_label}</span></div>
            {task.kind === "evidence" && <strong>{active ? "本项核对这一版" : "另一版供对照"}</strong>}
            <div className="source-links"><a href={r.source_url} target="_blank" rel="noopener noreferrer">历史原页 <ArrowUpRight size={12} /></a><a href={new URL(r.source_file || "", new URL(".", location.href)).pathname} target="_blank" rel="noopener noreferrer">本地正文</a></div>
          </header>
          <div className="pair-prose" aria-label={isOld ? "旧版正文" : "新版正文"}>
            {r.answerable === false && <p className="absence-note">本版没有标注正例依据。下方为{view === "full" ? "全文" : "阅读片段"}，不能仅凭没有黄色高亮认定无答案。</p>}
            {marked(r.text, start, end, ranges, evidenceView ? "evidence" : isOld ? "removed-text" : "added-text")}
          </div>
        </article>;
      })}
    </div>
    <div className="column-foot">{location.pathname.startsWith("/supplement/") || location.pathname.startsWith("/next/") ? "每批最多 3 道题、6 个版本项。逐版核对答案与依据。" : "这是一小批试审材料。先完成第一篇的 3 项即可。"} 看不明白时，可以选“不确定”并留下原因。</div>
  </section>;
}
