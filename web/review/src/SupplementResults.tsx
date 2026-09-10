import type { Workflow } from "./lib/research-workflow";
import "./review-form.css";

const names: Record<string, string> = { fixed: "固定长度", recursive: "优先按段落", steadlith_projected: "按附近内容选切点" };
const pct = (value: number | null) => value === null ? "暂无有效结果" : `${(value * 100).toFixed(1)}%`;

export default function SupplementResults({ workflow }: { workflow: Workflow }) {
  const result = workflow.result_summary;
  if (!result) return null;
  return <section className="rf-results" aria-label="本批实验结果">
    <p>{result.documents} 篇文章、{result.questions} 个问题，已完成三种切法和固定模型检索。你不用填写或确认。</p>
    <ul className="rf-findings">{result.findings_zh.map(line => <li key={line}>{line}</li>)}</ul>
    <details><summary>查看三种切法的数字</summary>
      <p>“重算比例”越低，需重新处理的输入越少；“找到依据”越高，检索越容易覆盖 AI 标签中的完整依据。两项都先按文章平均。</p>
      {result.groups.map(group => <section key={group.name}>
        <h3>{group.name}</h3><p>{group.description}</p>
        {(["zh", "en"] as const).filter(language => group.rows.some(row => row.language === language)).map(language => <div key={language} className="rf-results-table">
          <table><caption>{language === "zh" ? "中文" : "英文"} · {group.rows.find(row => row.language === language)?.documents} 篇共同成功文章</caption>
            <thead><tr><th>切法</th><th>重算比例</th><th>找到依据</th></tr></thead>
            <tbody>{group.rows.filter(row => row.language === language).map(row => <tr key={row.method}>
              <th scope="row">{names[row.method]}</th><td>{pct(row.recompute_fraction)}</td><td>{pct(row.ai_evidence_recall)}</td>
            </tr>)}</tbody></table>
        </div>)}
      </section>)}
      <p>每次检索只替换目标文章版本，其余文章作为干扰项。两组的文档池不同，不能直接比较高低。没有答案的版本不计入找回率，也没有测试生成回答。</p>
    </details>
    <p className="rf-result-limit">这些是基于 AI 标签的初步结果。文章数量有限、实际切块大小仍有偏差，不能据此宣布哪种方法最好。</p>
    <h2>下一步</h2><p>{result.next_action_zh}</p>
  </section>;
}
