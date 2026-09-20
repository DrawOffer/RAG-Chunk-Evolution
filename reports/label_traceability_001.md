# 最终标签与评分输入追溯检查 001

结论：当前实际评分输入固定为三份 `questions.json`，共 240 题、480 个版本标签；其中三条已记录的人工异议已通过 `label_adjudication_001` 闭合并进入新版评分，其他标签仍没有可逐项比较的最终人工标签文件。因此，当前材料不能把全部评分输入升级为 human gold，论文仍按 `AI-reviewed, not human gold` 表述。

机器可读结果见 `reports/label_traceability_001.json`。该文件同时核对每份问题文件与检索 manifest 声明的哈希，以及每份检索结果与 manifest 声明的哈希。

三份评分输入分别为：

- `runs/dense_retrieval_002/questions.json`：52 题、104 个版本标签，SHA-256 `5a31d4cd718646d218115b756cb363a518720c4672aefabcf3b657f50d3d1256`；
- `runs/supplement_retrieval_001_primary_adjudicated_001/questions.json`：36 题、72 个版本标签，SHA-256 `e1fa3c5cb426011c4b37675471ee38710b5cc2e16ddf6bd148f13baff1475ab5`；
- `runs/supplement_retrieval_005_primary_adjudicated_001/questions.json`：152 题、304 个版本标签，SHA-256 `194993a152257e6e2a2b5dc03e4fb2c690cb0faf20ee87a9a5609f5b233b371a`。

第一份文件的 52 题仍为 `agent_draft_not_human_gold` / `pending`。后两份共有三题标为 `ai_reviewed_with_human_spot_check_adjudication_not_human_gold` / `spot_check_disagreement_adjudicated`，其余 185 题仍保留原状态；对应 manifest 均为 `human_gold=false`。三条裁决的证据与重评分见 `reports/label_adjudication_001.md/json`，它们不能替代其余 477 个版本标签的全量人工对应记录。

新增 `scripts/label_traceability.py`，只按 `question_id + version + source_hash + answerable + evidence_sets` 判定等价。最终人工结果应另存为 `final_human_labels_v1`，包含恰好 480 条记录。只有脚本返回 `exact_match` 才能保留现有评分结果并升级论文 provenance；若缺项、多项或任一字段不同，必须另存修订标签并重新评分、汇总。禁止只修改历史 provenance 字段。

当前可复现检查命令：

```bash
uv run python scripts/label_traceability.py \
  --scoring runs/dense_retrieval_002/questions.json \
  --scoring runs/supplement_retrieval_001_primary_adjudicated_001/questions.json \
  --scoring runs/supplement_retrieval_005_primary_adjudicated_001/questions.json \
  --output reports/label_traceability_001.json
```

在取得最终人工结果后增加 `--manual path/to/final_human_labels.json`。不一致时命令以非零状态退出，并在输出 JSON 中列出缺失、多余和字段不一致项。
