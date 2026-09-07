# 指标验证计划

状态：验收规格，**完整指标实现与数值合同仍待完成**。数据结构探查或基础分块成功不等于指标验证通过。

2026-09-07 实现进度：新的五篇分块试水已测试其中部分基础合同（无编辑、前缀插入、单字符替换、纯移动、尾块删除、重复 payload、空白、空输入、Unicode 和来源覆盖）。这些测试验证分块与预计输入计数，没有实现下表完整的 ER/URBC/UAF/PR 数值合同；其余指标与自然对齐审计仍待完成。[本轮范围](chunking_pilot_001.md)

PR #5 后续增加了 [更新放大自动诊断](../reports/update_amplification_pilot_001.md)，以及相同文本匹配、无编辑无重算、前缀插入牵连未改字符的 3 项测试。2026-09-07 在主分支 `6974513` 执行 `uv run --locked pytest -q`，共 36 项通过。新增测试覆盖诊断逻辑，尚未验证大变化区、重复文本和移动等自然对齐误差；字符诊断也不等于下表的正式 token 指标或 G2 审计通过。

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
