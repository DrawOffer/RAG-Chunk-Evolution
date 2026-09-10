import { useEffect, useRef, useState } from "react";
import type { Draft, Mode, Packet, Review, SourceRecord } from "./lib/contracts";
import { answerDraft, answerOptions, answerReviewFormat, hasLegacyDecisions } from "./lib/answer-review";
import { simplified as s, sourceSlice } from "./lib/simplified";
import "./review-form.css";

type Batch = { directory: string; packet_id: string; tasks: number; topics: string[] };
type Collection = { batches: Batch[] };
type Session = { mode: Mode; packet_id: string; token: string; progress_scope: "shared"; review_formats?: string[] };
type Bundle = { mode: Mode; packet_id: string; progress_scope: "shared"; reviews: Review[] };
type LocalDraft = { draft: Draft; dirty: boolean; base_record_id: string | null };
const root = "/supplement/";
const prefixFor = (batch: Batch) => `${root}${batch.directory}/`;
const storageFor = (mode: Mode, packetId: string) => `review-shared-v1:${mode}:${packetId}:`;
const recordId = (review?: Review) => (review?.record_id as string | undefined) ?? null;
const errorText = (e: unknown) => e instanceof Error ? e.message : "暂时无法连接，请重试。";

function readLocal<T>(key: string): T | null {
  try { return JSON.parse(localStorage.getItem(key) || "null") as T | null; }
  catch { return null; }
}
class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}
async function get<T>(url: string, body?: unknown, token?: string): Promise<T> {
  const response = await fetch(url, {
    cache: "no-store",
    ...(body === undefined ? {} : { method: "POST", headers: {
      "Content-Type": "application/json", "X-Review-Token": token || "",
    }, body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new ApiError(response.status === 409
    ? "已有新的共享记录，请先载入最新记录再核对。"
    : "读取或保存失败，请重试；仍失败时请刷新页面。", response.status);
  return response.json() as Promise<T>;
}
function verifyBundle(bundle: Bundle, batch: Batch, mode?: Mode) {
  if (bundle.packet_id !== batch.packet_id || bundle.progress_scope !== "shared" ||
    !["human", "ui_test"].includes(bundle.mode) || (mode && bundle.mode !== mode) ||
    !Array.isArray(bundle.reviews)) throw new Error("材料和共享进度不一致，请刷新页面。");
}

export default function ReviewForm() {
  const [collection, setCollection] = useState<Collection | null>(null);
  const [batchIndex, setBatchIndex] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    (async () => {
      const data = await get<Collection>(root + "collection.json");
      if (!data.batches?.length || data.batches.some(b => !/^batch-\d+$/.test(b.directory)))
        throw new Error("材料目录不完整，请重新载入。");
      const requested = location.pathname.match(/\/supplement\/(batch-\d+)\//)?.[1];
      let selected = requested ? data.batches.findIndex(b => b.directory === requested) : -1;
      if (requested && selected < 0) throw new Error("没有找到这一组材料。");
      if (!requested) {
        const progress = await Promise.all(data.batches.map(async batch => {
          const bundle = await get<Bundle>(prefixFor(batch) + "api/reviews");
          verifyBundle(bundle, batch);
          return bundle;
        }));
        // Resume unsaved work before choosing the first unfinished group.
        selected = data.batches.findIndex((batch, i) => {
          const prefix = storageFor(progress[i].mode, batch.packet_id);
          for (let k = 0; k < localStorage.length; k++) {
            const key = localStorage.key(k)!;
            if (key.startsWith(prefix) && readLocal<LocalDraft>(key)?.dirty) return true;
          }
          return false;
        });
        if (selected < 0) selected = data.batches.findIndex((b, i) => progress[i].reviews.length < b.tasks);
        if (selected < 0) selected = data.batches.length - 1;
      }
      if (alive) { setBatchIndex(selected); setCollection(data); }
    })().catch(e => { if (alive) setError(errorText(e)); });
    return () => { alive = false; };
  }, []);
  return collection ? <BatchForm key={collection.batches[batchIndex].packet_id}
    collection={collection} batchIndex={batchIndex} /> : <main className="review-form startup">
    <h1>检查回答有没有依据</h1><p role="status">{error || "正在接着上次的进度…"}</p>
    {error && <button onClick={() => location.reload()}>重新载入</button>}
  </main>;
}

function BatchForm({ collection, batchIndex }: { collection: Collection; batchIndex: number }) {
  const batch = collection.batches[batchIndex], prefix = prefixFor(batch);
  const [packet, setPacket] = useState<Packet | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [reviews, setReviews] = useState<Record<string, Review>>({});
  const [drafts, setDrafts] = useState<Record<string, LocalDraft>>({});
  const [index, setIndex] = useState(0);
  const [finished, setFinished] = useState(false);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const savingLock = useRef(false), syncSequence = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const storage = session ? storageFor(session.mode, batch.packet_id) : "";

  function putLocal(key: string, value: unknown) {
    try { localStorage.setItem(key, JSON.stringify(value)); }
    catch { setNotice("浏览器无法保留草稿，请及时保存这一项。"); }
  }
  useEffect(() => {
    let alive = true;
    (async () => {
      const [p, info, bundle] = await Promise.all([
        get<Packet>(prefix + "packet.json"), get<Session>(prefix + "api/session"),
        get<Bundle>(prefix + "api/reviews"),
      ]);
      verifyBundle(bundle, batch, info.mode);
      if (!info.review_formats?.includes(answerReviewFormat))
        throw new Error("保存服务需要更新到新版表单，请重启项目的 review_server.py。");
      if (info.packet_id !== batch.packet_id || info.progress_scope !== "shared" ||
        p.packet_id !== batch.packet_id || !p.tasks?.length || p.tasks.length > 6 ||
        p.tasks.some(t => t.kind !== "evidence" || !p.records.some(r => r.id === t.record_id && r.source_type === "text")))
        throw new Error("这组材料不适用于当前表单。");
      if (!alive) return;
      const key = storageFor(info.mode, batch.packet_id);
      const cached: Record<string, LocalDraft> = {};
      for (const task of p.tasks) {
        const candidate = readLocal<LocalDraft>(key + task.id);
        if (candidate?.dirty) {
          cached[task.id] = candidate;
          // Keep the original three-field draft; never turn it into an overall vote.
          if (hasLegacyDecisions(candidate.draft)) {
            const archive = `review-legacy-draft-archive-v1:${info.mode}:${batch.packet_id}:${task.id}`;
            if (!readLocal(archive)) putLocal(archive, candidate);
          }
        }
      }
      const saved = Object.fromEntries(bundle.reviews.map(row => [row.task_id, row]));
      const firstDraft = p.tasks.findIndex(t => cached[t.id]);
      const pending = p.tasks.findIndex(t => !saved[t.id]);
      setIndex(firstDraft >= 0 ? firstDraft : Math.max(0, pending));
      setFinished(firstDraft < 0 && pending < 0);
      setDrafts(cached); setReviews(saved); setSession(info); setPacket(p);
    })().catch(e => { if (alive) setNotice(errorText(e)); });
    return () => { alive = false; syncSequence.current++; };
  }, []);

  async function refresh() {
    const sequence = ++syncSequence.current;
    const bundle = await get<Bundle>(prefix + "api/reviews");
    verifyBundle(bundle, batch, session?.mode);
    if (sequence === syncSequence.current)
      setReviews(Object.fromEntries(bundle.reviews.map(row => [row.task_id, row])));
  }
  useEffect(() => {
    if (!session) return;
    let alive = true;
    const sync = () => {
      if (alive && !savingLock.current) void refresh().catch(() => {
        if (alive) setNotice("共享进度暂时无法同步，草稿仍保留在本机。");
      });
    };
    const timer = window.setInterval(sync, 3000);
    window.addEventListener("focus", sync);
    return () => { alive = false; clearInterval(timer); window.removeEventListener("focus", sync); syncSequence.current++; };
  }, [session]);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [index, finished, packet]);

  if (!packet || !session) return <main className="review-form startup"><h1>检查回答有没有依据</h1>
    <p role="status">{notice || "正在载入这一组…"}</p>
    {notice && <button onClick={() => location.reload()}>重新载入</button>}</main>;
  const task = packet.tasks[index], record = packet.records.find(r => r.id === task.record_id)!;
  const previous = drafts[task.id]?.draft || reviews[task.id];
  const draft = answerDraft(previous);
  const dirty = drafts[task.id]?.dirty ?? false;
  const currentId = recordId(reviews[task.id]);
  const stale = dirty && drafts[task.id].base_record_id !== currentId;
  const done = packet.tasks.filter(t => reviews[t.id]).length;
  const flagged = packet.tasks.filter(t => reviews[t.id] && reviews[t.id].status !== "checked").length;
  const absent = record.answerable === false;
  const options = answerOptions(absent);
  const fullInspected = draft.inspected_text_sections.includes("full");
  const verdict = draft.decisions.answer_verdict;

  function change(patch: Partial<Draft>) {
    const next: LocalDraft = { draft: { ...draft, ...patch }, dirty: true,
      base_record_id: dirty ? drafts[task.id].base_record_id : currentId };
    setDrafts(prev => ({ ...prev, [task.id]: next }));
    putLocal(storage + task.id, next);
  }
  function navigate(next: number) {
    if (savingLock.current) return;
    setIndex(next); setFinished(false); setNotice("");
    putLocal(storage + "position", next);
  }
  async function save() {
    if (savingLock.current) return;
    if (!verdict) {
      setNotice("请选一个结果；没把握可以选“我还拿不准”。"); return;
    }
    if (absent && verdict === "yes" && !fullInspected) {
      setNotice("请先展开并核查本版全文，再确认确实缺少依据。"); return;
    }
    savingLock.current = true; setSaving(true); syncSequence.current++;
    try {
      const row = await get<Review>(prefix + "api/reviews", {
        ...draft, confirmed: true, task_id: task.id, packet_id: batch.packet_id, mode: session!.mode,
        inspected_text_sections: [...new Set([...draft.inspected_text_sections, "evidence"])],
        base_record_id: dirty ? drafts[task.id].base_record_id : currentId,
      }, session!.token);
      const updated = { ...reviews, [task.id]: row };
      setReviews(updated);
      setDrafts(prev => { const copy = { ...prev }; delete copy[task.id]; return copy; });
      putLocal(storage + task.id, { draft: row, dirty: false, base_record_id: recordId(row) });
      setNotice("上一项已保存。现在看这一份。");
      const remaining = packet!.tasks.filter(t => t.id !== task.id && (!updated[t.id] || drafts[t.id]?.dirty));
      if (!remaining.length) setFinished(true);
      else {
        const next = index + 1 < packet!.tasks.length ? index + 1 : packet!.tasks.findIndex(t => remaining.some(r => r.id === t.id));
        setIndex(next); putLocal(storage + "position", next);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) await refresh().catch(() => {});
      setNotice("未保存：" + errorText(e) + " 你的填写内容仍保留。");
    } finally { savingLock.current = false; setSaving(false); }
  }
  function loadLatest() {
    setDrafts(prev => { const copy = { ...prev }; delete copy[task.id]; return copy; });
    putLocal(storage + task.id, { draft: reviews[task.id], dirty: false, base_record_id: currentId });
    setNotice("已载入最新记录，请核对后再保存。");
  }
  return <main className="review-form" lang="zh-CN">
    <header className="rf-header"><h1>检查回答有没有依据</h1>
      <span className="rf-count">本组已填 {done} / {packet.tasks.length}</span></header>
    <progress aria-label="本组保存进度" max={packet.tasks.length} value={done} />
    {session.mode === "ui_test" && <p className="rf-test">界面测试模式 · 不计入人工记录</p>}
    {finished ? <section className="rf-card rf-done">
      <h2 ref={heading} tabIndex={-1}>这一组已填完</h2>
      <p>{packet.tasks.length} 项意见已保存。{flagged > 0 ? `其中 ${flagged} 项保留了疑点，后面会据此处理。` : "可以先休息，下次接着填。"}</p>
      <div className="rf-actions"><button onClick={() => navigate(0)}>查看本组记录</button>
        {batchIndex + 1 < collection.batches.length && <a className="rf-primary" href={prefixFor(collection.batches[batchIndex + 1]) + "?manual=1"}>继续下一组</a>}</div>
      <details className="rf-other-groups"><summary>查看其他组的记录</summary>
        <select aria-label="选择组别" value={batch.directory} onChange={e => location.assign(root + e.target.value + "/?manual=1")}>
          {collection.batches.map((b, i) => <option key={b.directory} value={b.directory}>第 {i + 1} 组 · {b.topics.map(s).join("、")}</option>)}</select></details>
    </section> : <form className="rf-card" onSubmit={e => { e.preventDefault(); void save(); }}>
      <div className="rf-item-heading"><span>第 {index + 1} / {packet.tasks.length} 项</span>
        <span>{dirty ? "有未保存的填写" : reviews[task.id] ? "已保存，可修改" : "尚未填写"}</span></div>
      <h2 className="rf-topic" ref={heading} tabIndex={-1}>{s(record.topic)} · {record.version_id === "1" ? "旧版" : "新版"}</h2>
      <p className="rf-guide">{absent
        ? "这一份要确认：原文是不是缺少回答问题的信息。请查过全文，再选一个结果。"
        : "读原文，看看它能不能支持下面这份回答。最后选一个结果，就完成了。"}</p>
      <div key={task.id} className="rf-reading">
        <section className="rf-step"><h3><span>1</span> 先看问题和回答</h3>
          <p className="rf-question">{s(record.question_zh || record.query_text)}</p>
          <div className="rf-answer"><span>{absent ? "待检查的判断" : "待检查的回答"}</span>
            <p>{s(record.answer_zh || record.answer_draft)}</p></div>
        </section>
        <section className="rf-step"><h3><span>2</span> {absent ? "打开全文，找一找" : "对照这段原文"}</h3>
          {absent ? <p className="rf-task-hint">问题有几部分，就要找几部分的信息。只找到一部分，也算不能完整回答。</p>
            : <Evidence record={record} />}
          <details className="rf-full" onToggle={e => {
            if (e.currentTarget.open && !fullInspected)
              change({ inspected_text_sections: [...draft.inspected_text_sections, "full"] });
          }}><summary>{absent ? "打开本版全文" : "上下文不够？展开全文"}</summary>
            <p className="rf-hint">{s(record.topic)} · {record.version_id === "1" ? "旧版" : "新版"} · {s(record.version_label || "")}</p>
            {absent && record.absence_search && record.absence_search.terms.length > 0 && <p className="rf-search-hint">可留意这些词：{record.absence_search.terms.map(s).join("、")}。也看看是否有其他说法。</p>}
            <div className="rf-full-text" tabIndex={0}>{s(record.text)}</div>
            {record.source_url && <a href={record.source_url} target="_blank" rel="noreferrer">查看维基来源</a>}
          </details>
        </section>
      </div>
      <section className="rf-step rf-judgments"><h3><span>3</span> 选一个结果</h3>
        {hasLegacyDecisions(previous) && <details className="rf-legacy"><summary>之前的三项填写已保留</summary>
          <p>旧表单的三个判断不会自动合成新结论；本次只需选择一个整体结果。</p>
          <p>{[["source_match", "来源"], ["sufficiency", "依据"], ["answer_accuracy", "答案"]].map(([key, name]) => `${name}：${({ yes: "是", issue: "有问题", unsure: "不确定" })[previous!.decisions[key]] || "未填"}`).join("；")}</p>
        </details>}
        <fieldset disabled={saving}><legend className="rf-sr-only">{absent ? "原文确实缺少回答所需的信息吗？" : "原文能支持这份回答吗？"}</legend>
          <div className="rf-options">{options.map(option => <label key={option.value}>
            <input type="radio" name="answer_verdict" value={option.value} checked={verdict === option.value}
              disabled={absent && option.value === "yes" && !fullInspected}
              onChange={() => change({ decisions: { answer_verdict: option.value } })} required />
            <span><strong>{option.label}</strong><small>{absent && option.value === "yes" && !fullInspected ? "先打开上面的全文，核查后再选这一项。" : option.hint}</small></span>
          </label>)}</div>
        </fieldset>
        {(verdict === "issue" || verdict === "unsure" || draft.note) && <div className="rf-note-wrap">
          <label className="rf-note" htmlFor="review-note">哪里有问题或拿不准？<span>（选填）</span></label>
          <textarea id="review-note" rows={2} maxLength={10000} value={s(draft.note)} disabled={saving}
            placeholder={absent ? "例如：后半段其实提到了提出者。说不清可以留空。" : "例如：原文没有提到回答里的年份。说不清可以留空。"}
            onChange={e => change({ note: s(e.target.value) })} />
        </div>}
      </section>
      {stale && <div className="rf-conflict" role="alert"><p>这一项已有新的共享记录，你的未保存内容仍保留。</p>
        <p>最新判断：{options.find(option => option.value === reviews[task.id]?.decisions.answer_verdict)?.label || "旧表单记录"}</p>
        {reviews[task.id]?.note && <p>最新备注：{s(reviews[task.id].note)}</p>}
        <button type="button" onClick={loadLatest}>放下当前草稿，载入最新记录</button></div>}
      <p className="rf-status" role="status">{notice}</p>
      <div className="rf-actions"><button type="button" disabled={index === 0 || saving} onClick={() => navigate(index - 1)}>上一项</button>
        <button className="rf-primary" disabled={saving || stale} type="submit">{saving ? "正在保存…" : index === packet.tasks.length - 1 ? "保存，完成这一组" : "保存，继续下一份"}</button></div>
    </form>}
  </main>;
}

function Evidence({ record }: { record: SourceRecord }) {
  const [group, setGroup] = useState(0);
  const sets = record.evidence_sets?.length ? record.evidence_sets : record.evidence ? [[[record.evidence.start, record.evidence.end]]] : [];
  const selected = sets[group] || [];
  return <div className="rf-evidence">
    {sets.length > 1 && <label>可用引文组 <select value={group} onChange={e => setGroup(Number(e.target.value))}>
      {sets.map((_, i) => <option key={i} value={i}>第 {i + 1} 组（任选一组核对）</option>)}</select></label>}
    {selected.length > 1 && <p className="rf-hint">下面 {selected.length} 段要合起来看。</p>}
    {selected.map(([start, end], i) => <blockquote key={`${start}:${end}`}>
      {selected.length > 1 && <span className="rf-quote-number">第 {i + 1} 段</span>}
      <mark>{sourceSlice(record.text, start, end)}</mark>
    </blockquote>)}
    {!selected.length && <p>未标出引文，请展开全文核查。</p>}
  </div>;
}
