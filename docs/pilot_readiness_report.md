# Pilot Readiness Report

日期：2026-09-06。结论：**可以开始实现最小实验框架；尚未达到正式 P0 / P1 开跑条件。** 这是准备状态报告，不是实验结果报告。

## 已完成

- 读取并保留原始 7 份文档和 1 份 manifest 示例。
- 核实 13 项先行工作的出处或工件身份，分别标记未确认的 venue、官方代码入口和许可事项；记录 10 个相关代码仓库的审计 SHA。
- 实际检查 arXivEdits 开发集：75 篇、188 个版本；可复查脚本和文件 hash 已入库。只抽查了字段和少量片段，没有完成对齐准确率人工审计。
- 补齐 URBC 的段落内部边界、编辑/移动规则、overlap 去重、RER 两种口径、复用身份、PR 多编辑距离、index occurrence 与 payload 的区别。
- 补齐无状态 / 增量接口、KARA 公平缓存、LinkRag source/native 条件、固定检索预算和文档聚类统计。
- 编写中英文 README、协议 v0.2、文献 BibTeX、数据计划和决策记录。指标/适配器规格明确为待实现。

## 尚未通过的门槛

| Gate | 当前状态 | 验收产物 |
| --- | --- | --- |
| G1 数据重建与使用依据 | 字段检查完成；全文完整性、相邻 pair 可用性、逐版本使用/发布决定待完成 | 重建 manifest、异常清单、来源/许可字段、有效样本流程表 |
| G2 对齐准确性 | 未实现统一对齐，未做双人审计 | 20 transitions 审计，至少 10 个双人核对；precision/recall 与指标误差 |
| G3 指标可信 | v0.2 定义与手算预期完成；未执行测试 | metric_validation 中所有核心案例通过，真实 tokenizer offset 通过 |
| G4 五类基线 | 接口与接入限制已规划；适配器未实现 | 同一 canonical 输入、source/payload 可追溯、成本计数和失败行为一致 |
| G5 质量评估 | qrels 与预算规则已设计；未标注/运行 | 固定检索语料池、问题证据与版本标签、模型/运行库锁 |
| G6 强先行工作比较 | KARA 源码局部审计完成；PIC 工件/实现待确认 | 至少 KARA + document-aware 方法；可解释的 cache/成本/质量对比 |
| G7 主研究冻结 | 未开始，取决于 P1 | 最小有意义效应、样本量模拟、primary tests、final split 与 protocol hash |

## 下一批可执行工作

1. 实现 `released_sentence_reconstruction_v1`、来源 span 模型和数据清单；先用已探查的开发分片，完成人工核查。
2. 实现字符对齐和指标；先过合成契约，再比人工修正对齐造成的偏差。
3. 实现 fixed/recursive + exact-cache 的完整逻辑工作量 smoke，之后接 semantic、CDC 与 LinkRag；不要提前把估算写成实际 API/索引耗时。
4. 建立 P0 小质量集并冻结检索仪器；形成首个真实 `reports/pilot_001.md`。
5. 接入 KARA 与 PIC/document-aware，完成 P1 go/no-go。只有这一步才能判断“CDC/KARA 是否已解决大部分问题”。

## 本轮验证范围

数据检查脚本实际运行于固定开发集 JSON，核对文档数、版本数、长度和文件 hash；Markdown 内部链接、JSON/YAML/BibTeX 结构在提交前检查。没有下载模型，没有执行真实 chunking benchmark，也没有产生检索分数。

Zotero Desktop 本地 API 不可用，本轮使用官方来源生成 BibTeX；没有导入或修改 Zotero 文库。
