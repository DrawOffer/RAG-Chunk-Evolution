<div align="center">

# RAG Chunk Evolution

研究文档持续修订时，RAG 分块的稳定性、维护成本与检索质量。

</div>

> **封存说明（2026-10-29）**：本仓库此后只作 C060 论文（AIBDCC 2026，arXiv 2610.31019）的归档与复现入口，不再开发。后续工作在 `ottercoconut/embeddings-under-edit`（私有）进行；该仓库迁入了本仓库的全部文档以及 `configs/`、`manifests/`、`reports/` 的只读快照（提交 `8f7e833`）。决策见 `docs/decision_log.md` D062 与新仓库的 D063。本仓库 `runs/` 从未入库，C060 冻结运行只存在于作者本地。

<p align="center"><b>简体中文</b> · <a href="./README_EN.md">English</a></p>

## 项目定位

一处小修改可能改变后续 chunk 的边界，使未修改的内容也需要重新向量化。本项目考察不同分块方法在真实文档修订中的表现，并分析编辑类型、边界规则、文档结构和历史复用机制如何影响维护成本。

本轮收紧为已有方法的实证比较：文档更新后重算多少未改内容、为什么重算，以及检索效果怎样。核心比较为固定长度、递归分块和一个已有 CDC 实现（根据附近内容决定切点）；新算法、百科之外的语料和大规模方法扩展暂缓。下游检索器仅作为固定的质量测量工具。[当前方向](./docs/current_direction.md)

**Issue #11 已停止扩大采集并进入最终论文交付。** 最终取得 93 篇 / 186 题；新实验主组 76 篇、来源疑点组 17 篇。与旧主组合并后的论文统计为主组 120 篇（共同成功 116 篇）、诊断组 23 篇，原采集缺口如实保留。40 项人工抽查已完成（39 同意、1 不同意）；正文、表图和检查表现按 `paper_summary_002` 口径更新。[采集结论](./reports/phase7_refill_summary_003.md) · [新实验](./reports/supplement_experiment_002.md) · [合并统计](./reports/paper_summary_002.md) · [人工抽查](./reports/label_spot_check_002.md)

**上一轮开发实验：26 篇中英文百科文章的真实修订、三种切法和固定模型检索。** 中文 11 篇、英文 15 篇；另用 6 篇独立文章校准参数。52 个问题仍是待人工核验的草稿。旧 6 篇上的 402 个改动案例也已用冻结参数重跑，失败照常保留。[本轮结果与限制](./reports/comparison_001.md)

**上一批核对材料为 3 个问题，共 6 项，意见继续保留。** 问题、答案草稿和黄色原文依据已准备好，所有人共用进度。[打开研究进度](http://127.0.0.1:8876/?view=study) · [直接开始核对](http://127.0.0.1:8876/next/) · [使用说明](./docs/human_review_004.md)。之前的 18 项及已保存记录保留在原入口。

这轮还不能形成确定的方法排名：所测 CDC 有 1/26 篇处理失败；新文章上的块长差异仍约 17%–19%；草稿问题较容易，人工证据与自然文字对齐审核尚未完成。自然编辑量和更新放大率继续保留 NA。当前协议 v0.9、指标 v0.2；上述已运行实验仍保留 v0.7 标签；没有访问最终留出集。[当前工作总览](./docs/pilot_readiness_report.md)

旧论文的十篇准备、五篇分块试水、三篇机制核查，以及此前简单英语和双语试审，都是保留的开发历史。各次结果见[报告索引](./reports/README.md)，不与新 26 篇混算。

**补充的 24 篇 / 48 题现已跑完三种分片与固定模型检索，无需逐题人工标注。** 18 篇列主组、6 篇来源疑点单列。CDC 在 1 篇中文文章上失败；共同成功子集中，按段落切分平均重算最少。中文主组缺少大改动，实际块长差异约 23%，不能据此宣布普遍排名。AI 依据找回只作探索性证据，正式自然编辑量和更新放大率仍为 NA。[新实验报告](./reports/supplement_experiment_001.md) · [查看结果](http://127.0.0.1:8876/supplement/) · [复现说明](./docs/automatic_evaluation_002.md)。

[数据要求](./docs/revision_dataset_requirements.md)仍保留四档修改及答案改变、新增、消失和依据移动目标。本批 75% 的问题直接涉及修改，但特大修改、答案改变、原句搬移与中文可信大改动仍有覆盖缺口。旧材料、问题、人工意见和历史报告不改写。

## 研究内容

| 问题 | 计划测量的内容 |
| --- | --- |
| 重算多少？ | 完整输入 token 数、未改原文的重算量，同时检查编辑量与实际块长 |
| 为什么重算？ | 改写与删除接缝、切点变化、旧块布局，以及抽取或对齐问题 |
| 检索效果怎样？ | 同一模型、文档池和文字预算内，能否找到 AI 复核标签中的充分证据，明确未经完整人工验证 |

主实验采用独立 chunk embedding，复用条件是**完整 embedding 输入及模型配置相同**。真实修订和受控编辑分开报告，统计以文档为聚类单位。CDC 为本轮核心比较；KARA 必须评估接入，条件满足时补充实测，未完成时明确限制结论。[完整协议 v0.9](./docs/research_protocol.md)

## 首轮实验

1. **测量验证**：至少 12 类手算合同；自然对齐的独立验证尚未完成，相关指标保持 NA，不阻塞重算输入量与 AI 检索诊断。
2. **核心比较**：中英文百科分别记录，后续比较合计目标 20–30 篇，不含参数校准文档；比较 fixed、recursive 和一个已有 CDC 实现。名单、实际块长和配置先冻结再运行。
3. **质量与报告**：至少 10 篇上的 30–50 个不同问题，逐版本程序校验与 AI 复核，结果仅作探索性依据；使用一个固定模型，报告计算量、检索质量、原因与不确定性。

这些是开发阶段的验收目标：当前已运行 26 篇和 52 个草稿问题，但人工审核与完整验收未通过，也不保证统计充分。原 dev 的 75 篇仍全部为 development，不重命名为 final；原大规模 P1 / Main 暂缓。当前协议为 v0.9，指标公式仍为 v0.2，历史报告不改标。[实验协议](./docs/research_protocol.md) · [准备报告](./docs/pilot_readiness_report.md)

## 工程与关联项目

计划流程：版本数据 → 原文坐标与对齐 → 无状态 / 有状态分块适配器 → 统一复用与成本计算 → 固定检索评估 → 可追溯报告。

| 仓库 | 关系 |
| --- | --- |
| [ql-link/RAG-Chunk-Evolution](https://github.com/ql-link/RAG-Chunk-Evolution) | 独立研究协议、评测框架与实验记录 |
| [ql-link/LinkRag](https://github.com/ql-link/LinkRag) | 暂缓接入的结构感知基线；恢复时固定 Git SHA，仅使用分块能力 |

本研究不复用 LinkRag-Eval 的融合、reranker 或事实冲突方法。LinkRag 的原生派生块和内容变换需要单独核查，不能直接当作普通无损切分器。[基线接入规划](./docs/baseline_plan.md)

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [RAG 分块演化研究综述与实验方案](./docs/research_overview_and_experimental_plan.md) | 研究导读、核心问题与论点、当前进展、完整实验流程及分阶段验收 |
| [当前研究方向](./docs/current_direction.md) | 本轮三个问题、必做与暂缓范围、交付及结论边界 |
| [数据集试水 001](./docs/dataset_pilot_001.md) | 十篇来源核查、五篇试水入口、隔离原因、版本证据与复现方法 |
| [基础分块试水 001](./docs/chunking_pilot_001.md) | fixed / recursive 实际规则、复用条件、输出和复现方法 |
| [更新放大诊断 001](./reports/update_amplification_pilot_001.md) | 五篇自动修改与重算诊断、结果限制和三个机制案例入口 |
| [1309.7626 单篇核查](./reports/revision_case_1309_7626_001.md) | 未改整块跨越旧切点的证据、原 PDF 检查、抽取问题与单列受控对照 |
| [后续两篇核查](./reports/revision_followup_002.md) | 边界牵连的适用范围、删除接缝与引用清理遗漏的来源追踪 |
| [执行报告索引](./reports/README.md) | 已运行的数据准备、分块和自动诊断；与正式评测区分 |
| [实验协议](./docs/research_protocol.md) | 阶段、控制变量、检索、统计和 go/no-go 条件 |
| [指标定义 v0.2](./docs/metric_definitions.md) | 字符边界对齐、token 计量、复用、传播半径与异常情况 |
| [核心指标手算验证 001](./reports/core_metric_contracts_001.md) | 20 个手算案例、13 项 tokenizer 检查、删除/重复/移动与 NA 处理 |
| [指标验证清单](./docs/metric_validation.md) | 已通过的核心数值合同、自然审计与扩展指标待办 |
| [数据可行性](./docs/arxivedits_feasibility.md) | arXivEdits 实际结构检查、限制和后续数据工作 |
| [文献审计](./docs/literature_audit.md) | 一手来源、发表状态、代码、许可证和研究重叠 |
| [当前工作总览](./docs/pilot_readiness_report.md) | 研究目的、已完成事项、剩余门槛和下一批验收 |
| [决策日志](./docs/decision_log.md) | 本轮口径调整及待定项 |
| [配置示例](./research_manifest.example.yaml) | 规划配置；含待填字段，不能作为已冻结运行记录 |
| [参考文献](./references.bib) | 可导入文献管理器的 BibTeX；本轮未同步到 Zotero |

原始交接材料保存在 [docs/handoff](./docs/handoff/INDEX.md)，当前执行以以上文档为准。

## 可运行内容

当前本地实验、模型依赖、数据重建与重跑命令见[检索开发记录](./docs/retrieval_diagnostic_001.md)；核对台启动和服务器部署见[前端说明](./web/review/README.md)。运行向量模型时使用 `uv sync --locked --extra embedding`，避免普通同步移除可选模型依赖。以下命令是旧论文开发流程，继续保留。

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

验证本轮核心指标，不读取论文语料、不调用模型：

    uv run --locked python scripts/metric_contract_validation.py --output runs/core_metrics_local_001

该命令使用原创手算 fixtures 和本地固定 hash 的 tokenizer，保存结果与协议快照；缺文件或核对失败会保留失败 manifest，输出目录不能复用。[范围与结果](./reports/core_metric_contracts_001.md)

原有标准库结构探查脚本仍可使用：

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

脚本输出文档 / 版本数量、词数概况、许可证字段和固定随机样本的结构摘要，不输出原文。已核查的数据版本与文件 SHA-256 见 [manifest](./manifests/arxivedits_dev_probe.json)；数据下载和保存约定见 [data/README.md](./data/README.md)。

## 许可证与贡献

本项目尚未选定项目许可证，仓库当前为私有。外部论文、代码、权重与数据各自的许可记录在文献审计中；仓库保存原创实现、配置、来源链接和汇总，第三方语料全文、PDF、tokenizer 与本地检查网页不提交 Git。

请通过独立分支和 PR 提交变更。指标口径变更必须更新版本和决策日志，保留失败运行与负面结果；已有报告不覆盖。
