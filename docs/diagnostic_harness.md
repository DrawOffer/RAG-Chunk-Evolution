# 最小诊断框架

本实现把发布数据重建、自动字符对齐、两种分块、精确缓存和指标报告串起来。它只测 `estimated_workload`，不加载 embedding 权重，不运行检索或真实索引。5 篇开发文档的结果用于发现测量问题；不是协议要求的 R1 人工审计、P0 smoke 或 P1 pilot。

## 运行与产物

需要 Python 3.12+ 和 uv；仓库固定开发解释器为 3.12，`uv.lock` 固定依赖。以下命令从仓库根目录运行：

```bash
uv sync --locked
uv run chunkevo fetch-assets --config configs/diagnostic_001.json
uv run pytest -q
uv run ruff check src tests
uv run chunkevo diagnose --config configs/diagnostic_001.json
```

`fetch-assets` 只下载约 8 MB 的 arXivEdits dev JSON 和约 17 MB 的 BGE-M3 tokenizer JSON。它核对配置中的完整 SHA-256；已有文件不覆盖，hash 不同即失败。真实 tokenizer 集成测试在文件缺失时显式 skip，其余合成测试不联网。正式诊断前需完成 assets 下载并让该测试通过。

runner 自动生成唯一运行 ID，也可传 `--run-id`。同名目录已存在即拒绝。根目录可通过 `chunkevo --root /path/to/repository ...` 指定。

| 本地产物 | 用途 |
| --- | --- |
| `runs/<id>/manifest.json` | 代码提交、dirty 状态、实际计算文件 hash、依赖环境、配置、输入/输出 hash、失败与耗时 |
| `summary.json` / `summary.md` | 不含语料原文的逐文档指标、有效样本量和描述统计 |
| `diagnostic.html` | 旧新抽取文本、未匹配/歧义高亮、逐块 payload 与缓存决策 |
| `<doc>-v1-v2/old_source.json` / `new_source.json` | canonical 文本、句子 ID/source span、段落与生成的分隔符 |
| `alignment*.json` | 精确字符映射 runs、移动候选、歧义、未匹配区间与候选标签分组 |
| `<method>.json` / `<method>_no_hints.json` | 指标、传播距离、来源覆盖、块长、索引配对及完整缓存 trace |

失败行保留在 summary 和 manifest，仍进入计划样本分母。输入 hash 错误在实验开始前失败，不产生伪运行。中途失败/中断会将已有 run 标为 failed/interrupted。Git 元数据不可用时明确记 NA，不能据此声称有干净提交可复现。

只导出已完成运行的汇总和 manifest：

```bash
uv run chunkevo export-summary --run runs/<id> --name diagnostic_001
```

导出前重新核对所有运行输出 hash；已存在的报告不覆盖。`data/raw`、`.cache`、`runs` 均忽略，不提交语料原文或 tokenizer。仓库当前为私有；仍保留这个发布边界。manifest 含本地输出的相对路径和 hash，不含原文。

## 数据与配置冻结

[首轮配置](../configs/diagnostic_001.json) 固定作者仓库 SHA、dev 文件 hash、BGE-M3 tokenizer revision/hash、5 个文档 ID、每篇 v1→v2、target=512、overlap=0、previous-version cache。样本沿用原数据探查的 `Random(17).sample(sorted(ids), 5)`，不是根据结果选取；这 5 篇不得再进入 final held-out。

重建按 sentence ID 从右拆出 version/paragraph/sentence，再按数字排序。句内只统一 CRLF/CR 为 LF，同段落句子之间生成一个空格，段落之间生成两个换行。sentence ID 和 source span 可回溯到固定原始 JSON 的行项目；生成的分隔符单独记录。它不是 PDF 全文恢复，也不建立到 PDF 页码/字节的映射。公式和引用占位符计数随版本保存，精确占位符不证明原公式相同。

## 自动对齐 `exact_anchors_v1`

身份完全相同的文本直接按位置映射。其他输入先将 released hints 组成连通候选组；非连续的组不能用包围区间假装包含完整候选。候选只能在实际字符相等时提供精确锚点。

精确 hint 组、唯一精确段落、唯一句子按覆盖字符数降序，再按 hint/段落/句子优先级、旧新起点排序。仅接受双侧尚未占用的区间。通过最大覆盖字符数的非交叉子序列确定主顺序，等分时保留较早候选；未进入该子序列的精确锚点作为移动候选。没有实现额外的语义邻域评分。

在主顺序锚点之间，将连续、单调且不跨锚点的非精确 hint 组作为局部搜索窗口；其余窗口用确定性的字符 `SequenceMatcher(autojunk=False)` 对齐。重复但未被较长唯一上下文或精确 hint 解决的句子/段落保留歧义，不能再次参与字符匹配。每个字符只映射一次，映射两端必须逐字符相等。hint 内精确子串也不等于人工认可的语义对应。

单个字符 diff 窗口的旧长 × 新长超过 100,000,000 时跳过，并将未匹配范围标为歧义。该界限是开发阶段的运行保护，不是统计阈值。初版试跑暴露了大窗口跳过问题，因此补入非精确句子候选的局部搜索，并将原 25,000,000 上限调整至当前值。历史开发 runs 保留；正式报告只绑定最终实现。

纯块置换若最后只剩两侧同字符多重集的空白，按字符值和原顺序配对，单独标为 `move_whitespace_occurrence`。这个规则只处理剩余全部为空白的情形，不把正文修改当成移动。

同时运行停用 hints 的敏感性条件。它与主条件都不是人工真值；出现较大差异或可比覆盖偏低时，应优先做人工审计。指标报告中的成功仅表示程序完成，不能解释为对齐已经正确。

## 分块基线

`fixed` 和 `recursive` 是本项目原创的确定性参考实现，不宣称复刻某框架版本。chunker 只接收单个 canonical 文档、tokenizer 和参数，不读取旧新对齐。

`fixed` 用全文无特殊 token 的 offset 做 token 窗口，切点落在下一 token 起点；遇到重叠 offset 向后移动，避免切开同一原始字符。原文始终直接切片，不经过 tokenizer decode。分块后的局部重分词可能增加词首 token，故实际 core 可略超过 target；报告实际超长数。

`recursive` 按段落空行 → 单换行 → `. ! ?` 后空格 → 空白 → token fallback 的层级拆分，每层贪心打包。过大的片段递归拆分；fallback 用局部计数细分，确保 core 不超 target。它可能产生明显小于 512 的块，因此本轮不是实际长度匹配实验。

两种方法的 core 必须按顺序无损覆盖原文；overlap 只在 core 划定后前置上一块的 token 后缀，不改变核心边界。source/payload 不一致、派生块、空 core、覆盖缺口、超模型上下文都拒绝，暂不支持部分覆盖方法。

## 指标 v0.3-diagnostic 的确定口径

主要公式继承 [v0.3 指标文档](metric_definitions.md)。新增明确实现细节如下：

- **token 质量**：每个非零长度 source token 在其原始字符区间均分质量 1；重叠 token 各自贡献相加，并报告重叠字符数。总质量仍等于 source token 数。无效/零长度 source offset 或未覆盖的非空白原始字符，使相关 token 指标为 NA；字符指标与完整 payload tokens 保留。空白漏映射显式记录。
- **完整输入**：payload tokens 包含特殊 token 和可选 prefix；实际调用数为 0。source 质量与完整输入计数不是同一个量。
- **边界**：只计 core 的内部切点；可比 gap 的两侧字符必须在旧新文档中保持相邻同序。URBC、BCR、分子/分母和可比覆盖均保留；无可比 gap 时 NA。
- **缓存**：规范 JSON 编码完整 payload 和声明的模型配置，再 SHA-256；hash 相同还检查序列化字节。向量身份不含版本或位置。新版本的同一 miss 只计划计算一次，所有对应 occurrence 的 source 并集用于 coverage/UAF。完整重算参考同时保留 occurrence 总量和唯一 payload 总量。
- **传播**：边界使用 gap 坐标；重计算影响使用未变字符区间的两个端点，取距离编辑集合的上确界。替换/插入是区间，纯删除投影为 gap。多编辑保持区间并集，不用凸包；移动内容及接缝单列。token 距离取沿途质量，atomic 距离明确为跨过的句子起点数；没有句子单元则 NA。
- **索引**：相同 payload 先按精确 source 对应配对，再按原顺序 FIFO。每条 occurrence 存 doc/version/source/core；因此版本 ID 更新可让所有已配对记录产生 metadata_update。这是逻辑操作数，不是物理写入。

每个 ratio 保存 value、numerator、denominator、unit、NA reason，绝对量保留在 counts。源坐标与 payload 缓存 trace 可分别复算。测试包括手算插入/替换、删除接缝、移动、重复、many-to-many、空文档、overlap、配置/prefix 变化、分数质量、真实 Unicode offset、截断拒绝、失败记录、文件不覆盖和确定性复跑。

## 尚未实现和下一步

URBC_atomic、historical-cache/回滚、连续版本 CMC、deduplicated-index 敏感性、派生或有损适配器、随机方法噪声尚未实现；不得把这次测试通过说成整个规格已验收。模型 revision 写入身份是为冻结估算条件，pooling/precision 的实际推理尚未验证。

下一步优先人工核查这 5 篇中的对齐敏感/歧义片段，再扩展到协议要求的 20 个审计 transition；修正前后重算方法差值。随后接 semantic、CDC、LinkRag，并建立小型证据标注集。质量评估和强先行工作对照完成前，不根据这 5 篇的成本均值判断算法优劣。
