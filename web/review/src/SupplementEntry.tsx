import ReviewForm from "./ReviewForm";
import SupplementResults from "./SupplementResults";
import { useResearchWorkflow } from "./lib/research-workflow";
import "./review-form.css";

export default function SupplementEntry() {
  const { workflow, loading, error } = useResearchWorkflow();
  if (loading || error) return <main className="review-form startup"><h1>研究进度</h1>
    <p role="status">{error || "正在读取当前流程…"}</p>
    {error && <button onClick={() => location.reload()}>重新载入</button>}</main>;
  if (new URLSearchParams(location.search).get("manual") === "1" || !workflow || workflow.manual_annotation_required)
    return <ReviewForm />;
  return <main className="review-form"><section className="rf-card rf-done">
    <h1>{workflow.result_summary ? "这批实验已跑完" : "不用继续人工标注了"}</h1>
    {workflow.result_summary ? <SupplementResults workflow={workflow}/> : <>
    <p>后续实验采用程序检查和已有的 AI 复核结果，不再等待你逐条填写。</p>
    <p>来源没有 AI 保留意见的 {workflow.cohorts.primary_ai_consistent.documents} 篇用于主比较，仍有疑点的 {workflow.cohorts.source_uncertain_diagnostic.documents} 篇单列。AI 标签不会记成人工通过。</p>
    <h2>接下来由程序完成</h2>
    <ol className="rf-next-steps">{workflow.next_steps_zh.map(step => <li key={step}>{step}</li>)}</ol>
    {workflow.new_method_runs === 0 && <p className="rf-hint">已调整流程与实验清单；这批新的分片和检索实验尚未运行。</p>}
    </>}
    <a className="rf-primary" href="/?view=study">查看研究进度</a>
    <details><summary>已有记录与可选抽查</summary>
      <p>原记录和草稿保留。抽查是可选项，不影响下一步实验。</p>
      <a href={location.pathname + "?manual=1"}>打开核对工具</a>
    </details>
  </section></main>;
}
