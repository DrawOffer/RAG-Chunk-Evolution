# 第一批标签独立模型复核 comparison_label_review_001

对象：`runs/dense_retrieval_002/questions.json` 的 52 道题、104 个版本标签（comparison_002 批次）。复核模型：gpt-5 (Codex)。合同与第二批相同（`supplement_review.validate_ai_reviews`）。标签未修改，检索未重跑。

**总体**：接受 102 / 104（98%），修订 2，不确定 0。

| 分组 | 版本标签 | 接受 | 修订 | 不确定 | 接受率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 语言：en | 60 | 60 | 0 | 0 | 100% |
| 语言：zh | 44 | 42 | 2 | 0 | 95% |
| 可答性：answerable | 102 | 100 | 2 | 0 | 98% |
| 可答性：unanswerable | 2 | 2 | 0 | 0 | 100% |

题级判断（accept / revise / uncertain）：source_scope {'accept': 52}；answer_state {'accept': 52}；edit_relatedness {'uncertain': 47, 'accept': 5}

## 未接受的版本标签

- `zhwiki-221907:q1` old（revise）：旧版引文只写“早期的洗衣机”，没有明确题目中的“电动”限定；机械时间旋钮这一答案本身与引文一致。
- `zhwiki-286259:q1` new（revise）：新版原文为残缺表述“後者则是草木灰的主分”，不足以完整支持草稿中的“主要成分”。

用途：只作为三批标签口径一致的说明与接受率报告；不据此改标签或重跑，如需修订另出新编号。
