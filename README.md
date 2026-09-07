<div align="center">

# RAG Chunk Evolution

研究文档持续修订时，RAG 分块的稳定性、维护成本与检索质量。

</div>

<p align="center"><b>简体中文</b> · <a href="./README_EN.md">English</a></p>

## 项目定位

一处小修改可能改变后续 chunk 的边界，使未修改的内容也需要重新向量化。本项目考察不同分块方法在真实文档修订中的表现，并分析编辑类型、边界规则、文档结构和历史复用机制如何影响维护成本。

研究发生在 ingestion / index-time。下游检索器作为固定的质量测量工具。第一阶段开展实证研究；是否有必要提出新算法，取决于强基线之后是否仍有可复现的问题。

**当前状态（2026-09-07，已合入 PR #5）：小批数据、基础分块和更新放大自动诊断已跑通，正在验证测量是否可信，正式 P0 尚未开始。** 已准备 10 篇 / 20 版本的开发试水包并初查对应原 PDF；3 篇因抽取范围问题隔离，5 篇作为正文试水候选，另留压力与文本相同对照各 1 篇。已提供 5 个问答草稿和 10 条版本证据，尚未完成人工审核或正式评测。[数据集说明](./docs/dataset_pilot_001.md) · [数据问题记录](./reports/dataset_pilot_001.md)

这 5 篇的新旧版本已完成 fixed / recursive 分块试水：新版分别得到 77 / 95 个块，其中 0 / 28 个与各自旧版块完整相同，完整覆盖输入正文。[分块说明](./docs/chunking_pilot_001.md) · [实际结果](./reports/chunking_pilot_001.md)

最新自动诊断估计，两篇文档的修改比例约为 0.69% / 4.54%，固定长度方法的新版文字全部落入需重算块，递归方法对应范围为 65.50% / 26.61%。这是未经人工对齐审核的字符统计，不是实测费用或正式指标；实际块长尚未校准，也未生成向量或运行检索，不能据此判断方法优劣。[更新放大诊断](./reports/update_amplification_pilot_001.md)

接下来核对这 5 篇的来源和证据，优先完成 `1309.7626`、`hep-lat-0108006`、`hep-ph-9812485` 三篇的真实修改与分块变化案例，再推进测量验证和 20–30 篇开发扩样。研究取舍见[当前研究方向](./docs/current_direction.md)，已完成事项和后续验收统一维护在[当前工作总览](./docs/pilot_readiness_report.md)。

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

这些是规划规模，尚非已完成实验。进入条件和任务验收见[实验协议](./docs/research_protocol.md)与[准备报告](./docs/pilot_readiness_report.md)。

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
| [当前研究方向](./docs/current_direction.md) | 核心问题、推进顺序，以及是否进入新算法设计的判断条件 |
| [数据集试水 001](./docs/dataset_pilot_001.md) | 十篇来源核查、五篇试水入口、隔离原因、版本证据与复现方法 |
| [基础分块试水 001](./docs/chunking_pilot_001.md) | fixed / recursive 实际规则、复用条件、输出和复现方法 |
| [更新放大诊断 001](./reports/update_amplification_pilot_001.md) | 五篇自动修改与重算诊断、结果限制和三个待核查案例 |
| [执行报告索引](./reports/README.md) | 已运行的数据准备、分块和自动诊断；与正式评测区分 |
| [实验协议](./docs/research_protocol.md) | 阶段、控制变量、检索、统计和 go/no-go 条件 |
| [指标定义 v0.2](./docs/metric_definitions.md) | 字符边界对齐、token 计量、复用、传播半径与异常情况 |
| [指标验证清单](./docs/metric_validation.md) | 实现前需要通过的手算案例 |
| [数据可行性](./docs/arxivedits_feasibility.md) | arXivEdits 实际结构检查、限制和后续数据工作 |
| [文献审计](./docs/literature_audit.md) | 一手来源、发表状态、代码、许可证和研究重叠 |
| [当前工作总览](./docs/pilot_readiness_report.md) | 研究目的、已完成事项、剩余门槛和下一批验收 |
| [决策日志](./docs/decision_log.md) | 本轮口径调整及待定项 |
| [配置示例](./research_manifest.example.yaml) | 规划配置；含待填字段，不能作为已冻结运行记录 |
| [参考文献](./references.bib) | 可导入文献管理器的 BibTeX；本轮未同步到 Zotero |

原始交接材料保存在 [docs/handoff](./docs/handoff/INDEX.md)，当前执行以以上文档为准。

## 可运行内容

数据试水工具可固定下载、重建和验证少量开发样本。Python 3.12+ 与 uv，在仓库根目录执行：

    uv sync --locked
    uv run python scripts/dataset_pilot.py fetch
    uv run python scripts/dataset_pilot.py build --output data/processed/pilot_local_001
    uv run python scripts/dataset_pilot.py validate --output data/processed/pilot_local_001
    uv run pytest -q

打开生成目录中的 review.html 检查样本。每次生成使用新目录；正文、PDF 与网页留在本地。原 PDF 获取、来源审计和文件字段见[数据集说明](./docs/dataset_pilot_001.md)。这个流程不调用模型，也不运行分块方法比较。

在重建的数据包上继续运行基础分块，打开新运行目录中的 review.html 查看每个块：

    uv run python scripts/chunking_pilot.py --pack data/processed/pilot_local_001 --output runs/chunking_local_001

该步骤使用固定的 5 篇 smoke 输入，估算相同完整文本的复用；不执行模型。[参数和结果字段](./docs/chunking_pilot_001.md)

在同一数据包上运行更新放大自动诊断：

    uv run python scripts/update_amplification_pilot.py --pack data/processed/pilot_local_001 --output runs/update_amplification_local_001

每次使用新输出目录，查看生成的 `summary.json` 和 `report.md`。脚本重新运行两种基础分块，并用分层文本匹配估算修改与重算范围，不调用 embedding 或外部 LLM。自动匹配尚未经人工审核，不替代正式 ER/UAF 指标。[诊断范围与结果](./reports/update_amplification_pilot_001.md)

原有标准库结构探查脚本仍可使用：

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

脚本输出文档 / 版本数量、词数概况、许可证字段和固定随机样本的结构摘要，不输出原文。已核查的数据版本与文件 SHA-256 见 [manifest](./manifests/arxivedits_dev_probe.json)；数据下载和保存约定见 [data/README.md](./data/README.md)。

## 许可证与贡献

本项目尚未选定项目许可证，仓库当前为私有。外部论文、代码、权重与数据各自的许可记录在文献审计中；仓库保存原创实现、配置、来源链接和汇总，第三方语料全文、PDF、tokenizer 与本地检查网页不提交 Git。

请通过独立分支和 PR 提交变更。指标口径变更必须更新版本和决策日志，保留失败运行与负面结果；已有报告不覆盖。
