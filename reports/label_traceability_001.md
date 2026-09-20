# 最终标签与评分输入追溯检查 001

结论：当前实际评分输入固定为三份 `questions.json`，共 240 题、480 个版本标签；仓库中没有可与它们逐项比较的最终人工标签文件。因此，当前材料不能把评分输入升级为 human gold，论文暂按 `AI-reviewed, not human gold` 表述。此结论不否定研究员实际完成过人工核验，只说明缺少结果文件与冻结评分输入之间的可审计对应记录。

机器可读结果见 `reports/label_traceability_001.json`。该文件同时核对每份问题文件与检索 manifest 声明的哈希，以及每份检索结果与 manifest 声明的哈希。

三份评分输入分别为：

- `runs/dense_retrieval_002/questions.json`：52 题、104 个版本标签，SHA-256 `5a31d4cd718646d218115b756cb363a518720c4672aefabcf3b657f50d3d1256`；
- `runs/supplement_retrieval_001_primary_ai_consistent/questions.json`：36 题、72 个版本标签，SHA-256 `9a17ef7e4704cbc21d3deb2e6f1b9275ccdc22d417a6e295c084bbb7a78aed2b`；
- `runs/supplement_retrieval_005_primary_ai_consistent/questions.json`：152 题、304 个版本标签，SHA-256 `50ef7bbbd92f38e04f8e9d21f84d934fdb6c4406c04f0240c51b1caed2e40e9f`。

三份文件中的问题记录均保留 `annotation_provenance=agent_draft_not_human_gold` 和 `human_review=pending`；对应检索 manifest 均为 `human_gold=false`。现有 40 项作者抽查以及第一批模型复核明确没有修改冻结标签或重跑实验，不能替代全量对应记录。

新增 `scripts/label_traceability.py`，只按 `question_id + version + source_hash + answerable + evidence_sets` 判定等价。最终人工结果应另存为 `final_human_labels_v1`，包含恰好 480 条记录。只有脚本返回 `exact_match` 才能保留现有评分结果并升级论文 provenance；若缺项、多项或任一字段不同，必须另存修订标签并重新评分、汇总。禁止只修改历史 provenance 字段。

当前可复现检查命令：

```bash
uv run python scripts/label_traceability.py \
  --scoring runs/dense_retrieval_002/questions.json \
  --scoring runs/supplement_retrieval_001_primary_ai_consistent/questions.json \
  --scoring runs/supplement_retrieval_005_primary_ai_consistent/questions.json \
  --output reports/label_traceability_001.json
```

在取得最终人工结果后增加 `--manual path/to/final_human_labels.json`。不一致时命令以非零状态退出，并在输出 JSON 中列出缺失、多余和字段不一致项。
