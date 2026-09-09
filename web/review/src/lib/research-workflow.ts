import { useEffect, useState } from "react";

export type Workflow = {
  schema: "research_workflow_v1";
  manual_annotation_required: boolean;
  new_method_runs: number;
  cohorts: {
    primary_ai_consistent: { documents: number; questions: number };
    source_uncertain_diagnostic: { documents: number; questions: number };
  };
  next_steps_zh: string[];
  result_summary?: {
    documents: number;
    questions: number;
    findings_zh: string[];
    next_action_zh: string;
    groups: { name: string; description: string; rows: {
      method: string; language: string; documents: number;
      recompute_fraction: number | null; ai_evidence_recall: number | null;
    }[] }[];
  };
};

export function useResearchWorkflow() {
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/supplement/workflow.json", { cache: "no-store", signal: controller.signal })
      .then(async response => {
        if (response.status === 404) return null;
        if (!response.ok) throw new Error("当前流程暂时无法读取，请刷新重试。");
        const value = await response.json();
        if (value.schema !== "research_workflow_v1" || typeof value.manual_annotation_required !== "boolean" ||
          !value.cohorts?.primary_ai_consistent || !value.cohorts?.source_uncertain_diagnostic ||
          !Array.isArray(value.next_steps_zh)) throw new Error("当前流程信息不完整。");
        return value as Workflow;
      }).then(value => { if (!controller.signal.aborted) { setWorkflow(value); setLoading(false); } })
      .catch(e => { if (!controller.signal.aborted) { setError(e.message); setLoading(false); } });
    return () => controller.abort();
  }, []);
  return { workflow, loading, error };
}
