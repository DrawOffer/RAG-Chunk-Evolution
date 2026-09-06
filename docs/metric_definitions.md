# 指标定义 v0.3-diagnostic

状态：核心字符指标、缓存与逻辑成本已实现并通过合成测试，已完成 5 篇文档的诊断；人工对齐审计仍待完成。v0.3 明确重叠 offset 权重、传播距离端点和确定性对齐规则；[实现范围](diagnostic_harness.md)列出已实现与预留功能。下文的 URBC_atomic、CMC、historical-cache 和 deduplicated-index 敏感性仍为规格，不能视为已实现。

以下为本项目的操作性定义。v0.2 曾改变原交接稿的 URBC 粒度、ER 分母与 RER 拆分，不能与 v0 结果直接合并。

## 1. 原文坐标与内容对齐

每个版本先做已冻结的输入转换，得到 canonical Unicode 文本及到原始文件的映射。只统一换行（CRLF/CR → LF）；不折叠空白、不变更大小写、不用相似文本替换原文。数据本身已经丢失的信息须记录。

所有 span 使用 canonical 文本的 Unicode code point 半开区间 `[start,end)`。UTF-8 byte offset、token offset 和行号显式转换，不混用。chunk 输出至少有 source spans、core spans（不含后加 overlap）、payload 字节、角色与附加内容来源。

先利用数据对齐关系和段落 / 句子作候选锚点，再在候选区域内进行确定性的字符编辑对齐。对重复候选保留歧义，不以模糊相似度直接判“未变”。精确移动候选可非单调匹配，但自然数据仍需人工确认。v0.3 使用最大覆盖长度、候选来源优先级、较早旧新位置，以及最大覆盖的单调主顺序；没有另行实现邻域一致性评分。具体规则见 `exact_anchors_v1` 实现说明。

输出为旧新字符的一对一精确映射、修改/插入/删除区间、移动块、歧义区间和 unmatched 区间。many-to-many 句子标签只定位候选区域，不直接视为一对一原子单元；句子内部的未变片段也可保留。

标准化精确匹配、fuzzy 或 semantic 仅帮助定位候选。embedding 复用始终按真实输入独立判定。对齐不确定性既可能高估也可能低估 churn，须在人工审计子集上比较修正前后指标。

## 2. token 计数的两种用途

**计算量**：`T_payload(x)` 是冻结的 embedding tokenizer 对完整 payload 的实际输入 token 数，包含指令、标题、特殊 token；不含 padding，另报 padded tokens。记录截断策略，主条件禁止静默截断。

**原文覆盖 / 编辑量**：对每个 canonical 文档用同一冻结 tokenizer 得到无特殊 token 的 offset spans。令每个 token 的质量为 1，字符子集 S 的 token 质量为：

`W_D(S) = Σ_j |span_j ∩ S| / |span_j|`

因此编辑跨过一个子词 token 的部分字符时按比例归因，而不是将整段判为已改。v0.3 为每个非空 source token 均分质量 1；重叠 offset 的字符接受各 token 贡献之和，总质量仍等于 source token 数，同时报告重叠数。source 计量不添加特殊 token；发现零长度 source offset、越界或未覆盖非空白字符时，相关 token 指标标 NA，并保留字符计数。

`N_D = W_D(all mapped source characters)` 为原文 token 数。tokenizer 未覆盖的空白保留在字符对齐和 payload 身份中；如果一次编辑仅改变这些字符，token 编辑量可以为零，使用 format-only 标记并报告字符编辑量。W 是项目的分数 token 归因，不能声称它就是 API 账单 token。

## 3. ER：编辑比例

令 E_old 为旧文本真正删除 / 替换的字符集合，E_new 为新文本真正插入 / 替换的字符集合。可确定的纯移动字符不进入 E，但另报移动字符数和 token 质量。

`changed_tokens = W_old(E_old) + W_new(E_new)`

`ER = changed_tokens / (N_old + N_new)`

替换双边计数，插入只计新侧，删除只计旧侧。该对称定义正常在 [0,1]，避免纯删除和空新文档的歧义。另存两侧计数和 `ER_char = (|E_old|+|E_new|)/(|D_old|+|D_new|)`。空空文档 ER=NA。歧义匹配造成的未匹配部分按当前对齐记为 changed，但必须记录 ambiguous coverage 并做审计敏感性。

## 4. URBC：未变区域边界变化

主指标改为 **URBC_char**。一个 gap 只有在左右两个字符均精确对应，且在旧、新文本中都保持相邻和原顺序时才可比较。新建接缝、被删除接缝、歧义区间不进入分母。移动块内部仍可比较，移动块周围接缝属于编辑邻域。

在可比较 gap 集合 G 上，将主 source/core 分区边界表示成 `b_old(g), b_new(g)`：

`URBC_char = count[b_old(g) != b_new(g)] / |G|`

这样能捕获固定 token 窗口在段落内部的边界变化。另保留 paragraph/sentence 邻接版本作结构解释，明确叫 URBC_atomic，不替代字符主口径。

字符 gap 分母可能使数值很小，必须同时报告：变化边界数、每千个可比较 gap 的变化数，以及 `BCR = changed_boundary_gaps / union_boundary_gaps`。union 只含 G 内旧或新存在边界的位置；union 为空 BCR=NA。G 为空 URBC=NA，均不能填 0。

边界只取文档内部 source/core chunk 的切点，文档首尾不计。后置 overlap 的起止点、附加标题和派生 chunk 不算分区边界。若方法只能返回相交窗口，须提供明确 core ownership；无法提供则 URBC=NA，仍可测 payload 成本与质量，不凭最终 chunk 字符串猜边界。

额外报告 `comparable_gap_coverage = |G| / min(|D_old|-1, |D_new|-1)`（分母不大于 0 时 NA），旧、新边界各自的可映射比例，以及 `source_coverage = 被输出原文 span 并集的字符数 / canonical 文本字符数`（空文本 NA）。高 churn / 低 churn 结论需说明可比较范围。

## 5. 复用与 RER

复用键是 `SHA256(canonical_serialization(payload_utf8, model_revision, tokenizer_revision, pooling, normalization, precision_policy, truncation, instruction_template_version))`。schema 有版本；hash 相同后确认输入字节和配置相同。metadata 如果确实进入 embedding 文本，就属于 payload。纯存储 metadata 与位置不进入向量键。

在声明的 cache scope 下，新版本中的唯一 miss payload 集合为 M。相同 miss 在该新版本内只计算一次；同时报告去重前 occurrence 数。

`RER_compute = Σ_{p∈M} T_payload(p) / N_new`

它衡量实际需要输入模型的 token 相对原文的工作量，可以因 overlap、标题附加或派生内容超过 1。不能裁剪到 [0,1]。未执行模型时这是计划输入量，不是假装完成的实测费用。

令 F_new 为所有 miss payload 在新文档中覆盖的原文字符并集，重复和 overlap 只计一次：

`RER_coverage = W_new(F_new) / N_new`

它在 [0,1]，只说明多少原文被重新处理。另报新向量数、需刷新 occurrence 数、批量请求数、缓存命中数和总 payload tokens。附加文本没有原文 span 时只进入 compute，不能伪造来源贡献。

若 N_new=0，两种 ratio 均为 NA；绝对 embedding 量和删除操作仍可报告。无编辑且 payload/config 相同，冷启动之后 miss 应为 0。

## 6. UAF：未变内容的额外工作量

U_new 为精确匹配到旧版本的新文本字符集合，含已确认移动内容。

`unchanged_reprocessed = W_new(F_new ∩ U_new)`

`UAF = unchanged_reprocessed / changed_tokens`

这是 source-union 口径，避免 overlap 把同一字符重复计数。它表示未变原文被送入新计算的程度；并不要求该字符在旧缓存中所有副本都失效。另报未经去重的 payload 原文归因量，作为计算放大敏感性。

changed_tokens=0 时 UAF=NA，分类为 noop / pure-move / format-only / config-only 等，不能加 epsilon 得出任意巨大数。纯删除保留旧侧编辑分母。对于多个编辑不能只选最小局部修改作分母。

纯移动、新版本回滚或正文未变但标题上下文变更，仍报绝对工作量、RER、字符编辑量与移动规模。config-only 不纳入文档修订主实验。

## 7. 传播半径 PR

分别定义边界传播 `PR_boundary` 和重计算传播 `PR_recompute`。影响集分别为 G 内状态改变的 gap、`F_new ∩ U_new`。编辑集使用本版本真实编辑区间；另一侧的纯插入/删除映射为 gap 锚点。移动将源删除接缝、目标插入接缝和目标移动块列为编辑区域，避免把移动距离误当传播。

每个受影响点取到**最近编辑区间或 gap**的距离，再对所有受影响点取最大值。主值在新版本坐标报告；旧版本值另列，特别用于纯删除。v0.3 边界用 gap 点，受影响字符用其半开区间的两端取上确界。距离为区间内 0、区间外沿文本的长度；报告 code points、沿途 token 质量 W、跨过的句子起点数与占文档长度比例。无句子单元时该 atomic 距离为 NA。多编辑不使用覆盖首尾编辑的单个凸包，以免吞掉中间未变区域。

有编辑但无额外影响 PR=0；无编辑却出现变化时 PR=NA，记入随机性/配置噪声；未变区域不可测时 NA。boundary 无可比较 gap 时不能误报 PR_boundary=0。没有对应坐标的附加 payload 变化单报。

## 8. 索引工作量与累计成本

区分两种对象：唯一 vector payload 与带来源的 index occurrence。固定 occurrence 匹配规则：优先原文精确对应，再以 payload identity 配对，重复 occurrence 按原顺序一对一配对；记录策略版本。

v0.3 诊断将两阶段配对都限制在相同向量身份内，再做 exact-source 优先、payload FIFO；向量身份改变的记录计为旧删除/新插入。该约定可复现，但不模拟具体索引能否将两者合成一次 upsert。

在“每 occurrence 一条索引记录”的逻辑模型下，未匹配旧记录记 delete，未匹配新记录记 insert/upsert；配对记录 payload 未变而来源位置变更记 metadata_update。向量可以取缓存，但新 occurrence 仍需索引写入。metadata schema 固定；若每条记录存 version_id，则该字段变化必须计写入，不能忽略。另报按唯一 payload 存储的 deduplicated-index 敏感性；不可混用二者分母。

输出原始计数，以及 `write_ratio = (deletes + inserts + metadata_updates)/(old_occurrences + new_occurrences)`。这是逻辑操作比，不能称物理写放大；只有接入具体索引才报字节写放大、持久化与实际耗时。

连续版本从真实初始状态运行：`CMC_updates = Σ_t cost(D_(t-1) → D_t)`，`CMC_total = initial_build + CMC_updates`。按 embedding tokens、requests、索引操作分别求和，不能把 ratio 相加。漏过的中间版本不插值。

## 9. 报告合同

每条指标值与 numerator、denominator、单位、版本、NA reason、alignment confidence/coverage 一同保存。主结果包含块长、原文覆盖、格式占位符比例、重复量与运行失败率。指标之间不能互相替代：边界相同不保证 payload 相同；payload 可复用不保证 index 无写入；低 churn 不保证检索质量。
