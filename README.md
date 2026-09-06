<div align="center">

# RAG Chunk Evolution

研究文档持续修订时，RAG 分块的稳定性、维护成本与检索质量。

</div>

<p align="center"><b>简体中文</b> · <a href="./README_EN.md">English</a></p>

## 项目定位

一处小修改可能改变后续 chunk 的边界，使未修改的内容也需要重新向量化。本项目考察不同分块方法在真实文档修订中的表现，并分析编辑类型、边界规则、文档结构和历史复用机制如何影响维护成本。

研究发生在 ingestion / index-time。下游检索器作为固定的质量测量工具。第一阶段开展实证研究；是否有必要提出新算法，取决于强基线之后是否仍有可复现的问题。

**当前状态（2026-09-06）：最小诊断链路已跑通。** 已实现数据重建、精确字符对齐、fixed/recursive、缓存与核心指标；55 项测试通过，并完成 5 篇真实文档 × 2 方法的工作量诊断。尚未完成双人对齐审计、检索评测或正式 P0/P1，不能据此判断方法优劣。[诊断报告](./reports/diagnostic_001.md)

## 研究内容

| 问题 | 计划测量的内容 |
| --- | --- |
| 局部编辑会影响多远？ | 内容对齐后的边界变化、传播距离、未变内容的重新计算量 |
| 静态质量排序是否保持？ | 初始版本与后续版本的证据检索质量、累计维护成本 |
| 差异由什么机制引起？ | 插入位置、标题变化、全局阈值、块大小约束与缓存范围 |
| 什么配置更合适？ | 在相同质量、上下文预算和编辑规模下比较成本，报告 Pareto 前沿 |

主实验采用独立 chunk embedding，复用条件是**完整 embedding 输入及模型配置相同**。真实修订和受控编辑分开报告，统计以文档为聚类单位。KARA 和 CDC 是必须认真比较的已有工作。[完整协议](./docs/research_protocol.md)

## 首轮实验

1. **准备与测量验证**：确认数据可重建，验证人工可计算的边界、复用与编辑案例。
2. **P0 smoke**：20–50 篇文档，每篇至少一个合法版本对；比较 fixed、recursive、semantic、LinkRag 和 CDC。连续版本子集单独报告。
3. **P1 pilot**：100–300 次版本变化，加入 KARA 和文档感知分块；建立 60–100 个证据标注问题的质量子集。
4. **主研究冻结**：通过准备检查和可行性判断后，冻结数据划分、模型、配置与主要检验。

这些是协议规定的后续规模；当前 5 篇诊断尚未达到 P0。进入条件和任务验收见[实验协议](./docs/research_protocol.md)与[准备报告](./docs/pilot_readiness_report.md)。

## 工程与关联项目

计划流程：版本数据 → 原文坐标与对齐 → 无状态 / 有状态分块适配器 → 统一复用与成本计算 → 固定检索评估 → 可追溯报告。

| 仓库 | 关系 |
| --- | --- |
| [ql-link/RAG-Chunk-Evolution](https://github.com/ql-link/RAG-Chunk-Evolution) | 独立研究协议、评测框架与实验记录 |
| [ql-link/LinkRag](https://github.com/ql-link/LinkRag) | 固定 Git SHA 的结构感知基线；仅接入分块相关能力 |

本研究不复用 LinkRag-Eval 的融合、reranker 或事实冲突方法。LinkRag 的原生派生块和内容变换需要单独核查，不能直接当作普通无损切分器。[基线接入规划](./docs/baseline_plan.md)

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [最小框架与复现](./docs/diagnostic_harness.md) | 实际实现、固定配置、trace、指标范围与运行方法 |
| [首轮诊断报告](./reports/diagnostic_001.md) | 五篇文档的描述统计、失败/不确定性、块长与复现记录 |
| [实验协议](./docs/research_protocol.md) | 阶段、控制变量、检索、统计和 go/no-go 条件 |
| [指标定义 v0.3](./docs/metric_definitions.md) | 字符边界对齐、token 计量、复用、传播半径与异常情况 |
| [指标验证清单](./docs/metric_validation.md) | 实现前需要通过的手算案例 |
| [数据可行性](./docs/arxivedits_feasibility.md) | arXivEdits 实际结构检查、限制和后续数据工作 |
| [文献审计](./docs/literature_audit.md) | 一手来源、发表状态、代码、许可证和研究重叠 |
| [准备报告](./docs/pilot_readiness_report.md) | 已完成事项、尚未完成的门槛 |
| [决策日志](./docs/decision_log.md) | 本轮口径调整及待定项 |
| [配置示例](./research_manifest.example.yaml) | 规划配置；含待填字段，不能作为已冻结运行记录 |
| [参考文献](./references.bib) | 可导入文献管理器的 BibTeX；本轮未同步到 Zotero |

原始交接材料保存在 [docs/handoff](./docs/handoff/INDEX.md)，当前执行以以上文档为准。

## 可运行内容

Python 3.12+，依赖由 `uv.lock` 固定。从仓库根目录运行：

```bash
uv sync --locked
uv run chunkevo fetch-assets --config configs/diagnostic_001.json
uv run pytest -q
uv run chunkevo diagnose --config configs/diagnostic_001.json
```

下载与核验固定版本数据和 tokenizer，**不下载 embedding 权重、不调用模型**。输出保存到唯一 `runs/<id>/`，包含汇总、逐块缓存 trace 和可打开的 `diagnostic.html`。真实 tokenizer 测试在缺文件时会显式 skip，因此请先执行 fetch-assets。[详细说明](./docs/diagnostic_harness.md)

原有标准库数据结构探查工具仍可独立使用：

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

脚本输出文档 / 版本数量、词数概况、许可证字段和固定随机样本的结构摘要，不输出原文。已核查的数据版本与文件 SHA-256 见 [manifest](./manifests/arxivedits_dev_probe.json)；数据下载和保存约定见 [data/README.md](./data/README.md)。

## 许可证与贡献

本项目尚未选定项目许可证，仓库当前为私有。外部论文、代码、权重与数据各自的许可记录在文献审计中；仓库保存原创实现、规划、来源链接和汇总结果，第三方语料全文、tokenizer 与完整原文 trace 留在本地忽略目录。

请通过独立分支和 PR 提交变更。指标口径变更必须更新版本和决策日志，保留失败运行与负面结果；已有报告不覆盖。
