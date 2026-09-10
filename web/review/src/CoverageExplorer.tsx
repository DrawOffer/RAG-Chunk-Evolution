import { useEffect, useMemo, useState } from "react";
import "./coverage.css";

type Result = {
  method: string; status: string; error?: string; recompute_input_fraction?: number | null;
  miss_input_tokens_estimated?: number; full_new_input_tokens_estimated?: number;
  new_chunks?: number; new_chunk_tokens?: { p10: number | null; p50: number | null; p90: number | null };
};
type Case = {
  id: string; title: string; topic: string; language: string; document_id: string;
  cohort: string; operation?: string; position?: string; requested_fraction?: number;
  size_band: string; atom_edit_fraction: number | null; display_type: string;
  source_tokens: number[]; source_urls: string[]; old_revision?: number; new_revision?: number;
  change_group_count: number; results: Result[]; revert_or_disruption_hint?: boolean;
  comment?: string; exclusion_reason?: string;
};
type Change = { old_start: number; old_end: number; new_start: number; new_end: number };
type Group = Change & { changes: Change[] };
type Detail = Case & { old_text: string; new_text: string; change_groups: Group[] };
type Coverage = { cases: Case[]; independent_documents: number; counts_by_cohort: Record<string, number>;
  excluded: Case[]; acquisition_failures: { title: string; error: string }[]; calibration_note?: string };
const COHORTS: Record<string, string> = { natural: "真实修订", controlled: "人为编辑", no_op: "无编辑对照" };
const SIZES: Record<string, string> = { small: "小 · ≤5%", medium: "中 · 5–20%", large: "大 · 20–50%", extreme: "特大 · >50%", zero: "文字量零变化", undefined: "无法计算" };
const TYPES: Record<string, string> = { insert: "新增", delete: "删除", replace: "替换", move: "移动文字块", duplicate: "复制文字块", mixed: "改写 / 混合", multi_location: "多处新增", format_only: "空白格式变化", full_replace: "全文替换", empty_new: "清空新版", no_op: "完全不改" };
const POSITIONS: Record<string, string> = { head: "开头", middle: "中间", tail: "结尾", multiple: "多处", all: "全文" };
const METHODS: Record<string, string> = { fixed: "固定长度", recursive: "递归切分", steadlith_projected: "CDC · Steadlith 原文适配" };
const percent = (value?: number | null) => value == null ? "NA" : `${(value * 100).toFixed(1)}%`;
const typeOf = (row: Case) => row.operation || row.display_type;
function Filter({ label, value, set, options }: { label: string; value: string; set: (value: string) => void; options: Record<string, string> }) {
  return <label>{label}<select aria-label={label} value={value} onChange={e => set(e.target.value)}><option value="all">全部</option>{Object.entries(options).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>;
}
function Marked({ text, group, side, full }: { text: string; group?: Group; side: "old" | "new"; full: boolean }) {
  const chars = Array.from(text);
  const start = full || !group ? 0 : group[`${side}_start`];
  const end = full || !group ? chars.length : group[`${side}_end`];
  const changes = (group?.changes || []).filter(c => c[`${side}_end`] > c[`${side}_start`]);
  const cuts = [...new Set([start, end, ...changes.flatMap(c => [c[`${side}_start`], c[`${side}_end`]])])].filter(p => p >= start && p <= end).sort((a,b) => a-b);
  return <div className="coverage-prose">{!text && <em>这一版正文为空。</em>}{start > 0 && <span className="coverage-ellipsis">… 前文收起 …</span>}{cuts.slice(0,-1).map((a,i) => {
    const b = cuts[i+1], changed = changes.some(c => c[`${side}_start`] <= a && c[`${side}_end`] >= b);
    return changed ? <mark key={a} className={side === "old" ? "coverage-removed" : "coverage-added"}>{chars.slice(a,b).join("")}</mark> : <span key={a}>{chars.slice(a,b).join("")}</span>;
  })}{end < chars.length && <span className="coverage-ellipsis">… 后文收起 …</span>}</div>;
}

export default function CoverageExplorer() {
  const [data, setData] = useState<Coverage | null>(null), [error, setError] = useState("");
  const [notes, setNotes] = useState<Record<string, { note: string }>>({});
  const [cohort, setCohort] = useState("natural"), [language, setLanguage] = useState("all"), [size, setSize] = useState("all");
  const [type, setType] = useState("all"), [position, setPosition] = useState("all"), [search, setSearch] = useState("");
  const [selected, setSelected] = useState(""), [detail, setDetail] = useState<Detail | null>(null), [detailError, setDetailError] = useState("");
  const [groupIndex, setGroupIndex] = useState(0), [full, setFull] = useState(false);
  useEffect(() => {
    fetch("/coverage/coverage.json", { cache: "no-store" }).then(async r => {
      if (!r.ok) throw new Error("这个材料包还没有覆盖测试结果。请用附带 coverage 的新版材料包启动服务。");
      const value = await r.json();
      if (value.schema !== "revision_coverage_results_v1") throw new Error("测试结果格式不正确。");
      setData(value);
      const preferred = value.cases.filter((c: Case) => c.cohort === "natural" && c.language === "zh")
        .sort((a: Case,b: Case) => (b.atom_edit_fraction || 0) - (a.atom_edit_fraction || 0))[0];
      if (preferred) setSelected(preferred.id);
    }).catch(e => setError(e.message));
    fetch("/coverage/notes.json").then(r => r.ok ? r.json() : null)
      .then(value => {if(value?.cases) setNotes(value.cases);}).catch(() => {});
  }, []);
  const filtered = useMemo(() => (data?.cases || []).filter(row =>
    (cohort === "all" || row.cohort === cohort) && (language === "all" || row.language === language) &&
    (size === "all" || row.size_band === size) && (type === "all" || typeOf(row) === type) &&
    (position === "all" || row.position === position) && `${row.title} ${row.topic}`.toLowerCase().includes(search.toLowerCase())
  ).sort((a,b) => (b.atom_edit_fraction || 0) - (a.atom_edit_fraction || 0) || a.id.localeCompare(b.id)), [data,cohort,language,size,type,position,search]);
  const activeId = filtered.some(c => c.id === selected) ? selected : filtered[0]?.id;
  useEffect(() => {
    setDetail(null); setDetailError(""); setGroupIndex(0); setFull(false);
    if (!activeId) return;
    const controller = new AbortController();
    fetch(`/coverage/cases/${encodeURIComponent(activeId)}.json`, { signal: controller.signal }).then(async r => {
      if (!r.ok) throw new Error("这一例的原文暂时无法载入。");
      const value: Detail = await r.json();
      if (value.id !== activeId) throw new Error("案例身份不一致。");
      setDetail(value);
    }).catch(e => { if (e.name !== "AbortError") setDetailError(e.message); });
    return () => controller.abort();
  }, [activeId]);
  const group = detail?.change_groups[groupIndex];
  const reset = () => { setCohort("all"); setLanguage("all"); setSize("all"); setType("all"); setPosition("all"); setSearch(""); };
  return <div className="coverage-app">
    <header className="coverage-header"><a href="/?view=study">← 返回研究进度</a><span>Chunk Evolution · 开发测试</span></header>
    <main className="coverage-main">
      <div className="coverage-intro"><div><p className="coverage-eyebrow">数据覆盖与切分结果</p><h1>不同的改法，影响有多大？</h1><p>先选一种情况，再看新旧文字和三种切法的预计重算量。大改动排在前面。</p></div><div className="coverage-status">旧开发材料 · 切分检查<br/><strong>新文章的检索结果见研究进度</strong></div></div>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p>正在载入测试结果…</p>}
      {data && <>
        <section className="coverage-stats" aria-label="案例数量">
          {Object.entries(COHORTS).map(([key,name]) => <button key={key} onClick={() => {reset(); setCohort(key);}} aria-pressed={cohort === key}><strong>{data.counts_by_cohort[key] || 0}</strong><span>{name}</span></button>)}
          <div><strong>{data.independent_documents}</strong><span>原始文章 · 案例数不等于文章数</span></div>
        </section>
        <details className="coverage-caveats"><summary>覆盖到了哪些情况，还有哪些缺口？</summary>
          <p>人为编辑测试开头、中间、结尾，操作块长度为旧文的 1%、10%、30%、60%。这里的“改动比例”按字词增删粗算，移动也可能显示为增删，空白变化可能显示为 0；它不是正式研究编辑量。</p>
          <div className="coverage-table-wrap"><table><caption>真实修订覆盖 · 空格为零，不用人为编辑补充数量</caption><thead><tr><th>语言</th>{["small","medium","large","extreme"].map(s => <th key={s}>{SIZES[s]}</th>)}</tr></thead><tbody>{["zh","en"].map(lang => <tr key={lang}><th>{lang === "zh" ? "中文" : "英文"}</th>{["small","medium","large","extreme"].map(s => <td key={s}>{data.cases.filter(c => c.cohort === "natural" && c.language === lang && c.size_band === s).length}</td>)}</tr>)}</tbody></table></div>
          <p>仍只覆盖百科正文，不含图片与表格，也没有可靠保留公式结构。个别文章混入了转成普通文字的公式，需要另作来源质量检查；自然样本尚未经人工质量审核。两种语言的长度与编辑分布不同，不能把结果差异直接归因于语言。</p>
          <p>未纳入的来源候选：{data.excluded.length} 对；最终获取失败：{data.acquisition_failures.length} 对。小于原定正文门槛或没有正文变化的候选不会凑进真实修订数量。</p>
          {data.excluded.length > 0 && <ul>{data.excluded.map((c,i) => <li key={i}>{c.title} · {c.old_revision} → {c.new_revision}：{c.exclusion_reason === "below_1024_tokens" ? "至少一版正文不足 1024 个计数单位" : "正文没有变化"}</li>)}</ul>}
          {data.acquisition_failures.length > 0 && <p>获取失败：{data.acquisition_failures.map(c => c.title).join("、")}。详细错误保留在本地运行记录。</p>}
        </details>
        <section className="coverage-filters" aria-label="筛选案例">
          <Filter label="数据来源" value={cohort} set={setCohort} options={COHORTS}/><Filter label="语言" value={language} set={setLanguage} options={{zh:"中文",en:"英文"}}/>
          <Filter label="改动比例（粗算）" value={size} set={setSize} options={SIZES}/><Filter label="改动类型" value={type} set={setType} options={TYPES}/>
          <Filter label="操作位置（人为）" value={position} set={setPosition} options={POSITIONS}/><label>文章<input aria-label="文章" placeholder="搜索主题" value={search} onChange={e => setSearch(e.target.value)}/></label>
          <button onClick={reset}>清除筛选</button>
        </section>
        <div className="coverage-workspace">
          <aside className="coverage-list"><h2>符合条件 {filtered.length} 例</h2>{filtered.map(c => <button key={c.id} aria-pressed={c.id === activeId} onClick={() => setSelected(c.id)}>
            <span className="coverage-case-title">{c.topic}<b>{percent(c.atom_edit_fraction)}</b></span><span>{c.language === "zh" ? "中文" : "英文"} · {TYPES[typeOf(c)] || typeOf(c)}{c.position && ` · ${POSITIONS[c.position]}`}</span>
            <small>{COHORTS[c.cohort]}{c.requested_fraction != null && ` · 操作块 ${percent(c.requested_fraction)}`}</small>
          </button>)}</aside>
          <section className="coverage-detail" aria-label="案例详情">
            {!activeId && <div className="coverage-empty"><h2>当前组合还没有案例</h2><p>这是覆盖缺口；可以改变条件，或清除筛选查看已有情况。</p><button onClick={reset}>查看全部案例</button></div>}
            {activeId && !detail && <p role={detailError ? "alert" : undefined}>{detailError || "正在载入这一例…"}</p>}
            {detail && <>
              <div className="coverage-detail-title"><div><span className="coverage-eyebrow">{COHORTS[detail.cohort]} · {detail.language === "zh" ? "中文" : "英文"}</span><h2>{detail.topic} <small>{detail.title}</small></h2><p>{TYPES[typeOf(detail)]} · 文字改动粗算 {percent(detail.atom_edit_fraction)}{detail.requested_fraction != null && ` · 操作块占旧文 ${percent(detail.requested_fraction)}`}</p></div></div>
              {detail.cohort === "natural" ? <p className="coverage-note">真实相邻版本 {detail.old_revision} → {detail.new_revision}。{detail.revert_or_disruption_hint ? "编辑记录提示可能涉及回退或破坏，需要核查后才能当作正常修订。" : "尚未完成人工来源审核。"}{detail.comment && <span> 编辑说明：{detail.comment}</span>}</p> : <p className="coverage-note">{detail.cohort === "no_op" ? "新旧文字完全相同，用来检查无编辑时是否仍然重算。" : "这是程序人为构造的文字测试，可能切在词或段落内部；不代表事实更新，也不计入真实修订。移动和复制按已知操作命名。"}</p>}
              {notes[detail.id] && <p className="coverage-note"><strong>已发现的来源问题：</strong>{notes[detail.id].note}</p>}
              <div className="coverage-table-wrap"><table className="coverage-results"><caption>预计重算输入量 · {data.calibration_note ? "使用独立校准参数，逐例保留实际块长" : "同一模型计数，尚未匹配实际块长"}</caption><thead><tr><th>切法</th><th>重算 / 全量输入</th><th>重算比例</th><th>新版块数</th><th>块长中位数</th></tr></thead><tbody>{detail.results.map(r => <tr key={r.method}><th>{METHODS[r.method]}</th>{r.status === "success" ? <><td>{r.miss_input_tokens_estimated} / {r.full_new_input_tokens_estimated}</td><td><strong>{percent(r.recompute_input_fraction)}</strong></td><td>{r.new_chunks}</td><td>{r.new_chunk_tokens?.p50 == null ? "NA" : r.new_chunk_tokens.p50.toFixed(0)}</td></> : <td colSpan={4}><strong className="coverage-failure">本例未通过适配检查</strong><details><summary>查看原因</summary><p>{r.error}</p></details></td>}</tr>)}</tbody></table></div>
              <p className="coverage-smallprint">输入量以模型处理的文字单位计数，包含特殊标记；只计算上一版不能复用的完整新块，重复输入只算一次。NA 表示没有有效分母。这里没有测耗时、费用或检索质量，也不能据此选出最佳方法。</p>
              <div className="coverage-diff-toolbar"><h3>新旧文字</h3><div><button disabled={groupIndex <= 0} onClick={() => setGroupIndex(i => i-1)}>上一处</button><span>{detail.change_groups.length ? `${groupIndex+1} / ${detail.change_groups.length} 处` : "无字节改动"}</span><button disabled={groupIndex >= detail.change_groups.length-1} onClick={() => setGroupIndex(i => i+1)}>下一处</button><button aria-pressed={full} onClick={() => setFull(v => !v)}>{full ? "收起全文" : "展开全文"}</button></div></div>
              <p className="coverage-smallprint">红色为删去，绿色为加入；默认只看当前改动附近。高亮用于阅读，不能当作正式对齐答案。</p>
              <div className="coverage-diff">{(["old","new"] as const).map((side,i) => <article key={side}><header><b>{i === 0 ? "旧版" : "新版"}</b><span>{detail.source_tokens[i]} 个计数单位</span>{detail.source_urls[i] && <a href={detail.source_urls[i]} target="_blank" rel="noreferrer">原站版本 ↗</a>}</header><Marked text={detail[`${side}_text`]} group={group} side={side} full={full}/></article>)}</div>
            </>}
          </section>
        </div>
      </>}
    </main>
  </div>;
}
