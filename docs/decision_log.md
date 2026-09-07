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

## D011–D014：历史支线与可见性

2026-09-06 用户将仓库改为私有，该决定替代 D010 的公开可见性。曾在 feat/diagnostic-smoke 和 research/data-sufficiency 上完成诊断原型、五篇开发运行和全量长度清点，原记录保留在对应分支及本地历史目录。这些内容未合入主分支。

2026-09-07 用户明确要求取消之前的 PR，已关闭 #2、#3，未合并、未删除分支或历史原始结果。新数据工作从 main 单独开始，暂不再创建替代 PR。

## D015：数据基础优先与十篇试水

本批只使用原 dev 的 10 篇、20 个版本；所有 75 篇原 dev 均登记为 development，不读取 train/test。保留来源、版本与坐标，不运行分块方法或模型。

20 份原 PDF 均下载并固定 hash。原文范围检查发现三篇问题：math-0510432 两版和 1310.5834 旧版仅保留摘要/引言；1208.4493 新版丢掉仍在 PDF 中的摘要。三篇隔离，五篇作为可观察正文的开发候选，压力与文本相同对照各一篇。隔离是本批处置，不改变原发布数据；修复须另建 canonical 版本。

5 个问题与 10 条版本证据均为代理草稿；人工金标准为零。正式数据质量、自然对齐审计和统计结论不能由 schema/哈希通过替代。上一支线的 739 篇仅指长度候选，不是正式可用量；风险抽样也不能用于估计全库问题比例。详见 [数据集说明](dataset_pilot_001.md) 与 [问题记录](../reports/dataset_pilot_001.md)。
