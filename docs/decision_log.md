# 决策日志

## 2026-09-06 · D001：阶段与事实标记

第一批公开产物为实验规划与来源记录。没有指标/基线实验结果，所有规模和阈值标 planned。原交接文档完整保留在 handoff；本轮的正式执行规格集中在 docs。

## D002：URBC 主粒度

原方案只观察段落/句子邻接，会漏掉块内切点。主口径改为精确对齐的字符 gap；保留 URBC_atomic 辅助解释，同时报 BCR、原始边界数和可比覆盖率。指标版本由 v0 改为 v0.2。

## D003：编辑与工作量

ER 改为双侧 changed-token 质量 / 双侧原文 token 总量，替换双计、移动单列。token 子区间按 source-offset 质量归因；实际 embedding tokens 独立计量。RER_compute 可超过 1，RER_coverage 和 UAF 用原文并集。零分母 NA，不加任意 epsilon。

## D004：缓存与增量适配

所有基线都有 previous-version 精确 payload cache；KARA 独立的旧布局状态显式输入。historical 和跨文档 cache 是敏感性。存储 occurrence 与唯一向量分开，不能通过顺序 ID 重置制造更新放大。

## D005：真实版本数

已检查的 arXivEdits dev 中 51/75 篇只有两版本。P0 改为每篇至少一个合法 pair，连续序列按实际可用性单列。不能用受控编辑补充真实链。

## D006：结构信息损失

已检查数据包含公式/引用占位符；自然结果限于可观察抽取文本。标题/表格/公式机制需要独立结构核查和原创受控 fixtures。对齐标签不能证明原论文语义未变。

## D007：LinkRag 与 CDC

LinkRag 的 native 输出可有 derived / transformed 内容，分 source-projection 和 native 条件并报告 coverage。CDC 文本适配明确命名；token-unit Gear CDC 不冒称原版 FastCDC。

## D008：检索质量可比性

qrels 绑定原文 span/version，使用固定多文档 distractor 池和 exact dense retrieval。以 EvidenceRecall@token-budget 为主，top-K 辅助，避免块大小和重复证据带来假收益。

## D009：统计

文档内先汇总、文档间宏平均；bootstrap 以文档成组保留版本/方法/问题。P1 用于可行性和精度判断；最小有意义效应及非劣阈值需在主研究前冻结。没有统计功效支撑时不宣称无差异。

## D010：来源与公开范围

用户已明确选择 `ql-link/RAG-Chunk-Evolution` 为公开仓库。发布原创文档、工具、引用与汇总元数据；本轮不复制第三方语料全文/代码。项目许可证未选定。Zotero 未连接成功，不虚构文库条目或同步状态。

GitHub 新仓库通过平台初始化基础 README；完整规划走独立 docs 分支和 PR，不直接推送/合并共享分支。

## 待定项

当前状态变更见下方 D011–D014；D010 保留首次建库时的历史决定。

| 项目 | 当前建议 | 冻结前依据 |
| --- | --- | --- |
| Embedding 仪器 | BAAI/bge-m3 dense + 同 revision tokenizer | 在可用硬件上的 smoke、特殊 token/offset/overflow 行为、运行库锁 |
| 块大小 | target 512；敏感性 256/1024 | 各方法实际长度分布；共同长度区间与 context 上限 |
| 检索预算 | 2048，敏感性 4096；candidate cap 100 | P0 的完整证据覆盖和 packing 检查 |
| 效应工作值 | RER_compute 差 0.10；质量非劣幅度 0.03 | P1 方差、测量偏差、实际维护价值；主研究前预注册 |
| 模型调用/硬件预算 | 尚未估算；本轮未发模型调用 | P0 工作量计数、可用硬件与实际单次运行成本 |
| PIC / Qu 工件 | 官方代码未定位 | 作者页面/论文补充材料；复现与原创适配须标清 |
| CDC 参考实现 | 尚未选定 | byte/token 适配准确性、许可证、固定 SHA |
| 项目许可证 | 未选定 | 由维护者明确选择，不能沿用第三方数据许可 |

## D011：仓库改为私有

用户在首次建库后明确要求改为私有，已执行并读回验证。该要求取代 D010 的公开可见性决定。语料、缓存和完整原文 trace 仍仅留本地忽略目录。

## D012：最小诊断与 v0.3 实现口径

用户授权新建分支实现最小链路；基于已合并文档的 main 创建 `feat/diagnostic-smoke`，经 PR 审核，不直接推送 main。第一批限固定 5 篇开发文档 v1→v2、fixed/recursive、target=512、overlap=0。

指标版本增至 `0.3-diagnostic`，明确重叠 source token 的质量分配、PR 字符端点/句子起点距离、精确候选排序和 bounded diff。真实 tokenizer 的 Unicode 检查发现规范化后 offset 可能漏原始非空白字符，因此相关质量指标 NA，完整 payload 计数仍保留。模型调用为零，不能将估算写成 API 费用或实测 embedding 性能。

## D013：对齐与结果资格

首个开发运行暴露大窗口跳过造成的未匹配量。已实现非精确 sentence hint 连通组的局部字符搜索，diff 窗口乘积上限由 25,000,000 调整到 100,000,000；保留未使用 hints 的敏感性和历史开发 runs。对齐候选只缩小搜索区域，逐字符相等仍是匹配的必要条件。

不以运行成功替代人工准确性核查；自然对齐的 ER/UAF 仍是算法估计，差异与低可比覆盖要进入人工审计。已有 55 项合成/集成测试和 10 条诊断记录，R1/P0 门槛仍未全过。实际块长不匹配、仅五篇样本、未测质量，不做方法优劣结论。

## D014：数据充分性研究与开发集扩大

用户要求研究现有数据是否足够。独立 research/data-sufficiency 分支完成 arXivEdits 全量 751 篇 / 1,039 对的清点；双侧至少 1,024 tokens 的 739 篇 / 1,016 对中，正文变化子集为 653 篇 / 873 对。train/test 仅访问完整性、长度、版本和 hash 元数据，没有计算其方法结果。原始数据不入库。

75 篇 dev / 113 对用于 fixed/recursive 成本方差校准，因此整份 dev 都属于开发使用。指标 v0.3-diagnostic 不变；只估算精确 payload cache 的工作量，不运行自然对齐或检索。全部版本对与抽取文本变化子集分开，功效分析以文档为单位、按预设效应与方差压力情景规划，不拿实测均值作事后功效证明。新增 7 项测试，合计 62 项通过。

结论为：第一阶段原始语料足够；小效应终测、质量标签、长历史与跨领域仍有缺口。约 200 篇正文变化终测文档仅为 10 个百分点目标的规划起点，尚未重划数据或冻结主研究；后续需在任何终测结果计算前定名单与排除规则。质量样本量必须单独估计。详见 [报告](../reports/data_sufficiency_001.md)。
