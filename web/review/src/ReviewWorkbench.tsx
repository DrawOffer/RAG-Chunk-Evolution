"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  FIELDS,
  ABSENCE_FIELDS,
  blankDraft,
  type Draft,
  type Review,
  type Choice,
  type Mode,
  type Packet,
} from "@/lib/contracts";
import { Button } from "@/components/ui/button";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Checkbox } from "@/components/ui/checkbox";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectValue,
  SelectItem,
} from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetTitle,
  SheetHeader,
  SheetDescription,
} from "@/components/ui/sheet";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import TextReading from "./TextReading";
import { Progress } from "@/components/ui/progress";
import {
  BookOpen,
  List,
  ChevronLeft,
  ChevronRight,
  ArrowUpRight,
  HelpCircle,
  CheckCheck,
  Check,
  Circle,
  AlertCircle,
  Search,
  Download,
  Upload,
  ZoomIn,
  ZoomOut,
  CloudCheck,
  LoaderCircle,
} from "lucide-react";
type Session = {
  mode: Mode;
  packet_id: string;
  token: string;
  progress_scope: "shared";
};
type LocalDraft = { draft: Draft; dirty: boolean; base_record_id: string | null };
const CHOICES = [
  ["yes", "是"],
  ["issue", "有问题"],
  ["unsure", "不确定"],
] as const;

function message(error: unknown) {
  return error instanceof Error ? error.message : "操作未完成，请重试。";
}
type Bundle = {
  schema: string;
  mode: Mode;
  packet_id: string;
  progress_scope: "shared";
  reviews: Review[];
};
type ImportResult = { added: number; unchanged: number; conflicts: string[] };
class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}
async function api<T = Bundle>(path: string, body?: unknown, token?: string): Promise<T> {
  const prefix = new URL(".", location.href).pathname.replace(/\/$/, "");
  const response = await fetch(prefix + path, {
    cache: "no-store",
    ...(body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Review-Token": token || "" },
          body: JSON.stringify(body),
        }),
  });
  let result: T & { error?: string };
  try {
    result = (await response.json()) as T & { error?: string };
  } catch {
    throw new Error("保存服务暂时不可用，请保留草稿。");
  }
  if (!response.ok) throw new ApiError(result.error || "操作未完成，请重试。", response.status);
  return result;
}
function readLocal<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}
function spans(
  text: string,
  start: number,
  end: number,
  evidence: { start: number; end: number },
  search: string,
): ReactNode[] {
  const chars = Array.from(text),
    cuts = new Set([start, end]);
  const marks = [
    { start: Math.max(start, evidence.start), end: Math.min(end, evidence.end), kind: "evidence" },
  ];
  if (search) {
    let at = 0;
    while ((at = text.indexOf(search, at)) !== -1) {
      const a = Array.from(text.slice(0, at)).length;
      marks.push({ start: a, end: a + Array.from(search).length, kind: "search-hit" });
      at += search.length;
    }
  }
  const active = marks.filter((m) => m.start >= start && m.end <= end && m.start < m.end);
  active.forEach((m) => {
    cuts.add(m.start);
    cuts.add(m.end);
  });
  const points = [...cuts].sort((a, b) => a - b);
  return points.slice(0, -1).map((a, i) => {
    const b = points[i + 1],
      match = active.filter((m) => m.start <= a && m.end >= b).at(-1),
      s = chars.slice(a, b).join("");
    return match ? (
      <mark key={a} className={match.kind}>
        {s}
      </mark>
    ) : (
      <span key={a}>{s}</span>
    );
  });
}
export default function ReviewWorkbench({ packet }: { packet: Packet }) {
  const records = new Map(packet.records.map((r) => [r.id, r]));
  const [index, setIndex] = useState(0),
    [reviews, setReviews] = useState<Record<string, Review>>({}),
    [session, setSession] = useState<Session | null>(null);
  const [drafts, setDrafts] = useState<Record<string, LocalDraft>>({}),
    [loaded, setLoaded] = useState(false),
    [saving, setSaving] = useState(false),
    [notice, setNotice] = useState("");
  const [directory, setDirectory] = useState(false),
    [help, setHelp] = useState(false),
    [segment, setSegment] = useState("evidence"),
    [page, setPage] = useState(1),
    [zoom, setZoom] = useState(100);
  const [search, setSearch] = useState(""),
    [searchTerm, setSearchTerm] = useState(""),
    [filter, setFilter] = useState("all"),
    [languageFilter, setLanguageFilter] = useState("all");
  const bilingual = new Set(packet.records.map(r => r.language).filter(Boolean)).size > 1;
  const fileRef = useRef<HTMLInputElement>(null),
    pdfRef = useRef<HTMLDivElement>(null),
    textRef = useRef<HTMLDivElement>(null),
    seenPages = useRef(new Set<number>()),
    seenSections = useRef(new Set<string>());
  const savingLock = useRef(false);
  const syncSequence = useRef(0);
  const task = packet.tasks[index],
    r = records.get(task.record_id)!,
    fields = task.kind === "evidence" && r.answerable === false ? ABSENCE_FIELDS : FIELDS[task.kind as keyof typeof FIELDS];
  const draft = drafts[task.id]?.draft || reviews[task.id] || blankDraft(),
    dirty = drafts[task.id]?.dirty ?? false;
  const done = Object.keys(reviews).length,
    flags = Object.values(reviews).filter((r) => r.status !== "checked").length;
  const storagePrefix = session
    ? `review-shared-v1:${session.mode}:${packet.packet_id}:`
    : "";
  const currentRecordId = (reviews[task.id]?.record_id as string | undefined) ?? null;
  const staleDraft = dirty && drafts[task.id]?.base_record_id !== currentRecordId;
  const putLocal = (key: string, value: unknown) => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      setNotice("浏览器无法保留草稿，请及时保存本项。");
    }
  };
  async function syncReviews() {
    const request = ++syncSequence.current;
    const bundle = await api("/api/reviews");
    if (bundle.packet_id !== packet.packet_id || bundle.progress_scope !== "shared") {
      throw new Error("共享进度服务与当前材料不一致，请刷新。");
    }
    if (request === syncSequence.current) {
      setReviews(Object.fromEntries(bundle.reviews.map(row => [row.task_id, row])));
    }
    return bundle;
  }
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const info = await api<Session>("/api/session");
        if (info.packet_id !== packet.packet_id || info.progress_scope !== "shared") {
          throw new Error("请使用当前版本的共享进度服务。");
        }
        const bundle = await api("/api/reviews");
        if (!alive) return;
        setSession(info);
        setReviews(Object.fromEntries(bundle.reviews.map(row => [row.task_id, row])));
        const prefix = `review-shared-v1:${info.mode}:${packet.packet_id}:`;
        // Preserve this browser's unsaved drafts from the previous named interface.
        const prior = readLocal<string>(`review-v1:${info.mode}:${packet.packet_id}:_profile:active-reviewer`);
        const legacy = prior ? `review-focus-v1:${info.mode}:${packet.packet_id}:${prior}:` : "";
        const oldest = prior ? `review-v1:${info.mode}:${packet.packet_id}:${prior}:` : "";
        const cached: Record<string, LocalDraft> = {};
        for (const t of packet.tasks) {
          const shared = readLocal<LocalDraft>(prefix + t.id);
          const previous = legacy ? readLocal<LocalDraft>(legacy + t.id) : null;
          const original = oldest ? readLocal<Draft & { dirty?: boolean }>(oldest + t.id) : null;
          const candidate = shared || previous || (original?.dirty ? { draft: original, dirty: true, base_record_id: null } : null);
          if (candidate?.dirty) {
            cached[t.id] = { ...candidate, base_record_id: candidate.base_record_id ?? null };
            putLocal(prefix + t.id, cached[t.id]);
          }
        }
        setDrafts(cached);
        const previousPosition = readLocal<number>(prefix + "position") ?? (legacy ? readLocal<number>(legacy + "position") : null);
        const firstPending = packet.tasks.findIndex(t => !bundle.reviews.some(row => row.task_id === t.id));
        setIndex(Number.isInteger(previousPosition) && previousPosition! >= 0 && previousPosition! < packet.tasks.length
          ? previousPosition! : Math.max(0, firstPending));
        setLoaded(true);
      } catch (error) {
        if (alive) setNotice(message(error));
      }
    })();
    return () => { alive = false; syncSequence.current++; };
  }, []);
  useEffect(() => {
    if (!loaded) return;
    let disposed = false;
    const refresh = () => {
      if (!disposed && !savingLock.current) void syncReviews().catch(error => {
        if (!disposed) setNotice("进度同步暂时失败：" + message(error));
      });
    };
    const timer = window.setInterval(refresh, 3000);
    window.addEventListener("focus", refresh);
    return () => { disposed = true; window.clearInterval(timer); window.removeEventListener("focus", refresh); syncSequence.current++; };
  }, [loaded]);
  useEffect(() => {
    setSegment(task.kind === "evidence" ? "evidence" : "head");
    setPage(task.kind === "evidence" && r.evidence_pages.length ? r.evidence_pages[0] : 1);
    setSearch("");
    setSearchTerm("");
    seenPages.current = new Set(draft.inspected_pages);
    seenSections.current = new Set(draft.inspected_text_sections);
    seenSections.current.add(task.kind === "revision" ? "changes" : task.kind === "evidence" ? "evidence" : "head");
    if (storagePrefix) putLocal(storagePrefix + "position", index);
  }, [index, loaded, session?.mode]);
  useEffect(() => {
    if (pdfRef.current) {
      pdfRef.current.scrollTop = 0;
      pdfRef.current.scrollLeft = 0;
    }
  }, [page, index]);
  function change(patch: Partial<Draft>) {
    const next: LocalDraft = {
      draft: {
        ...draft,
        ...patch,
        inspected_pages: [...seenPages.current],
        inspected_text_sections: [...seenSections.current],
      },
      dirty: true,
      base_record_id: dirty ? drafts[task.id].base_record_id : currentRecordId,
    };
    setDrafts((prev) => ({ ...prev, [task.id]: next }));
    if (storagePrefix) putLocal(storagePrefix + task.id, next);
  }
  function navigate(next: number) {
    if (savingLock.current || next < 0 || next >= packet.tasks.length) return;
    setNotice("");
    setIndex(next);
    setDirectory(false);
  }
  function section(id: string) {
    setSegment(id);
    setSearchTerm("");
    seenSections.current.add(id);
    const pages = id === "evidence" ? r.evidence_pages : r.segments.find((s) => s.id === id)?.pages;
    if (pages?.length) setPage(pages[0]);
    if (textRef.current) textRef.current.scrollTop = 0;
  }
  async function save(next: boolean) {
    if (!loaded || !session) {
      setNotice("进度还未载入，请稍后重试或刷新页面。");
      return;
    }
    if (fields.some(([id]) => !draft.decisions[id])) {
      setNotice("还有判断未填写；看不准可以选“不确定”。");
      return;
    }
    if (!draft.confirmed) {
      setNotice("请勾选“我已核对当前版本”。");
      return;
    }
    if (savingLock.current) return;
    savingLock.current = true;
    syncSequence.current++;
    setSaving(true);
    const id = task.id;
    try {
      const payload = {
        ...draft,
        inspected_pages: [...seenPages.current],
        inspected_text_sections: [...seenSections.current],
        packet_id: packet.packet_id,
        mode: session.mode,
        task_id: id,
        base_record_id: dirty ? drafts[id].base_record_id : currentRecordId,
      };
      const row = await api<Review>(
        "/api/reviews",
        payload,
        session.token,
      );
      setReviews((prev) => ({ ...prev, [id]: row }));
      setDrafts((prev) => {
        const copy = { ...prev };
        delete copy[id];
        return copy;
      });
      putLocal(storagePrefix + id, { draft: row, dirty: false, base_record_id: row.record_id });
      setNotice(row.status === "checked" ? "已保存。" : "已保存，疑点已保留。");
      if (next && index < packet.tasks.length - 1) setIndex(index + 1);
      else if (next) setNotice("已保存本项。可在目录中查看未完成项和待核实项。");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) await syncReviews().catch(() => {});
      setNotice("未保存：" + message(e) + " 草稿仍保留。");
    } finally {
      savingLock.current = false;
      setSaving(false);
    }
  }
  async function exportReviews() {
    try {
      const bundle = await api("/api/export");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = `review-${session?.mode}-${packet.packet_id.slice(0, 8)}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice(`已导出 ${bundle.reviews.length} 项保存记录。未保存的草稿不包含在内。`);
    } catch (e) {
      setNotice(message(e));
    }
  }
  async function importReviews(file: File) {
    if (savingLock.current) return;
    savingLock.current = true;
    setSaving(true);
    try {
      if (file.size > 1_000_000) throw new Error("文件过大，请选择核对页导出的备份。");
      const result = await api<ImportResult>(
        "/api/import",
        JSON.parse(await file.text()),
        session?.token,
      );
      await syncReviews();
      setDirectory(false);
      setNotice(
        `新增 ${result.added} 项，相同 ${result.unchanged} 项，冲突 ${result.conflicts.length} 项。${result.conflicts.length ? "冲突保留本机记录：" + result.conflicts.join("、") : ""}`,
      );
    } catch (e) {
      setNotice("未完成导入：" + message(e));
    } finally {
      savingLock.current = false;
      setSaving(false);
    }
  }
  const bridge = useRef({ index, reviews, navigate });
  bridge.current = { index, reviews, navigate };
  useEffect(() => {
    const context = (
      document as Document & {
        modelContext?: { registerTool: (tool: unknown, options: unknown) => unknown };
      }
    ).modelContext;
    if (!context?.registerTool) return;
    const controller = new AbortController();
    const tools = [
      {
        name: "get_review_progress",
        description: "读取当前材料核对进度和待核实项目，不提供或改变人工判断。",
        inputSchema: { type: "object", properties: {}, additionalProperties: false },
        annotations: { readOnlyHint: true, untrustedContentHint: true },
        execute: (input: unknown) => {
          if (
            !input ||
            typeof input !== "object" ||
            Array.isArray(input) ||
            Object.keys(input).length
          )
            throw new Error("Expected an empty object");
          return {
            current_task: packet.tasks[bridge.current.index].id,
            saved: Object.keys(bridge.current.reviews).length,
            total: packet.tasks.length,
            followup: Object.values(bridge.current.reviews)
              .filter((r) => r.status !== "checked")
              .map((r) => r.task_id),
          };
        },
      },
      {
        name: "open_review_item",
        description: "切换到指定核对项供用户检查；不会填写、确认或保存人工意见。",
        inputSchema: {
          type: "object",
          properties: { task_id: { type: "string", enum: packet.tasks.map((t) => t.id) } },
          required: ["task_id"],
          additionalProperties: false,
        },
        annotations: { readOnlyHint: false, untrustedContentHint: false },
        execute: async (input: unknown) => {
          if (!input || typeof input !== "object" || Object.keys(input).length !== 1)
            throw new Error("Expected task_id");
          const next = packet.tasks.findIndex(
            (t) => t.id === (input as { task_id: string }).task_id,
          );
          if (next < 0 || savingLock.current) throw new Error("Unknown task or save in progress");
          bridge.current.navigate(next);
          await new Promise((resolve) =>
            requestAnimationFrame(() => requestAnimationFrame(resolve)),
          );
          return { task_id: packet.tasks[next].id, judgments_changed: false };
        },
      },
    ];
    for (const tool of tools) {
      try {
        Promise.resolve(context.registerTool(tool, { signal: controller.signal })).catch(() => {});
      } catch {}
    }
    return () => controller.abort();
  }, []);
  const isText = r.source_type === "text";
  const totalTasks = packet.tasks.length;
  const chars = Array.from(r.text);
  let start = 0,
    end = chars.length;
  if (segment === "evidence") {
    start = Math.max(0, (r.evidence?.start ?? 0) - 200);
    end = Math.min(chars.length, (r.evidence?.end ?? chars.length) + 650);
  } else {
    const s = r.segments.find((s) => s.id === segment);
    if (s) {
      start = s.start;
      end = s.end;
    }
  }
  const searchHits = searchTerm ? r.text.split(searchTerm).length - 1 : 0;
  const taskCaption = (t: typeof task) =>
    t.kind === "revision" ? "看看修改" : `${records.get(t.record_id)?.version_id === "1" ? "旧版" : "新版"}${t.kind === "evidence" ? "答案" : "正文"}`;
  return (
    <div className="review-app">
      <header className="app-header">
        <div className="brand">
          <BookOpen size={22} />
          <b>文档核对台</b>
          <span>Chunk Evolution</span>
        </div>
        <div className="header-progress">
          已保存 <b>{done}</b> / {totalTasks} 项
        </div>
        {session?.mode === "ui_test" && <span className="preview-badge">本地预览 · 测试记录</span>}
        <span className="shared-progress-label">共享进度</span>
        <a className="shared-progress-label" href="/?view=study">研究进度</a>
        {location.pathname.startsWith("/supplement/") && <a href="/supplement/">本轮审核目录</a>}
        <Button variant="ghost" size="sm" onClick={() => setHelp(true)}>
          <HelpCircle /> 怎么核对
        </Button>
      </header>
      {staleDraft && <div className="shared-conflict" role="alert">
        <span>这项已有新的保存记录。你的草稿仍保留，请载入最新记录后继续修改。</span>
        <Button size="sm" variant="outline" disabled={saving} onClick={() => {
          setDrafts(previous => { const copy = { ...previous }; delete copy[task.id]; return copy; });
          putLocal(storagePrefix + task.id, { draft: reviews[task.id], dirty: false, base_record_id: currentRecordId });
          setNotice("已载入最新保存记录。");
        }}>载入最新记录</Button>
      </div>}
      <nav className="taskbar" aria-label="当前核对项">
        <Button variant="outline" size="sm" onClick={() => setDirectory(true)}>
          <List /> 文章目录
        </Button>
        <div className="task-heading">
          <h1>{r.topic}</h1>
          <span>
            {bilingual && `${r.language === "zh" ? "中文" : "English"} · `}
            {r.version_id === "1" ? "旧版 v1" : "新版 v2"} ·{" "}
            {task.kind === "revision" ? "新旧修改" : task.kind === "evidence" ? "答案依据" : "正文来源"}
          </span>
        </div>
        <div className="task-nav">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="上一项"
            disabled={!index || saving}
            onClick={() => navigate(index - 1)}
          >
            <ChevronLeft />
          </Button>
          <span>{index + 1} / {totalTasks}</span>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="下一项"
            disabled={index === totalTasks - 1 || saving}
            onClick={() => navigate(index + 1)}
          >
            <ChevronRight />
          </Button>
        </div>
      </nav>
      {notice && (
        <div className="notice" role="status">
          <span>{notice}</span>
          <Button variant="ghost" size="sm" onClick={() => setNotice("")}>
            收起
          </Button>
        </div>
      )}
      <main className="workspace-grid">
        {isText ? <TextReading key={task.id} record={r} counterpart={records.get(r.counterpart_id!)!} task={task} inspect={(s) => seenSections.current.add(s)} /> : <>
        <section className="context-column">
          <div className="panel-caption">
            01 <b>{task.kind === "evidence" ? "问题与证据" : "正文抽查"}</b>
          </div>
          <div className="context-scroll" ref={textRef}>
            {task.kind === "evidence" ? (
              <div className="question-card">
                <span className="overline">这次要确认</span>
                <h2>{r.question_zh}</h2>
                <details>
                  <summary>查看英文问题与答案</summary>
                  <p className="english-question">{r.query_text}</p>
                  <p className="english-answer">{r.answer_draft}</p>
                </details>
                <div className="answer-draft">
                  <span>答案草稿 · 待核验</span>
                  <p>{r.answer_zh}</p>
                </div>
              </div>
            ) : (
              <div className="question-card">
                <h2>正文有没有明显漏失？</h2>
                <p className="source-instruction">
                  依次抽查开头、中部和末尾，对照原论文检查缺段、缺节或影响理解的错误。
                </p>
              </div>
            )}
            <div className="evidence-heading">
              <b>{segment === "evidence" ? "证据及上下文" : "抽取的原文"}</b>
              <span>黄色为待核对证据</span>
            </div>
            <Tabs value={segment} onValueChange={(v) => section(String(v))}>
              <TabsList className="source-tabs">
                <TabsTrigger value="evidence">证据</TabsTrigger>
                <TabsTrigger value="head">开头</TabsTrigger>
                <TabsTrigger value="middle">中部</TabsTrigger>
                <TabsTrigger value="tail">末尾</TabsTrigger>
                <TabsTrigger value="full">全文</TabsTrigger>
              </TabsList>
            </Tabs>
            <details className="source-search">
              <summary>
                <Search size={14} /> 查找英文词句
              </summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setSegment("full");
                  seenSections.current.add("full");
                  setSearchTerm(search.trim());
                }}
              >
                <input
                  aria-label="查找原文"
                  placeholder="区分大小写"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <Button variant="outline" size="sm" type="submit">
                  查找
                </Button>
              </form>
              {searchTerm && (
                <span>{searchHits ? `${searchHits} 处匹配，蓝色标出` : "没有找到匹配的词句"}</span>
              )}
            </details>
            <div className="evidence-quote" aria-label="当前版本原文">
              {spans(r.text, start, end, r.evidence || { start: 0, end: 0 }, searchTerm)}
            </div>
            <div className="source-range">
              字符 {start}–{end} / {chars.length}
            </div>
          </div>
          <div className="column-foot">{r.document_id} · 中文仅辅助阅读</div>
        </section>
        <section className="document-column">
          <div className="pdf-toolbar">
            <b>02 原论文</b>
            <div className="pdf-controls">
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="上一页 PDF"
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
              >
                <ChevronLeft />
              </Button>
              <Select value={String(page)} onValueChange={(v) => v && setPage(Number(v))}>
                <SelectTrigger aria-label="PDF 页码" className="page-select">
                  <SelectValue>
                    {page} / {r.page_images.length} 页
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {r.page_images.map((_, i) => (
                    <SelectItem key={i} value={String(i + 1)}>
                      第 {i + 1} 页
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="下一页 PDF"
                disabled={page === r.page_images.length}
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="缩小 PDF"
                disabled={zoom === 100}
                onClick={() => setZoom(zoom - 25)}
              >
                <ZoomOut size={15} />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="放大 PDF"
                disabled={zoom === 200}
                onClick={() => setZoom(zoom + 25)}
              >
                <ZoomIn size={15} />
              </Button>
              <a href={"/" + r.pdf_file} target="_blank" rel="noopener" title="打开完整 PDF">
                PDF <ArrowUpRight size={15} />
              </a>
            </div>
          </div>
          <div className="pdf-stage" ref={pdfRef}>
            <img
              key={`${r.id}:${page}`}
              src={"/" + r.page_images[page - 1]}
              alt={`${r.document_id} v${r.version_id} 第 ${page} 页`}
              style={{ width: `${zoom}%` }}
              onLoad={() => seenPages.current.add(page)}
              onError={() => setNotice("这一页未能加载，请重试或打开完整 PDF。")}
            />
          </div>
          <div className="column-foot">
            {task.kind === "evidence" && !r.evidence_pages.length
              ? "证据自动定位未命中，请在原论文中查找。"
              : "页码仅辅助定位，请以这一版原论文为准。"}
            {zoom !== 100 && ` · ${zoom}%`}
          </div>
        </section>
        </>}
        <aside className="decision-column">
          <div className="panel-caption">
            03 <b>记录判断</b>
          </div>
          <div className="decision-scroll">
            <p className="decision-intro">
              {task.kind === "revision" ? "浏览各处修改后记录。" : "只判断当前这一版。"}
              <br />
              拿不准就保留“不确定”。
            </p>
            {fields.map(([id, label], i) => (
              <fieldset
                className="judgement-field"
                key={`${task.id}:${id}`}
                disabled={saving || !loaded}
              >
                <legend>
                  {i + 1}. {label}
                </legend>
                <RadioGroup
                  className="decision-options"
                  aria-label={label}
                  value={draft.decisions[id] || null}
                  onValueChange={(v) =>
                    change({ decisions: { ...draft.decisions, [id]: v as Choice } })
                  }
                >
                  {CHOICES.map(([v, t]) => (
                    <label key={v}>
                      <RadioGroupItem value={v} />
                      {t}
                    </label>
                  ))}
                </RadioGroup>
              </fieldset>
            ))}
            <label className="note-label" htmlFor="note">
              补充说明 <span>选填</span>
            </label>
            <textarea
              id="note"
              maxLength={10000}
              placeholder="记下位置、疑点或读不懂的地方…"
              value={draft.note}
              onChange={(e) => change({ note: e.target.value })}
              disabled={!loaded || saving}
            />
            <label className="confirmation">
              <Checkbox
                checked={draft.confirmed}
                onCheckedChange={(checked) => change({ confirmed: checked === true })}
                disabled={!loaded || saving}
              />{" "}
              我已核对本项材料，以上是我的判断
            </label>
          </div>
          <div className="save-dock">
            <span className="save-status">
              {saving ? (
                <>
                  <LoaderCircle size={14} className="spin" /> 正在保存…
                </>
              ) : !loaded ? (
                "正在载入共享进度…"
              ) : dirty ? (
                "草稿已暂存 · 尚未保存"
              ) : reviews[task.id] ? (
                <>
                  <CloudCheck size={14} /> 已保存到本机
                </>
              ) : (
                "尚未填写 · 没有默认选项"
              )}
            </span>
            <Button className="save-next" disabled={!loaded || saving} onClick={() => save(true)}>
              <CheckCheck />
              {index === totalTasks - 1 ? "保存本项" : "保存并下一项"}
            </Button>
            <div className="secondary-save">
              <Button
                variant="ghost"
                size="sm"
                disabled={!loaded || saving}
                onClick={() => save(false)}
              >
                仅保存
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={saving || index === totalTasks - 1}
                onClick={() => navigate(index + 1)}
              >
                稍后核对 <ChevronRight />
              </Button>
            </div>
            <p>有疑点也可以保存，之后集中处理。</p>
          </div>
        </aside>
      </main>
      <Sheet open={directory} onOpenChange={setDirectory}>
        <SheetContent side="left" className="review-directory">
          <SheetHeader>
            <SheetTitle>文章目录</SheetTitle>
            <SheetDescription>{packet.document_order.length} 篇 · 共 {totalTasks} 项 · 已保存 {done} / {totalTasks}</SheetDescription>
          </SheetHeader>
          <div className="directory-body">
            <Progress value={(done / totalTasks) * 100} aria-label="核对进度" />
            {bilingual && <Tabs value={languageFilter} onValueChange={v => setLanguageFilter(String(v))}>
              <TabsList className="directory-filters" aria-label="目录语言筛选">
                <TabsTrigger value="all">所有语言</TabsTrigger>
                <TabsTrigger value="zh">中文</TabsTrigger>
                <TabsTrigger value="en">English</TabsTrigger>
              </TabsList>
            </Tabs>}
            <Tabs value={filter} onValueChange={(v) => setFilter(String(v))}>
              <TabsList className="directory-filters">
                <TabsTrigger value="all">全部</TabsTrigger>
                <TabsTrigger value="pending">未完成 {totalTasks - done}</TabsTrigger>
                <TabsTrigger value="flagged">待核实 {flags}</TabsTrigger>
              </TabsList>
            </Tabs>
            {packet.document_order.map((did) => {
              const doc = packet.records.find((r) => r.document_id === did)!;
              if (languageFilter !== "all" && doc.language !== languageFilter) return null;
              const tasks = packet.tasks
                .filter((t) => t.record_id.startsWith(did + ":"))
                .filter(
                  (t) =>
                    filter === "all" ||
                    (filter === "pending"
                      ? !reviews[t.id]
                      : reviews[t.id] && reviews[t.id].status !== "checked"),
                );
              return tasks.length ? (
                <section className="directory-doc" key={did}>
                  <h3>
                    {doc.topic}
                    <span>{bilingual ? (doc.language === "zh" ? "中文" : "English") : did}</span>
                  </h3>
                  <div>
                    {tasks.map((t) => (
                      <Button
                        key={t.id}
                        variant="ghost"
                        className={t.id === task.id ? "current-task" : ""}
                        onClick={() => navigate(packet.tasks.indexOf(t))}
                      >
                        {!reviews[t.id] ? (
                          <Circle size={14} />
                        ) : reviews[t.id].status === "checked" ? (
                          <Check size={14} />
                        ) : (
                          <AlertCircle size={14} />
                        )}{" "}
                        {taskCaption(t)}
                      </Button>
                    ))}
                  </div>
                </section>
              ) : null;
            })}
            {filter === "flagged" && !flags && (
              <p className="empty-message">暂时没有已记录的疑点。</p>
            )}
            {filter === "pending" && done === totalTasks && (
              <p className="empty-message">本批已全部记录，可继续查看待核实项。</p>
            )}
          </div>
          <div className="directory-footer">
            <Button variant="outline" onClick={exportReviews} disabled={!loaded || saving}>
              <Download /> 导出记录
            </Button>
            <Button
              variant="outline"
              onClick={() => fileRef.current?.click()}
              disabled={!loaded || saving}
            >
              <Upload /> 导入备份
            </Button>
            <p>所有人共用本批已保存进度。同批备份可以导入；其他批次记录另行保留。</p>
          </div>
        </SheetContent>
      </Sheet>
      <input
        ref={fileRef}
        type="file"
        accept="application/json,.json"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) void importReviews(f);
          e.target.value = "";
        }}
      />
      <Dialog open={help} onOpenChange={setHelp}>
        <DialogContent className="help-dialog">
          <DialogTitle>这一批需要做什么</DialogTitle>
          <DialogDescription>不用计算指标。看不准的地方可以直接保留。</DialogDescription>
          {isText ? <div className="help-sections"><h3>{location.pathname.startsWith("/next/") ? "3 个问题，共 6 项" : "先做第一篇的 3 项"}</h3><p>{location.pathname.startsWith("/next/") ? "每个问题分别核对旧版和新版。先读问题与答案草稿，再看黄色依据是否足够支持这个答案。" : "第一项看新旧文字的高亮差别，确认是否容易理解；后两项分别核对旧版和新版的答案依据。"}</p><h3>每项怎样记录</h3><p>逐项选择“是 / 有问题 / 不确定”，确认后点“保存并下一项”。觉得文章仍难读，留一句原因即可，不必硬猜。</p><h3>进度保存在本机</h3><p>打开页面就能继续共享进度；保存后会自动同步给其他人。未保存草稿仅在当前浏览器。文章目录可查看未完成项或导出备份。这批试审不等于正式的文字对齐审核；已核对意见不会自动成为实验金标准。</p></div> : <div className="help-sections">
            <h3>答案依据</h3>
            <p>
              先读左侧问题和黄色原文，再在中间的这一版 PDF
              找到对应句子。确认它能回答问题，答案草稿没有多说。
            </p>
            <h3>正文来源</h3>
            <p>
              点击开头、中部、末尾，检查是否明显缺段、缺节，或有影响理解的抽取错误。抽查不等于整篇通过。
            </p>
            <h3>看不准就记录</h3>
            <p>
              “有问题”和“不确定”都能保存。可以补一句页码和原因，再点“保存并下一项”。“稍后核对”只切换项目，不替你作判断。
            </p>
            <h3>进度与后续</h3>
            <p>
              保存后的意见写入本机，未保存草稿只暂存在当前浏览器。目录里可查看未完成项、疑点和备份。这批
              20 项是来源/证据核对，另有新旧文字对应关系的审核待准备。
            </p>
            <p>
              中文释义、答案草稿和自动页码都只是辅助；正式研究标签不会自动更新。后续由我汇总疑点并继续
              CDC 适配和实验。
            </p>
          </div>}
        </DialogContent>
      </Dialog>
    </div>
  );
}
