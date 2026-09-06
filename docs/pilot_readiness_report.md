# Pilot Readiness Report

日期：2026-09-06。结论：**最小框架和 5 篇 × 2 方法的诊断已完成；尚未达到正式 P0 / P1 条件。** 本文记录门槛状态，实际结果见[首轮诊断](../reports/diagnostic_001.md)。

## 已完成

- 读取并保留原始 7 份文档和 1 份 manifest 示例。
- 核实 13 项先行工作的出处或工件身份，分别标记未确认的 venue、官方代码入口和许可事项；记录 10 个相关代码仓库的审计 SHA。
- 实际检查 arXivEdits 开发集：75 篇、188 个版本；可复查脚本和文件 hash 已入库。只抽查了字段和少量片段，没有完成对齐准确率人工审计。
- 补齐 URBC 的段落内部边界、编辑/移动规则、overlap 去重、RER 两种口径、复用身份、PR 多编辑距离、index occurrence 与 payload 的区别。
- 补齐无状态 / 增量接口、KARA 公平缓存、LinkRag source/native 条件、固定检索预算和文档聚类统计。
- 编写中英文 README、协议、文献 BibTeX、数据计划和决策记录。
- 实现抽取句子重建、Unicode 来源坐标、候选组/字符对齐、fixed/recursive、previous-version 精确缓存、核心指标 v0.3-diagnostic、逻辑索引计数与 trace。
- 55 项合成/集成测试通过；真实 tokenizer 已固定 revision/hash。5 篇 × 2 方法成功生成工作量估计、停用 hints 的敏感性和本地原文诊断。

## 尚未通过的门槛

| Gate | 当前状态 | 验收产物 |
| --- | --- | --- |
| G1 数据重建与使用依据 | 五篇 v1/v2 可重建，保存许可字段与 hash；原 PDF 完整性未验证，原文仅本地使用 | 扩展数据清单、异常与来源恢复审计 |
| G2 对齐准确性 | 自动对齐和候选敏感性已实现，未做双人审计；低可比覆盖个案需优先核对 | 20 transitions 审计，至少 10 个双人核对；precision/recall 与指标误差 |
| G3 指标可信 | 55 项测试通过；核心手算、真实 offset、NA 与缓存合同已验证；自然对齐误差、historical/CMC 等仍待验证 | 完成剩余功能合同与人工修正指标偏差检查 |
| G4 五类基线 | fixed/recursive 已运行；semantic、CDC、LinkRag 尚未接入 | 同一 canonical 输入、source/payload 可追溯、成本计数和失败行为一致 |
| G5 质量评估 | qrels 与预算规则已设计；未标注/运行 | 固定检索语料池、问题证据与版本标签、模型/运行库锁 |
| G6 强先行工作比较 | KARA 源码局部审计完成；PIC 工件/实现待确认 | 至少 KARA + document-aware 方法；可解释的 cache/成本/质量对比 |
| G7 主研究冻结 | 未开始，取决于 P1 | 最小有意义效应、样本量模拟、primary tests、final split 与 protocol hash |

## 下一批可执行工作

1. 用本地 `diagnostic.html` 优先核查对齐敏感、重复和低可比覆盖片段，再扩展至 20 transitions 人工审计；记录修正前后方法差值。
2. 补入 historical-cache/回滚、连续版本 CMC 和派生块测量合同；已有核心测试不能替代这些功能。
3. 接入 semantic、CDC 与 LinkRag，扩展到 20–50 篇 P0；增加实际块长可比条件，估算与实测成本继续分开。
4. 建立 P0 小质量集并冻结检索仪器；形成首个真实 `reports/pilot_001.md`。
5. 接入 KARA 与 PIC/document-aware，完成 P1 go/no-go。只有这一步才能判断“CDC/KARA 是否已解决大部分问题”。

## 本轮验证范围

固定 dev JSON 的五个真实版本对已重建和分块，输出逐条指标与来源/缓存 trace。报告包含实际 tokenizer 输入数，模型请求数为 0，没有下载 embedding 权重、执行推理或产生检索分数。运行成功不说明对齐已获人工认可；描述统计不能作为性能结论。

Zotero Desktop 本地 API 不可用，本轮使用官方来源生成 BibTeX；没有导入或修改 Zotero 文库。
