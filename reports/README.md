# 实验报告

截至 2026-09-07，已有数据准备和基础分块的开发试水结果。正式 P0 / P1、自然对齐指标和检索质量评估尚未完成。跨阶段进度和待办见 [当前工作总览](../docs/pilot_readiness_report.md)。

| 执行记录 | 样本与主要产物 | 结果范围 |
| --- | --- | --- |
| [数据集试水 001](dataset_pilot_001.md) | 10 篇 / 20 版本、20 份 PDF；3 篇隔离、5 篇正文候选；5 个问题草稿与 10 条版本证据 | 重建与来源初查，未运行分块；人工审核仍待完成 |
| [基础分块试水 001](chunking_pilot_001.md) | 5 篇 × 2 版本 × 2 方法；fixed 新版 77 块、0 可复用，recursive 95 块、28 可复用 | 分块与预计工作量，未生成向量、未测检索或自然编辑指标 |

数据记录的机器附件为 [汇总](dataset_pilot_001.json)、[来源检查](dataset_pilot_001_source_checks.json)与 [manifest](../manifests/dataset_pilot_001.json)；分块记录为 [汇总](chunking_pilot_001.json)与 [manifest](../manifests/chunking_pilot_001.json)。包含全文的 JSONL、PDF 和 HTML 只留在本地忽略目录，复现入口见各报告。

实际完成实验后新增唯一编号报告，记录 run manifest、样本范围、失败/NA、成本与质量，不覆盖历史结果。不能以准备报告代替实验报告。
