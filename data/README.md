# 数据保存约定

仓库当前为私有，第三方全文仍仅留本地。当前开发入口为 [数据集试水 001](../docs/dataset_pilot_001.md)：data/processed/pilot_001/ 保存完整候选与五篇正文试水，data/raw/pilot_sources_001/ 保存对应原 PDF，data/interim/pilot_source_audit_001/ 保存来源检查。三篇隔离样本仍留在原候选包中。

第三方数据在 Git 中仅保存来源链接、ID、hash、抽样配置和汇总元数据。`raw/`、`interim/`、`processed/` 下的原文和批量数据均不提交 Git。许可证核查针对原始文本、数据包、注释分别记录。

五篇候选的分块输出保存在 `runs/chunking_pilot_001/`，与冻结数据包分开；其中 `review.html` 可离线查看旧新分块，`chunks.jsonl` 保存完整原文切片。整个 runs 目录不提交 Git，汇总与 manifest 见 [分块报告](../reports/chunking_pilot_001.md)。人工审阅意见另存到 `data/interim/`，不直接填写冻结包内的审核表。

本轮探查来源：

- 仓库：[chaojiang06/arXivEdits](https://github.com/chaojiang06/arXivEdits)
- revision：`113913d68522c1c8428d8e191d5c9bed633da6ce`
- 文件：[data/sentence_alignment/dev.json](https://github.com/chaojiang06/arXivEdits/blob/113913d68522c1c8428d8e191d5c9bed633da6ce/data/sentence_alignment/dev.json)
- SHA-256：`2252147b738a52133f7617b352c7e77639b0efe951adeacb3e371a4cd6dbfadf`

读取前先查看来源的逐版本 license 字段。获取该 JSON 并保存在本地后可运行：

```bash
python3 scripts/inspect_arxivedits.py /path/to/dev.json \
  --source-revision 113913d68522c1c8428d8e191d5c9bed633da6ce \
  --output /path/to/new-probe.json
```

工具不联网、不执行数据中的内容，也不输出句子原文。结果只证明该分片的字段和数量，不证明对齐正确、全文完整或数据可自由重分发。重复运行需使用新的输出路径。
