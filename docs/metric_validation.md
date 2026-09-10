# 指标验证计划

状态：**核心数值合同已通过，R1 整体验收仍未完成**。20 个原创手算案例覆盖 14 类，13 项固定 tokenizer 检查通过；全套 99 项本地测试通过。自然对齐审计与扩展指标仍待完成。[报告](../reports/core_metric_contracts_001.md) · [机器结果](../reports/core_metric_contracts_001.json) · [manifest](../manifests/core_metric_contracts_001.json)

新增 [core_metrics.py](../scripts/core_metrics.py) 只计算给定原文切块与精确对齐后的 ER/RER/UAF，不产生自动对齐，也不向 chunker 传对齐标签。独立 [手算期望](../tests/fixtures/core_metric_contracts_v1.json) 在实现前写入，保留精确分数、分子/分母与 NA 原因。核心适用范围是 source-only、无重叠完整分区、同文档上一版本缓存；双侧原文归因采用同一个计量 tokenizer，配置变化只作对照。

固定 BGE-M3 检查发现中文示例 offsets 重叠、组合字符示例非空白映射缺失；当前实现明确返回 NA，保留输入 token 数和字符计数，不选择未经验证的权重或伪造修复。检查通过只表示该限制正确暴露，不表示中文/Unicode 的所有正式指标均可用。两次验证运行 6 个非 manifest 产物逐字节一致；人工审阅人数仍为 0。

2026-09-07 实现进度：新的五篇分块试水已测试其中部分基础合同（无编辑、前缀插入、单字符替换、纯移动、尾块删除、重复 payload、空白、空输入、Unicode 和来源覆盖）。这些测试验证分块与预计输入计数，没有实现下表完整的 ER/URBC/UAF/PR 数值合同；其余指标与自然对齐审计仍待完成。[本轮范围](chunking_pilot_001.md)

PR #5 后续增加了 [更新放大自动诊断](../reports/update_amplification_pilot_001.md)，以及相同文本匹配、无编辑无重算、前缀插入牵连未改字符的 3 项测试。2026-09-07 在主分支 `6974513` 执行 `uv run --locked pytest -q`，共 36 项通过。新增测试覆盖诊断逻辑，尚未验证大变化区、重复文本和移动等自然对齐误差；字符诊断也不等于下表的正式 token 指标或 G2 审计通过。

2026-09-08 后续案例工具增加了完整字符串证据和删除接缝检查：新版字符全部能对上旧文，不代表拼接后的整块未变。新测试覆盖块内删除及切点上的删除，并保留两种不同的单处修改传播结果；全套 50 项测试通过。这些仍属于诊断与输入验证，完整正式指标合同没有因此通过。[后续案例](../reports/revision_followup_002.md)

2026-09-08 已补查现有五篇的 10 个真实输入版本，74,657 个来源 token 未发现重叠坐标或非空白文字映射缺失。仅覆盖这些固定输入，不能推断其他语料均可用；也没有确认自然对齐准确性或计算新的自然指标。来源/证据[核对页](human_review_001.md)已准备，人工记录仍为 0；本地全套现为 117 项测试通过。[本轮记录](../reports/review_workbench_002.md)

## 本轮验收范围（协议 v0.5）

本轮 v0.2 的编辑量 ER、完整 payload 复用与 RER_compute、原文覆盖 RER_coverage、未改原文重算量及 UAF 已实现并通过上述限定范围的手算合同；公式不变。URBC、传播半径、索引写入、overlap/派生文本与历史缓存的完整数值合同保留为后续扩展，不再要求一次实现全部。

R1 至少验证以下 12 类中上述核心量的手算值：无编辑、前缀插入且无旧块命中、插入但保留旧块、块内替换、删完整尾块、块内删除接缝、纯移动、重复 payload、空文档组合、多处编辑、模型/配置改变、token 内局部编辑或 offset 缺失。配置改变只作控制，不计自然修订结果。另验证真实 tokenizer 的特殊 token、Unicode、空白、来源覆盖及溢出处理。下表保留完整路线，每行含边界/索引的扩展预期不代表本轮已实现。

质量阶段另需手算验证预算装块、跨块充分证据、重复证据、不再可回答的问题和零分母；30–50 个不同问题须逐版本人工审核。自然对齐仍需下述 20 对审计、至少 10 对两人独立核对，不因范围收紧而降低人工要求。不增加 oracle 下界指标，不把新版无新增字符误判为无重算。

## 手算合同

先使用 toy tokenizer（每个 ASCII 字符一个 token，无特殊 token），精确字符对齐及 previous-version cache，验证数学定义；再用真实 tokenizer 检查 offset、特殊 token、中文、Unicode 和空白。

| 案例 | 预期行为 |
| --- | --- |
| 无编辑、相同 payload/config | 初始缓存后 RER=0、UAF=NA（noop）、URBC=0（有可比 gap 时） |
| 前缀插入，fixed window | 下述具体例子给出全部边界和计数，不能只测结果非负 |
| 前缀插入，旧块完整复用 | 新块仅含插入内容时 UAF=0、URBC=0，编辑本身有 embedding 成本 |
| 块内单字符替换 | 该块重算，边界可不变；说明 URBC 与 RER 不等价 |
| 删除完整尾块 | 无新 embedding，删除索引记录；分母保留旧侧编辑量 |
| 删除造成两侧接缝合并 | 新接缝不属于 unchanged comparable gap；传播距离从删除锚点计算 |
| 段落移动 | 内部精确匹配保留；外部邻接改变；pure-move 的 UAF=NA，metadata 可有写入 |
| 重复段落/同 payload 多 occurrence | 不虚构一对多原子映射；计算缓存按唯一 payload，索引记录按 occurrence |
| 句子拆分或合并 | many-to-many 标签先展开候选范围；未变字符内部切点仍可测 |
| overlap | URBC 只看 core；RER_compute 可大于 1，RER_coverage 不超过 1 |
| 标题附加变化而正文相同 | 真实 payload 变则 miss；正文来源归因与附加内容计算分开 |
| tokenizer/model/config 改变 | cache key 失效；config-only 单列，不混入文档修订主结果 |
| 空旧文档/空新文档/双空 | 绝对计数保留；无定义的 ratio 为 NA 并说明原因 |
| 多编辑区间 | 每个影响点到最近编辑的距离；不取编辑首尾凸包 |
| 重复运行的随机方法 | 分离方法随机性噪声和真实编辑影响；保存每次 seed/输出 |
| 字符落在 token 内部 / offset 缺失 | 分数 token 归因可手算；缺映射则 NA，不能将整段都算改动 |
| 截断 / 合成摘要 / derived 输出 | 报丢失、重复、不可映射量；不借低 coverage 得低维护成本 |
| 回滚到更早版本 | previous-version 与 historical-cache 的命中区别可解释 |

## 必须保持的数值例子

旧文本 `ABCDEFGHIJKL`，旧 fixed chunks 为 `ABCD | EFGH | IJKL`；新文本 `XABCDEFGHIJKL`，新 fixed chunks 为 `XABC | DEFG | HIJK | L`。

- 新文本 13 tokens，旧文本 12；只插入 X，changed_tokens=1，ER=1/25。
- 新旧 chunk payload 无交集，RER_compute=13/13=1，RER_coverage=1。
- 新计算覆盖 12 个未变字符，UAF=12。
- 可比较 gap 为 A–B 至 K–L 共 11 个；旧边界 D–E/H–I，新边界 C–D/G–H/K–L，变化 5 个，因此 URBC_char=5/11，BCR=1。
- 若某复用方法输出 `X | ABCD | EFGH | IJKL`，则仅 X 为 miss，RER_compute=1/13、RER_coverage=1/13、UAF=0、URBC_char=0。这是给定输出的指标例子，不是对某算法的性能断言。

另一个例子：原文本替换 D 为 Z，fixed 输出 `ABCZ | EFGH | IJKL`。新旧各 12 tokens，替换两侧共 2 changed tokens；只重算 4 tokens，其中 3 未变，因此 ER=2/24、RER_compute=4/12、UAF=3/2；可比较区域边界不变。

## 自然数据的对齐审计

按协议选择 20 个 transition，至少 10 个由两位审阅者独立检查。记录精确匹配、漏匹配、错误移动匹配、重复歧义、段落/句子拆并；记录 matched-token precision/recall 的抽样分母与抽样权重。

在同一个人工修正对齐集上重算每种方法的指标差值，报告纠正前后偏差和排序变化。仅有平均对齐精度不能证明方法差异超过噪声。人工样本与自动大样本分开，不假装人工检查覆盖全语料。
