import type { Choice, Draft } from "./contracts";

export const answerReviewFormat = "answer_check_v1" as const;

export function answerDraft(previous?: Draft): Draft {
  const value = previous?.review_format === answerReviewFormat ? previous.decisions.answer_verdict : undefined;
  return {
    review_format: answerReviewFormat,
    decisions: value ? { answer_verdict: value } : {},
    note: previous?.note || "",
    confirmed: false,
    inspected_pages: previous?.inspected_pages || [],
    inspected_text_sections: previous?.inspected_text_sections || [],
  };
}

export function hasLegacyDecisions(draft?: Draft): boolean {
  return !!draft && draft.review_format !== answerReviewFormat && Object.keys(draft.decisions).length > 0;
}

export function answerOptions(absent: boolean): { value: Choice; label: string; hint: string }[] {
  return absent ? [
    { value: "yes", label: "确实缺少信息", hint: "查过全文，问题仍有一部分或全部回答不了。" },
    { value: "issue", label: "这个判断有问题", hint: "原文其实能回答，或这份说明把情况说错了。" },
    { value: "unsure", label: "我还拿不准", hint: "看不懂或没把握，交给后面继续核查。" },
  ] : [
    { value: "yes", label: "回答有依据", hint: "原文能支持回答的每个要点，没有多说或说错。" },
    { value: "issue", label: "回答有问题", hint: "原文不支持，或回答漏掉、说错了关键内容。" },
    { value: "unsure", label: "我还拿不准", hint: "看不懂或没把握，交给后面继续核查。" },
  ];
}
