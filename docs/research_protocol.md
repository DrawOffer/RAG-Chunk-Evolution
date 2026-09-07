# 实验协议 v0.2

协议版本：v0.2（2026-09-06）；执行状态更新：2026-09-07（已合入 PR #5）。已完成十篇数据准备、五篇 fixed / recursive 开发试水和更新放大自动诊断，尚未预注册或达到正式 P0 / P1 验收条件。以下阈值仍是项目的工程起点，不能写成领域共识或已有发现。

基础分块已测完整文本的潜在复用和预计输入量；后续 [自动诊断](../reports/update_amplification_pilot_001.md)用分层文本匹配估算修改与重算字符，尚未经 G2 人工对齐审核，不替代本协议的正式 ER/UAF 等指标。embedding 和检索仍未执行。执行范围、剩余门槛与最近待办见 [当前工作总览](pilot_readiness_report.md)；本次状态更新不修改协议的指标、样本量起点或通过条件。

## 1. 研究问题与边界

研究文档自然修订与受控编辑后，不同分块方法的边界变化、embedding 复用、维护成本和检索质量。RQ1 测稳定性，RQ2 比较静态与动态排序，RQ3 解释机制，RQ4 描绘质量与维护成本的权衡。

主实验使用独立 chunk embedding。固定检索器、相似度与检索预算；不优化融合、reranker、生成或事实冲突处理。LinkRag 是固定版本的真实系统基线。KARA/CDC 的复用机制属于先行工作，不能据此宣称新算法。[文献审计](literature_audit.md)

本研究的指标构造仍待验证。未发现显著差异、或发现已有基线已足够，均属于有效结论。

## 2. 实验单元与数据划分

最小观测为 `document_id, old_version, new_version, method, config, seed`。自然修订和受控编辑使用不同 cohort。实际完整相邻版本才构成主 transition；跳过中间版本的比较标为 nonconsecutive，不计入连续维护主结果。

arXivEdits 开发集可用于工具开发和 P0；其文件结构已初查，但语料可用性并未全部通过。[数据检查](arxivedits_feasibility.md)

- 同一原始文档的全部版本、受控编辑与问题保持在同一划分。跨语料重复的 arXiv ID / 来源 ID 也按组隔离。
- P0 和参数校准文档不能进入主研究 final held-out。先按文档固定 development / pilot / final 分组并保存 hash，再运行方法。原数据的 train/dev/test 名称不等于本研究划分。
- 真实修订保留完整分布，按编辑比例、位置、长度、结构密度分层。`0 < ER <= 0.05` 暂作为 local-small，`ER > 0.5` 暂作为 large-rewrite，均为项目约定；不静默删除中间区间。
- 段落移动独立分层，记录移动范围及起止位置，不能仅凭文本改动量小就称为局部编辑。
- 结构标记、占位符密度、来源恢复程度进入 dataset card。缺少真实表格 / 公式信息时，不声称验证了这些自然结构编辑机制。

## 3. 阶段与验收

| 阶段 | 工作量起点 | 产物与进入下一阶段的条件 |
| --- | --- | --- |
| R0 准备 | 13 项先行工作；一个实际数据分片 | 记录一手出处、许可 / 接入不确定项；数据结构探查、指标规格和接口规格 |
| R1 测量验证 | 至少 12 类合成契约案例；20 个自然 transition 人工对齐审计 | 合成案例可手算；量化对齐 precision/recall、重复匹配歧义与指标偏差；故障显式计数 |
| P0 smoke | 20–50 篇文档，至少一个 transition / 篇；五类基线 | manifest 可复跑；边界/来源/缓存不变量通过；记录覆盖率、块大小、失败率、成本。至少 10 篇、20–30 个问题验证 qrels 流程 |
| P1 pilot | 至少 50 篇文档，100–300 transitions；七类核心基线 | KARA 和 document-aware 方法；20–30 篇、60–100 个问题的质量子集；按文档聚类估计不确定性 |
| Main | 由 P1 的方差、文档相关性和目标精度确定 | 锁定方法、数据、模型、阈值、主对比和分析脚本，保存预注册版本；最后才读取 final held-out 结果 |

这些规模不代表现有数据已经满足。计算或数据不足时缩小范围并记录，不复制 transition 凑样本。连续历史不足时，pair 与 sequence 结论分开；不能把独立版本对串成虚构序列。

R1 人工审计覆盖精确匹配、局部改写、重复段落、移动、结构编辑和大改写。两位审阅者独立核对其中至少 10 个 transition 的抽样对齐，讨论分歧后形成参考标注。当前只有代理做过字段与片段检查，不能计作两人审计。

## 4. 公平比较

统一 canonical 文本及来源映射。分块器不能读取旧新对齐标签、人工编辑位置或问题答案。结构信息应能从同一输入确定性获得；额外信息作为单独条件披露。

P0 起点：target=512 tokens、overlap=0；敏感性 target=256/1024、overlap=64。tokenizer 候选为固定 revision 的 BGE-M3 tokenizer。不同方法的 target 含义不同，必须报告实际 P10/P50/P90 块长、块数、越界率、内容覆盖率和派生内容比例。

同一 target 的结果只说明同一配置标签下的表现。P1 另外在 development 文档上用相同数量的候选配置校准实际中位块长，冻结后给出长度可比的比较；不在 held-out 上为每个方法寻找最优点。无法进入共同长度区间的方法单列。

主比较的 embedding payload 为原文 chunk，不拼标题、版本号、路径或摘要。另设 native-payload 条件保留各系统原生上下文；所有附加内容及生成成本都计入。LinkRag 的限制见[基线计划](baseline_plan.md)。

## 5. 缓存、历史状态与费用

| Policy | 说明 |
| --- | --- |
| full-reembed 参考 | 相同 chunk 输出，每次重算全部 payload；是成本参照，不是分块基线 |
| previous-version 主条件 | 同一文档上一个已完成版本的 payload 缓存；所有方法均可精确复用，KARA 额外使用旧 chunk 布局 |
| historical-cache 敏感性 | 同一文档截至当前的全部历史 payload；预先声明容量、淘汰规则及回滚命中 |

跨文档复用另做 sensitivity；不能只给 KARA 全库缓存。每个方法和配置有独立 cache namespace。可以共享物理计算以省钱，但必须同时记录各方法隔离缓存下的逻辑计数和实际执行量。

新版本内相同 payload 只需计算一次，index occurrence 可以有多个。正文相同与 embedding 输入相同分开判定。向量复用键不含顺序索引或版本 ID；metadata 更新单独计数。旧状态输入和输出可序列化并保存 hash。

分项记录：预处理、句子 embedding、摘要生成、最终 chunk embedding、缓存查找和索引写入。不能仅以最终 chunk embedding 的节省代表 semantic/PIC 的总节省。冷启动、热启动、初始建库和更新成本分别报告。

P0 可先不计算向量，只测逻辑失效量，输出标注 `estimated_workload`。实际运行 embedding / index 后才能报告对应耗时、API 调用和物理写入。文档内随机化方法运行顺序；同硬件 / batch 重复计时，记录热身、精度、线程和硬件。

## 6. 固定检索与证据标注

首个候选为 [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3)，仅用 dense 向量，归一化后精确相似度搜索；不使用 sparse、multi-vector 或融合。模型卡给出最长 8192 tokens；检查包含特殊 token 的完整输入，超长显式失败或进入已声明的特殊分层，禁止静默截断。模型、运行库与硬件尚待 smoke 后冻结。

建立固定多文档检索语料池。每次仅替换当前目标文档版本，其他文档和版本作固定 distractors，所有方法共享原始文档池。禁止按问题的文档 ID 预过滤或只在答案文档内检索。

qrels 至少含 `query_id, query_text, source_document_id, version_id, evidence_span_sets, answerability, annotation_provenance`。一个 evidence set 可以含多个需要共同覆盖的 span；多个 set 表示可替代的充分证据。标注人员不看方法输出。正文与证据具备发布依据后才公开，否则发布 ID/hash 和重建步骤。

- 证据未变问题可通过内容对齐迁移到新版本，仍需核验。
- 修改相关问题逐版本重标。失去答案的标 unanswerable，单列，不混入召回分母。
- 主指标为预算内充分证据覆盖率 `EvidenceRecall@B`；P1 起点 B=2048 payload tokens，敏感性 B=4096。按排名装入完整 chunk，放不下则跳过并继续，不隐式截断；最多考察前 100 个结果，记录候选上限和跳过数。
- 同时报 `EvidenceRecall@K`、`MRR@K`（K=5/10/20）和证据 precision。块长不同的 top-K 不能单独证明质量优劣。
- 证据按原文 span 并集计分；重复 chunk 不重复得分，实际传入的重复 token 仍消耗预算。
- nDCG 仅在独立稳定的分级相关性方案成立时增加，不能按某方法生成的 chunk 数量构造理想排名。

完整覆盖一个充分证据集合才令问题的 EvidenceRecall=1；部分覆盖比例作诊断。EvidencePrecision 定义为检索到的原文并集中属于该问题有效证据的字符数 / 检索到的原文并集字符数；分母为零则 NA，并另报完整 payload 中不可映射附加内容的比例。MRR 中相关 chunk 指单个 chunk 足以覆盖至少一个充分证据集合；需要跨块合取的问题单列。

## 7. 机制实验

各划分内部使用隔离的源文档构造已知编辑。首批 10 篇文档，每篇取约 10%/50%/90% 三种位置，分别插入、删除、局部替换一个长度已记录的文本块；标题层级、段落移动、表格、前缀插入另设案例。首轮不做所有因素的笛卡尔积。

每对受控样本只改一个因素。semantic 比较固定阈值与逐文档分位数阈值；PIC 类比较重新生成摘要与冻结摘要（后者仅作机制干预）；LinkRag 比较 noop 与显式第二阶段。无编辑重复运行测算法随机性。

自然修订回归用于关联解释；因果措辞主要依据受控干预。长度、结构等协变量取编辑前值，避免把方法产生的块数当作前置混杂变量。

## 8. 统计与 go/no-go

主要 estimand：先在文档内平均有效 transition，再在文档间平均。宏平均为主，token 加权微平均另列。每项指标报有效文档数、transition 数、NA 原因及失败率；不因某方法失败而悄悄缩小比较集。

P1 使用按文档的 paired bootstrap（起点 2000 次，95% CI），一次抽样带入同文档的全部版本、方法、问题和种子，配对差值按文档汇总。探索性回归采用 `log1p(UAF) ~ method + pre_edit_length + ER + edit_type + structure_density + method:edit_type + (1|document)`，只用于 UAF 有定义的组。样本不足则分层描述，不强行拟合。P1 不承担最终显著性宣称。

主研究前确定主对比、最小有意义效应与质量容忍幅度。目前提议相对 fixed 的 RER_compute 绝对差 0.10、EvidenceRecall@2048 非劣幅度 0.03，均是待 P1 校准的工作值。多基线主对比用 Holm 校正；功效 / CI 精度模拟保留文档内相关性，不能只按 transition 数计算样本量。

P1 后逐条回答：

1. 差异是否超过无编辑随机性、人工对齐纠正造成的测量偏差？报告原始与纠正后的方法差值。
2. 是否跨多个分块家族和文档出现？控制编辑量、位置与长度后是否仍有同方向迹象？
3. 是否有编辑区域外的额外工作，且不是块大小、截断或来源丢失造成？
4. 固定检索预算下低成本是否保持质量？CI 太宽表示证据不足，不表示等效。
5. KARA/CDC 是否已处于实用前沿？若是，可收敛为适用边界与经验规律，算法阶段不启动。

测量不可靠则返回 R1；数据不适用则调整语料和范围；效应小则保留负面结果。之后才写主研究 freeze 记录。

## 9. 复现与下一批任务

每次 run 保存 Git SHA/dirty diff hash、数据与划分 hash、原文和解析 hash、adapter/upstream SHA、payload 模板、模型/tokenizer/library revision、seed、硬件、cache policy、指标版本、旧新状态 hash 及输出 hash。原文按许可约定本地保存。历史 run 使用唯一 ID，不覆盖。

顺序：数据重建与审计 → canonical/source-span 合同 → 合成指标测试 → fixed/recursive 端到端 → semantic/CDC/LinkRag → 小质量集 → KARA/PIC 与 P1。每步产物可被下一步独立读取。[准备报告](pilot_readiness_report.md)

已完成其中的小批数据重建、source-span 合同、基础分块复用试水及自动更新诊断；人工来源审核、经过审计的自然对齐和完整指标仍待完成。最近一批核对来源/证据，优先审核 `1309.7626`、`hep-lat-0108006`、`hep-ph-9812485` 三篇的真实修改及分块变化，再推进 20 个自然版本对的审计和开发扩样。不能把自动诊断已运行视作测量验证或整个流程通过。
