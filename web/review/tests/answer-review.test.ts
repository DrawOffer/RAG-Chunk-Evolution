import assert from "node:assert/strict";
import { test } from "node:test";
import { answerDraft, answerOptions, hasLegacyDecisions } from "../src/lib/answer-review.ts";

test("three legacy judgments never become an invented overall approval", () => {
  const previous = {
    decisions: { source_match: "yes" as const, sufficiency: "yes" as const, answer_accuracy: "yes" as const },
    note: "原文要再看", confirmed: true, inspected_pages: [], inspected_text_sections: ["full"],
  };
  const before = JSON.stringify(previous);
  const draft = answerDraft(previous);
  assert.deepEqual(draft.decisions, {});
  assert.equal(draft.note, previous.note);
  assert.deepEqual(draft.inspected_text_sections, ["full"]);
  assert.equal(draft.confirmed, false);
  assert.equal(draft.review_format, "answer_check_v1");
  assert(hasLegacyDecisions(previous));
  assert.equal(JSON.stringify(previous), before);
});

test("only an explicit new-format choice restores the single verdict", () => {
  assert.deepEqual(answerDraft().decisions, {});
  const current = { ...answerDraft(), decisions: { answer_verdict: "unsure" as const } };
  assert.deepEqual(answerDraft(current).decisions, { answer_verdict: "unsure" });
  assert(!hasLegacyDecisions(current));
  assert.deepEqual(answerDraft({ ...current, review_format: undefined }).decisions, {});
});

test("absence and positive labels describe what yes actually confirms", () => {
  assert.equal(answerOptions(true)[0].label, "确实缺少信息");
  assert.equal(answerOptions(false)[0].label, "回答有依据");
  assert.deepEqual(answerOptions(true).map(option => option.value), ["yes", "issue", "unsure"]);
});
