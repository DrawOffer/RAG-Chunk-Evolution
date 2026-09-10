import { useEffect, useState } from "react";
import SupplementResults from "./SupplementResults";
import { useResearchWorkflow } from "./lib/research-workflow";
import "./study.css";

type Study = {
  schema: string;
  sources: { documents: number; zh: number; en: number; calibration_documents: number; bands: Record<string, Record<string, number>> };
  coverage: { cases: number; independent_documents: number; methods: { method: string; success: number; failed: number }[] };
  retrieval: { status: string; questions: number; common_documents: number; note: string };
  findings: string[];
  limitations: string[];
  comparisons: { method: string; language: string; documents: number; failures: number; saved_fraction: number | null; draft_recall: number | null }[];
};
const names: Record<string, string> = { fixed: "按固定长度切", recursive: "优先按段落切", steadlith_projected: "按附近内容选切点（CDC）" };
const pct = (x: number | null) => x === null ? "暂不可算" : `${(x * 100).toFixed(1)}%`;

export default function StudyOverview() {
  const { workflow } = useResearchWorkflow();
  const automatic = workflow?.manual_annotation_required === false;
  const [data, setData] = useState<Study | null>(null), [error, setError] = useState("");
  const [supplement, setSupplement] = useState<{ questions: number; version_tasks: number } | null>(null);
  const [saved, setSaved] = useState<number | null>(null), [progressError, setProgressError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/supplement/collection.json", { cache: "no-store", signal: controller.signal }).then(async r => {
      if (r.ok) {
        const value = await r.json();
        if (value.schema === "supplement_review_collection_v1") setSupplement(value);
      }
    }).catch(() => {});
    fetch("/study/summary.json", { cache: "no-store", signal: controller.signal }).then(async r => {
      if (!r.ok) throw new Error("进度材料未载入，请确认服务附带 study 材料包。");
      const value = await r.json();
      if (value.schema !== "comparison_delivery_v1") throw new Error("进度材料格式不正确。");
      setData(value);
    }).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    let alive = true;
    const refresh = () => fetch("/next/api/export", { cache: "no-store" }).then(async r => {
      if (!r.ok) throw new Error("共享进度暂时无法读取，核对页会再次检查。");
      const result = await r.json();
      if (alive) { setSaved(result.reviews.length); setProgressError(""); }
    }).catch(e => { if (alive) setProgressError(e.message); });
    void refresh();
    const timer = setInterval(refresh, 5000);
    window.addEventListener("focus", refresh);
    return () => { alive = false; controller.abort(); clearInterval(timer); window.removeEventListener("focus", refresh); };
  }, []);
  return <div className="study-page">
    <header className="study-header"><span>文档更新研究</span><nav aria-label="研究导航"><a href="/?view=coverage">改动测试</a><a href="/?view=review">之前的核对记录</a></nav></header>
    <main className="study-main">
      <section className="study-hero">
        <p className="study-eyebrow">现在要做的事</p>
        <h1>{workflow?.result_summary ? <>这批实验已跑完，<br/>现在可以看结果了。</> : automatic ? <>不用继续人工标注，<br/>接下来运行自动实验。</> : supplement ? <>AI 已初审新材料，<br/>先排查剩余疑点。</> : <>先核对 3 个问题，<br/>确认答案真的有依据。</>}</h1>
        {workflow?.result_summary ? <div className="review-form study-latest-results"><SupplementResults workflow={workflow}/></div> : <p className="study-lead">{automatic ? `已固定 ${workflow.cohorts.primary_ai_consistent.documents} 篇主比较材料，另有 ${workflow.cohorts.source_uncertain_diagnostic.documents} 篇来源疑点单列。接下来比较三种切法的重算量和 AI 标签下的检索表现。这批新实验尚未运行。` : supplement ? `本轮补充 ${supplement.questions} 道题，逐版共 ${supplement.version_tasks} 项。已检查原文来源、答案和引用依据；尚未运行这批材料的分片或检索。你先看第 1 批的 3 道题即可。` : "程序已准备好问题、答案草稿和原文位置。每个问题分旧版、新版，共 6 项。"}</p>}
        <div className="study-action"><a className="study-primary" href={supplement || automatic ? "/supplement/" : "/next/"}>{automatic ? "查看当前流程" : supplement ? "查看 AI 疑点与核对批次" : saved === 6 ? "查看本批核对记录" : saved ? "继续核对" : "开始 6 项核对"}<span aria-hidden="true"> →</span></a><span role="status">{automatic ? "人工填写不再是前置条件" : supplement ? "AI 意见不计人工通过 · 进度仍共用" : saved === null ? "正在读取共享进度…" : `已保存 ${saved} / 6 项 · 所有人共用`}</span></div>
        {!supplement && progressError && <p role="alert">{progressError}</p>}
        <p className="study-hint">{automatic ? "AI 标签支持的是探索性检索诊断，不能当成人工金标准，也不能单独证明真实问答质量不下降。" : "看不明白就选“不确定”。黄色文字是原文依据；多段依据要合起来看，无答案项要展开全文检查。"}<a href="/next/">上一批记录继续保留</a>。</p>
      </section>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p>正在载入实验进度…</p>}
      {data && <>
        <section className="study-done" aria-label="已经完成的工作">
          <h2>上一轮已经运行的实验</h2>
          <div className="study-cards">
            <article><span className="study-badge">材料已整理</span><h3>{data.sources.documents} 篇真实文章</h3><p>中文 {data.sources.zh} 篇、英文 {data.sources.en} 篇。另用 {data.sources.calibration_documents} 篇校准切块长度，彼此分开。</p></article>
            <article><span className="study-badge">检查已重跑</span><h3>{data.coverage.cases} 种改动情况</h3><p>保留大小、位置、增删与移动等测试，来自 {data.coverage.independent_documents} 篇旧开发文章。失败也保留在结果里。</p></article>
            <article><span className="study-badge">{data.retrieval.status === "completed" ? "模型已实际运行" : "检索尚未完成"}</span><h3>{data.retrieval.questions} 个问题</h3><p>{data.retrieval.note}</p></article>
          </div>
        </section>
        <section className="study-findings"><h2>上一轮的发现（历史记录）</h2><ul>{data.findings.map(x => <li key={x}>{x}</li>)}</ul></section>
        <details className="study-details"><summary>展开实验数字与尚未完成的部分</summary>
          <p>以下是开发试跑。答案依据尚未完成人工审核，切块大小在新文章上仍有差异，因此不能据此宣布哪种方法最好。</p>
          <div className="study-table-scroll"><table><caption>新文章上的预计节省量与草稿检索结果</caption><thead><tr><th>切法</th><th>语言</th><th>文章 / 失败</th><th>平均少重算</th><th>找到依据</th></tr></thead><tbody>{data.comparisons.map(row => <tr key={row.method + row.language}><th>{names[row.method]}</th><td>{row.language === "zh" ? "中文" : "英文"}</td><td>{row.documents} / {row.failures}</td><td>{pct(row.saved_fraction)}</td><td>{pct(row.draft_recall)}</td></tr>)}</tbody></table></div>
          <p>“平均少重算”按每篇文章平均，来自三种方法都能处理的 {data.retrieval.common_documents} 篇共同子集；“找到依据”也使用相同子集、两版与同一阅读量上限。失败数仍按完整的 {data.sources.documents} 篇记录。这个子集结果不能代表失败文章。</p>
          <h3>{automatic ? "上一轮报告记录的限制" : "仍需完成"}</h3><ul>{data.limitations.map(x => <li key={x}>{x}</li>)}</ul>
          <a href="/?view=coverage">查看不同改动的逐例结果 →</a>
        </details>
        <section className="study-review-guide">{automatic ? <><h2>后续工作</h2><ol>{workflow.next_steps_zh.map(step => <li key={step}>{step}</li>)}</ol><p>已有人工记录保留，抽查工具仍可使用；无需你继续填写。</p></> : <><h2>你怎么核对</h2><ol><li>读屏幕上的问题和答案草稿。</li><li>看黄色原文是否足以支持答案。</li><li>选择“是 / 有问题 / 不确定”，保存后进入下一项。</li></ol><p>不需要通读所有文章。发现译文或答案多说了原文没有的内容，也可以直接记为“有问题”。</p></>}</section>
      </>}
    </main>
  </div>;
}
