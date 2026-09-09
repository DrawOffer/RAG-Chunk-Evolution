import assert from "node:assert/strict";
import { test } from "node:test";
import { simplified, sourceSlice } from "../src/lib/simplified.ts";

test("source offsets remain Unicode code points before display conversion", () => {
  const original = "😀這段頭髮與時鐘的記錄。";
  assert.equal(sourceSlice(original, 3, 8), "头发与时钟");
  assert.equal(original, "😀這段頭髮與時鐘的記錄。");
});

test("simplify Chinese presentation while retaining English source wording", () => {
  assert.equal(simplified("交通號誌、無線電、公共汽車"), "交通号志、无线电、公共汽车");
  assert.equal(simplified("The clock opens at 9:00. 答案與證據一致。"), "The clock opens at 9:00. 答案与证据一致。");
});
