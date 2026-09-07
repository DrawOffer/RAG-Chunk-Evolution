# 基线与接口接入计划

更新：2026-09-07。状态：fixed / recursive 简易实现已在五篇开发文档上运行；其余方法与通用适配器仍为计划。审计时的完整 SHA 见 [upstream_sources.json](../manifests/upstream_sources.json)，它是来源快照，不是已验证的依赖锁；本次没有重新审计上游。

已执行规则为 `source_preserving_chunkers_v1`，具体分隔符、原文切片和 token 上限处理见 [分块说明](chunking_pilot_001.md)。仅用当前文本切块并估算完整文本复用，尚未实现下面的通用 Protocol、有状态更新、完整模型配置缓存或检索。五类 P0 基线仍未齐备。

PR #5 已在两种基础方法之外增加 [自动更新诊断](../reports/update_amplification_pilot_001.md)，用于估算修改与重算范围。它是评测侧的开发工具，不是新分块方法，也没有改变分块器只读当前正文的输入规则；自然对齐审计和实际块长校准仍待完成。

## 1. 基线范围

| 方法 | 阶段 | 设计与需要冻结的内容 |
| --- | --- | --- |
| Fixed token window | P0 | 目标 512、overlap 0；保存 tokenizer 原文 offset；插入后边界移动作为待检验假设 |
| Recursive / paragraph | P0 | 分隔符优先级、过长段落回退、最小尾块与合并规则；原文无损 |
| Local semantic | P0 | 相邻句子窗口 embedding + 固定阈值；窗口、模型、阈值和尾块处理在 development 冻结；逐文档 percentile 另列 global-threshold 变体 |
| LinkRag | P0 接入审计 | 固定 SHA，先 `candidate_boundary + noop`，第二阶段另做敏感性；来源投影与内容覆盖通过后才进入对应主指标比较 |
| CDC adaptation | P0 | 先实现确定性的 token-unit Gear CDC；记录表、seed、min/target/max、重置/强制切点；明确为文本适配，不称 FastCDC 原实现复现 |
| KARA | P1 必须 | 官方 updater + 前版本 chunks；统一 cache scope、大小约束、tokenizer；自己重新统计成本，不直接用库的 efficiency ratio |
| PIC / document-aware | P1 必须家族 | PIC 为优先候选；官方代码位置尚未核实。若论文复现则明确 reimplementation，并先验证原方法语义；不能把普通 semantic 更名 PIC |

Adaptive Chunking 和 HiChunk 可在核心结果之后扩展。Late Chunking 放独立的 representation-stability 条件，不能使用独立 chunk 的复用假设。FreshDiskANN/SPFresh 是向量变化之后的维护先行工作，不是 chunker。

P0 至少三类无状态基线可先跑测量 smoke；完整五类对比必须等待 LinkRag / CDC 接入门槛通过。缺少任一基线时明确标 incomplete，不将缺席算作失败性能。

## 2. 两类适配器

以下是计划合同，不是已实现代码：

```python
class StatelessChunker(Protocol):
    def split(self, document: StructuredDocument, config: ChunkerConfig) -> ChunkSet: ...

class IncrementalChunker(Protocol):
    def initialize(self, document: StructuredDocument, config: ChunkerConfig) -> ChunkerState: ...
    def update(self, previous: ChunkerState, document: StructuredDocument,
               reuse_catalog: ReuseCatalog, config: ChunkerConfig) -> ChunkerState: ...
```

`ChunkerState` 包含该版本的 `ChunkSet`、可序列化的算法状态、配置 / 原文 hash。无状态适配器每次重分块，统一 harness 仍为它计算精确 cache reuse。有状态方法可读取声明的旧状态和复用目录，不读取 harness 的对齐真值、编辑标签或质量问题。

`Chunk` 合同：`occurrence_id`（只用于记录）、`source_spans`、`core_spans`、`payload_bytes`、`role`、`additional_payload_provenance`、`size_stats`。`ChunkSet` 提供 core ownership 与覆盖报告；不能根据顺序 ID 认定向量失效。

harness 持有 canonical 输入、字符对齐、cache key、成本和质量评估；adapter 持有方法本身的分块/更新决策。来源映射失败显式暴露，不能用宽松 fuzzy matching 伪造无损来源。

## 3. KARA 接入注意点

审计 [KARA core.py](https://github.com/mzakizadeh/kara/blob/99a568de361ba5c35f1d52fae0edf2f11947264e/src/kara/core.py)：`create_collection`、`update_collection` 接受 / 返回包含旧 chunks 的集合，候选边带复用相关成本并求路径；内部还按重复 hash 计数。这与本项目的问题直接相关。

- 主实验一次 updater 只处理同一文档；不让跨文档旧 hash 独享额外命中。
- 旧 chunk 的首次布局、每轮输出及配置都保存。序列从真实初始版本出发，不能每个 pair 重新初始化后再声称累计成本。
- 库内部 chunk hash/效率统计与 harness 的完整 embedding payload 身份不同，不能用内部 hash 替代最终复用规则。
- 比较 KARA 与 stateless+exact-cache，另显示 full-reembed 参照，避免将“存在缓存”的效果全归于分块方法。
- 当前来源可验证的是公开软件与源码；本次未确认匹配的同行评审论文，不把“未确认”写成“没有论文”。

## 4. LinkRag 的实际边界

当前审计 SHA：`be58c20757814b0b72377f8ba20eba9c56026932`。[上游分块说明](https://github.com/ql-link/LinkRag/blob/be58c20757814b0b72377f8ba20eba9c56026932/docs/internals/chunking.md)

该版本 Stage 1 为 `candidate_boundary`，Stage 2 默认 `noop`，可选 `semantic_depth_window`；支持 derived element，存在表格替换/摘要与超长 protected 内容处理。旧交接中的泛称“结构分块 + 二阶段开关”不足以表达这些行为。

因此划分两条记录：

1. `linkrag-source-projection`：在可映射的普通文本 / 标题输入上保留原方法给出的切分决定，将 source/core 来源回投到共同 canonical 文本；不含派生副本或合成上下文。必须验证来源覆盖和尺寸，不可恢复时该样本该条件不可比较。它是评测适配变体，不宣称完整生产流程。
2. `linkrag-native`：保留原生输出，所有派生 payload、重复内容、摘要和丢失内容都披露。成本/检索计所有输出，URBC 只评可映射的 source/core 分区；无法映射的指标 NA，绝不能把被截断部分当作节省。

P0 固定 `CHUNKING_STAGE_ONE_ALGORITHM=candidate_boundary`、`CHUNKING_STAGE_TWO_ALGORITHM=noop`、`CHUNKING_OVERLAP_TOKENS=0`。Stage 1 软下限、标题层级、tokenizer 注入方式仍需源码验证后配置。noop 不保证硬上限，超出 embedding context 时该配置显式失败并报告。

第二阶段、protected overlap 和 native payload 分开消融，不在一次试验中同时改变。库的初始化若要求数据库或云服务，应隔离到 splitter 接口；不启动生产数据流水线。

README 声称 MIT，但本次未找到根项目 LICENSE 文本；先记录来源链接，复制第三方代码前补齐许可依据。这不阻止本仓库的原创协议工作。

## 5. CDC 与文本适配

[FastCDC 原论文](https://www.usenix.org/conference/atc16/technical-sessions/presentation/xia)面向字节级去重。token-unit 或 word-unit 是本研究适配，需公开 unit 定义、Gear 表生成方式、roll/reset 规则、cut mask、目标及边界极端案例。

P0 使用 token-unit，初始 min=256/target=512/max=1024；soft target 与其他方法比较时必须同时报分布。tokenizer 的上下文敏感分词、强制 max cut 都可能影响重新同步，应单独标注。禁止为迁就语义边界进行未报告的后处理。

P1 应增加一种成熟 byte CDC 实现作适配敏感性，记录代码 SHA/许可证，并给出 UTF-8 边界修复规则；修复后的文本版本不能冒称原算法。尚未选定具体第三方实现，故暂不写安装命令或复现成功。

## 6. 发布与复现门槛

所有适配器必须通过：空输入、相同输入确定性、覆盖/丢失报告、完整 payload 可检查、配置漂移、重复内容与 overflow。语义/摘要服务错误不能静默降级。每个配置保存 tokenizer、阈值、随机数、库版本与预算。无法提供源坐标的方法只比较有定义的量，并报告缺失范围。
