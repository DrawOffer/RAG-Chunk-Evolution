# 基线与接口接入计划

更新：2026-09-08，按[协议 v0.7](research_protocol.md)执行。fixed、recursive、固定 Steadlith 来源投影已完成独立校准、26 篇真实文章比较与固定模型草稿检索。Steadlith 上游固定为 `74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c`，七个纯核心模块逐文件校验后载入。[本轮结果](../reports/comparison_001.md)

校准选 fixed target=304、recursive target=400、Steadlith min=176/max=352，全部 overlap=0。CDC 输出仍投回原文，逐块检查共同 512 内容单位上限；不添加新的切点或静默截断。新文章 25/26 成功，中文玻璃因一个无空格单元长 461 >352 失败。旧 402 例回归为 336 成功、66 失败，原 185/217 初跑记录不覆盖；参数变化不应全部解释成单一修复收益。

固定模型、完整输入身份缓存和多文档检索已有具体实现；下列通用 Protocol 与有状态适配器仍为计划。KARA 完成固定源码与 6 项原生行为探查，未完成可比适配或质量比较，见[接入记录](kara_integration_assessment_001.md)。新文章上实际块长仍有差异，不能称正式公平比较验收通过。

## 1. 基线范围

| 方法 | 阶段 | 设计与需要冻结的内容 |
| --- | --- | --- |
| Fixed token window | 本轮核心 | 起点 512、overlap 0；保存原文 offset；先校准实际块长再冻结比较配置 |
| Recursive / paragraph | 本轮核心 | 冻结分隔符、回退和尾块规则；原文无损，完整 payload 统一计量 |
| 已有 CDC 实现 | 核心已运行，保留失败 | Steadlith Rabin 来源投影已锁定实现、参数、原文映射与 payload。只选一个实现，不临时发明新切分规则 |
| KARA | 本轮评估接入，条件满足时补充实测 | 官方 updater + 前版本 chunks；统一 cache scope、大小约束和计量；未接入须记录原因和结论限制 |
| Local semantic | 暂缓 | 恢复时锁定窗口、模型、阈值和尾块处理；固定阈值与逐文档 percentile 分列 |
| LinkRag | 暂缓 | 恢复时先审计来源投影与覆盖；不再是本轮 P0 的必备方法 |
| PIC / document-aware | 暂缓 | 官方代码位置尚未核实；不能把普通 semantic 更名 PIC |

Adaptive Chunking 和 HiChunk 可在核心结果之后扩展。Late Chunking 放独立的 representation-stability 条件，不能使用独立 chunk 的复用假设。FreshDiskANN/SPFresh 是向量变化之后的维护先行工作，不是 chunker。

本轮核心结果必须包含 fixed / recursive / CDC；CDC 未通过接入门槛时只能标为两方法阶段报告。KARA 的接入评估须记录输入、缓存、长度、依赖及失败原因，不能仅因性能不佳放弃运行。未完成其比较时不得宣称覆盖全部增量方法；缺席也不计为失败性能。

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

## 4. LinkRag 的实际边界（暂缓接入，保留审计）

当前审计 SHA：`be58c20757814b0b72377f8ba20eba9c56026932`。[上游分块说明](https://github.com/ql-link/LinkRag/blob/be58c20757814b0b72377f8ba20eba9c56026932/docs/internals/chunking.md)

该版本 Stage 1 为 `candidate_boundary`，Stage 2 默认 `noop`，可选 `semantic_depth_window`；支持 derived element，存在表格替换/摘要与超长 protected 内容处理。旧交接中的泛称“结构分块 + 二阶段开关”不足以表达这些行为。

因此划分两条记录：

1. `linkrag-source-projection`：在可映射的普通文本 / 标题输入上保留原方法给出的切分决定，将 source/core 来源回投到共同 canonical 文本；不含派生副本或合成上下文。必须验证来源覆盖和尺寸，不可恢复时该样本该条件不可比较。它是评测适配变体，不宣称完整生产流程。
2. `linkrag-native`：保留原生输出，所有派生 payload、重复内容、摘要和丢失内容都披露。成本/检索计所有输出，URBC 只评可映射的 source/core 分区；无法映射的指标 NA，绝不能把被截断部分当作节省。

恢复接入时，起点为 `CHUNKING_STAGE_ONE_ALGORITHM=candidate_boundary`、`CHUNKING_STAGE_TWO_ALGORITHM=noop`、`CHUNKING_OVERLAP_TOKENS=0`。Stage 1 软下限、标题层级、tokenizer 注入方式仍需源码验证后配置。noop 不保证硬上限，超出 embedding context 时该配置显式失败并报告。

第二阶段、protected overlap 和 native payload 分开消融，不在一次试验中同时改变。库的初始化若要求数据库或云服务，应隔离到 splitter 接口；不启动生产数据流水线。

README 声称 MIT，但本次未找到根项目 LICENSE 文本；先记录来源链接，复制第三方代码前补齐许可依据。这不阻止本仓库的原创协议工作。

## 5. CDC 与文本适配

[FastCDC 原论文](https://www.usenix.org/conference/atc16/technical-sessions/presentation/xia)面向字节级去重。文本 CDC 需明确 unit、指纹、窗口、切点条件、min/target/max 和回退规则；不能把 Rabin、Gear 或文本适配混称 FastCDC 原版。

本轮优先核查 [Steadlith 算法文档](https://steadlith.readthedocs.io/en/stable/algorithm/)所述 word-unit Rabin 方法。它会标准化空白，与本项目保留原文的合同不同。接入须检查能否将切点无损投回共同原文，并命名为来源投影适配；原生结果另列。不能把标准化带来的复用收益全归为边界规则，也不能把来源投影适配称为完整复现作者基准。

[静态评估](steadlith_integration_assessment_001.md)之后已经实现原文回切、完整块重计数、统一缓存，并完成校准与运行。当前 min/max 仍限制空白分隔单元，失败照实记录；不临时改中文切分单位后仍称原方法。后续如换实现或算法单位，需另建适配变体与冻结计划。

原定自建 token-unit Gear CDC 及增加 byte CDC 的工作均暂缓。接口适配与计量不作为新分块算法贡献。

## 6. 发布与复现门槛

所有适配器必须通过：空输入、相同输入确定性、覆盖/丢失报告、完整 payload 可检查、配置漂移、重复内容与 overflow。语义/摘要服务错误不能静默降级。每个配置保存 tokenizer、阈值、随机数、库版本与预算。无法提供源坐标的方法只比较有定义的量，并报告缺失范围。
