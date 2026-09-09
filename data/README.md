# 数据保存约定

下一轮按[补充数据要求](../docs/revision_dataset_requirements.md)准备；24 篇 / 48 题是目标，具体获取名单和预算尚待冻结。新补充集与下列旧来源、标签、报告和人工事件分开，不能覆写。

改动覆盖测试另存于 `data/raw/revision_coverage_001` 和 `runs/revision_coverage_sources_002`；最终结果为 `runs/revision_coverage_003`，重复运行是 `_003_replay`。原六篇仅增加版本及程序编辑，不增加独立文档。失败、中断、短正文排除和固定 upstream 文件全部保留；[结果与缺口](../reports/revision_coverage_001.md)。

当前比较来源在 `data/raw/comparison_preparation_001` / `_002`。最终 26 篇正文见 `runs/comparison_sources_curated_002`；校准的 6 篇来自 `runs/calibration_sources_002`，按文档和中英主题组隔离。逐候选失败、排除、来源污染及替换全部保留。来源 URL、版本 ID、hash 与配置可公开记录，正文与批量数据不提交。

52 个逐版草稿问题在 `data/interim/comparison_questions_001.json`，原稿规格在同目录 `comparison_question_specs_001.json`，不能冒充人工 gold。当前[6 项人工入口](../docs/human_review_004.md)材料在 `runs/review_comparison_next_002`，进度页及旧 18 项在 `runs/review_comparison_002`；共用状态目录 `data/interim/review_workbench_001`，按 packet_id 分开保存。原双语来源仍在 `data/raw/wikipedia_bilingual_001`，旧材料包 `runs/wikipedia_bilingual_materials_002` 不改写。

权重、tokenizer 与向量缓存保存在 `.cache`；BGE-M3 固定文件的 hash 见 `manifests/bge_m3_runtime_001.json`。向量缓存只是复跑加速，不能把跨文档缓存命中算作研究中的更新节省。旧 Simple English Wikipedia、中文探针、IteraTeR 与论文材料均保留，不混入新统计。

仓库当前为私有，第三方全文仍仅留本地。此前论文开发入口为 [数据集试水 001](../docs/dataset_pilot_001.md)：data/processed/pilot_001/ 保存完整候选与五篇正文试水，data/raw/pilot_sources_001/ 保存对应原 PDF，data/interim/pilot_source_audit_001/ 保存来源检查。三篇隔离样本仍留在原候选包中。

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
