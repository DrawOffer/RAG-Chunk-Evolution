export type Mode = "human" | "ui_test";
export type Choice = "yes" | "issue" | "unsure";
export type Draft = {
  review_format?: "answer_check_v1";
  decisions: Record<string, Choice>;
  note: string;
  confirmed: boolean;
  inspected_pages: number[];
  inspected_text_sections: string[];
};
export type Review = Draft & {
  task_id: string;
  reviewer: string;
  status: string;
  actor_type: string;
  packet_id: string;
  mode: Mode;
  eligible_for_final_evaluation: boolean;
  G2_alignment_audit: boolean;
  [key: string]: unknown;
};
export type SourceRecord = {
  id: string;
  document_id: string;
  version_id: string;
  topic: string;
  text: string;
  canonical_sha256: string;
  pdf_sha256: string | null;
  pdf_file: string;
  page_images: string[];
  query_id: string;
  query_text: string;
  question_zh: string;
  answer_draft: string;
  answer_zh: string;
  evidence: { start: number; end: number } | null;
  answerable?: boolean;
  evidence_sets?: number[][][];
  absence_reason?: string | null;
  absence_search?: { scope: string; terms: string[]; alternatives_checked: string };
  answer_state?: string;
  ai_review?: { verdict: string; reason_zh: string; reviewer_model: string };
  evidence_pages: number[];
  segments: { id: string; label: string; start: number; end: number; pages: number[] }[];
  source_type?: "text";
  source_url?: string;
  source_file?: string;
  source_sha256?: string;
  version_label?: string;
  counterpart_id?: string;
  reading_hint?: string;
  language?: "zh" | "en";
  site_name?: string;
  edit_description?: string;
  metric_readiness?: "offset_check_passed_only" | "attribution_NA";
  change_groups?: ChangeGroup[];
};
export type ChangeGroup = {
  old_start: number; old_end: number; new_start: number; new_end: number;
  changes: { kind: string; old_start: number; old_end: number; new_start: number; new_end: number }[];
};
export type Task = { id: string; record_id: string; kind: "evidence" | "source" | "revision" };
export type Packet = {
  schema: "human_review_packet_v1" | "human_review_packet_v2";
  packet_id: string;
  document_order: string[];
  tasks: Task[];
  records: SourceRecord[];
  packet_name?: string;
};
export const FIELDS = {
  revision: [
    ["change_match", "高亮与新旧文字的实际差别一致？"],
    ["context_sufficient", "显示的上下文足以看懂改动？"],
    ["readable", "这篇文章对你来说容易核对？"],
  ],
  evidence: [
    ["source_match", "原文能找到这段证据？"],
    ["sufficiency", "证据足以回答问题？"],
    ["answer_accuracy", "答案与证据一致，没有多说？"],
  ],
  source: [
    ["version_match", "摘要和正文对应这一版？"],
    ["body_scope", "抽查后，未发现整段或整节缺失？"],
    ["extraction_quality", "已查范围内，未发现影响理解的抽取错误？"],
  ],
} as const;
export const ABSENCE_FIELDS = [
  ["source_match", "无依据判断针对的是当前这一版全文？"],
  ["sufficiency", "展开全文核查后，仍没有足够依据回答？"],
  ["answer_accuracy", "无依据的理由与本版原文相符？"],
] as const;
export const blankDraft = (): Draft => ({
  decisions: {},
  note: "",
  confirmed: false,
  inspected_pages: [],
  inspected_text_sections: [],
});
