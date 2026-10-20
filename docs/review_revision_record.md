# C060 审稿修订记录：取舍过程与新增实验

记录日期 2026-10-19；分支 `paper/reviewer-revision-20261019`，草稿 PR #28。本文件只整理过程，不替代决策日志：决策以 [D054](decision_log.md)、D055、D056、D057 为准，D057 与前三条不一致处以 D057 为准。内容按写作时的工作区状态记录；其后核对代理对回复信又做了三处改动（审稿人 2 原合并回复的 7 条意见拆成单独回复；开头说明标色版只标新增或改写内容、删除内容在回复中说明；D055 末尾指向 D057），已一并提交。

来源标注：未注明的内容来自仓库文件（决策日志、报告、`git log/diff`、文件时间戳）。标“（协调记录）”的内容来自协调会话的转述，仓库里没有原始记录。标“（判断）”的是本记录的评价，不是测量结果。

## 1. 结论摘要

- **正文改了什么**：最终只保留两类改动，一是审稿意见要求的内容，二是为保持 6 页、前后一致所必需的最少改动；其余投稿原文逐字恢复（D057）。修订稿仍为 6 页，干净版和标色版由同一份 `paper/main.tex` 生成。
- **多做了什么**：两组分析。第一组只读冻结结果（`reports/review_response_001`），包括 CDC 成功率与六种失败插补、递归切分规则统计、标签误差影响范围、抽查汇总和逐篇块长子集。第二组重新分块但只测成本（`reports/review_sensitivity_001`），即 143 篇文章、每种分块器 6 档块长的全量网格，外加“fixed 304 + 重叠 64”的成本检查；冻结参数下 429 个文章×方法的结果逐篇复现。
- **主要新结果**：非重叠 fixed 在两种语言的全部块长匹配条件下重算最高，58 个 fixed 对比区间中 57 个低于零；recursive 与 CDC 的先后随设置变化，网格不支持“CDC 比 recursive 省”；六种插补下中文 CDC−fixed 为 −13.5 至 −10.1 个百分点，区间都不含零；重叠 64 使 fixed 的重算比例只变化 −0.4（英文）和 +1.0（中文）个百分点，区间含零，但嵌入输入多出 24%–26%。
- **放在哪里**：正文只放摘要级数字。逐条件网格、按最大块长统计的失败数、诊断组、逐篇子集和重叠检查只在补充材料 S14 与回复信里。
- **刻意没做的**：三个预注册检索条件（step_down、step_up、fixed_overlap_64）已备好分块但没有运行；第二名标注者、CDC 回退切分、标签误差模拟、改标签后重评分都没做。
- **当前状态**：三轮改动和本记录均已提交并推送到 `paper/reviewer-revision-20261019`；PR #28 的标题和描述已更新为最终状态，仍为 draft。回复信和正文需作者确认后，按会议要求提交。

## 2. 背景与要求

- 稿件：AIBDCC 2026-C060，“Chunk Recomputation under Real Document Revisions: Measuring Update Cost and Retrieval Quality of Fixed, Recursive, and Content-Defined Chunking”。
- 审稿结论：两份审稿表都是 Accept (need revision)。三项技术指标都评 Good，质量与呈现各项都评 Yes，iThenticate 重复率 5%。审稿人 1 提了 a–d 四点。审稿人 2 提了三点，并问表 IV 是否必要；对原创性、动机、篇幅、标题、摘要、数学表述和结论则给了肯定评语。
- 时间：PR #28 描述写明提交截止为 2026-10-25；目标是 10-24 前完成（协调记录）。
- 会议邮件的三项要求（协调记录，仓库里没有邮件副本）：(1) 逐条回复每条审稿意见；(2) 按两份审稿表修改；(3) 提交两份修订稿，一份标色、一份干净。
- 篇幅：含参考文献 6 页，投稿版正好 6 页。第三轮试编时，恢复 RQ1、RQ3 或复现段里任何一句删掉的原文都会变成 7 页（D057），所以版面是硬约束。
- 本轮不变的冻结口径：协议 v0.9、指标 v0.2、冻结参数（fixed 304、recursive 400、CDC 最小/最大 176/352）、480 个版本标签，以及表 1–3 的数值（`reports/paper_summary_002.json`）。

## 3. 取舍原则

用户原话（2026-10-19，协调会话）：

> 任务是针对审稿人的意见精准修改而不是大规模修改

> 该做的实验是要做，但是要懂得取舍，比如说文章篇幅6页，多加实验会超页数，同时还有更简单的解决方法，那就不必做

> 论文写了人工标注，你就当成人工标注，这时应该认为数据记录出了问题

据此落实为以下规则（D057）：

1. **逐处对照投稿版**。以 `origin/main:paper/main.tex` 为基准做 diff，每一处改动要么对应一条审稿意见，要么是为 6 页和前后一致所必需的最少改动；其余原文逐字恢复。
2. **审稿人给了更简单的回应方式时优先用它**。四条意见都附带了最低要求：
   - 1a：“If this is not feasible, the authors should simply clarify that the observed cost–quality relationship refers only to the frozen configuration.”
   - 2-1：“At minimum, clarify why a 1.17 ratio is acceptable for the frozen comparison…”
   - 2-2：“…or explicitly discuss the direction of bias.”
   - 2-3：“…any available inter-annotator agreement, a sample audit, or a brief discussion…”
3. **分层放置**。正文只放审稿要求的结论和摘要级数字；完整表格放补充材料 S14；审稿人没要求的补充检查只在回复信里用一句话交代，并注明不在正文。
4. **结果不进正文的实验不跑**。检索条件因此全部取消（D057；`docs/review_retrieval_m4.md` 首段）。
5. **标签来源以正文为准**。正文“Human annotators assigned all 480 version-level labels”是正确表述；数据记录中的 AI 复核口径属于错误记录，由 D057 勘误，冻结文件不重写。

同时遵守 AGENTS.md 的实验纪律：不预先提出新算法，保留 NA、失败和负面结果，指标不改版本，不覆盖历史 runs/reports，不使用 final held-out。网格计划的 `final_held_out_used` 为 false。

## 4. 过程

三轮都发生在 2026-10-19，时间均为 UTC。第一、二轮的改动在 15:37:50 一并提交（`b2118c0`、`2c84175`），所以 git 历史不能区分这两轮，区分依据是 D054 与 D055。

### 4.1 第一轮：冻结结果上的措辞修正与复核分析（D054）

做法是不重跑分块或检索、不改标签，新增 `scripts/review_response_analysis.py`，输出 `reports/review_response_001.md/json`。输入有三部分：`paper_summary_002`；两次标签抽查报告；Actions artifact `10268978420` 里的块长网格汇总（hash 与 `basic_experiments_001` 的记录一致）和重渲染的原文快照（48 个版本中 46 个与冻结正文 hash 一致）。

正文改动按意见逐条进行：1a 写明成本—质量关系只适用于冻结配置。当时没跑检索，理由是开发环境里没有逐版本的问题与证据包。1b 写明 canonical 文本和切分规则，并把原文“then character boundaries”更正为回退到 token 窗口。1c/2-2 在表 1 加成功率列，并补六种插补。1d 在摘要、贡献、结果、限制、结论里加 non-overlapping。2-1 新增“Length mismatch”段，用开发网格（英文 12 篇、中文 5 篇）和逐篇子集作证据。2-3 报告 60 项抽查和单个标签的权重。表 IV 删除，三个均值并入正文。

为保持 6 页，这一轮还删了“Cost in practice”段、Setup 里重复的检索打包描述和若干重复句，压缩了图 1、图 2 的图注；压缩时一度误删“按编辑量分组”段，后已原样恢复。（判断）这一轮的问题在于为腾版面删改了审稿人没有要求改的原文，第三轮对此做了纠正。

### 4.2 第二轮：只测成本的全量网格、检索准备与独立核对（D055、D056）

协调者提出六个候选实验，用户逐项决定（协调记录）：

| # | 候选实验 | 对应意见 | 用户决定 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 全量块长网格，只测成本 | 2-1 | 做 | 已完成（§6.1 E4） |
| 2 | fixed 加 64 token 重叠，只测成本 | 1d | 协调者估计要“几个小时”，用户问这是不是机器限制；答复是工程量而不是算力 | 在网格运行中一并完成（§6.2 E7） |
| 3 | 另两组预注册参数加重叠条件下的检索 | 1a | 可以用 Apple M4 或租 GPU | 分块已备好并核对；第三轮取消，未执行（§6.3） |
| 4 | 抽样请第二名独立标注者，计算标注者间一致性 | 2-3 | 能不做就不做 | 未做 |
| 5 | CDC 加回退切分，避免 4 篇中文失败 | 1c | 不做 | 未做 |
| 6 | 标签误差模拟 | 2-3 | 不做 | 未做，改用解析上界 |

网格计划 `configs/review_sensitivity_001.json` 在出任何新结果之前冻结（sha256 `504cf4e9…`），然后在 143 篇冻结正文上运行。逐行文件写于 13:46–14:32，约 46 分钟，机器为 2 核；协调者事前估计约 15 分钟（协调记录）。

正文方面，第五节原有的“The content-aware ranking is parameter-dependent”段与“Length mismatch”段合并成“Length settings and mismatch”，改用全量网格的数字，逐篇子集移到 S14 和回复信；摘要、限制、结论改为引用全量网格；限制段加了一句重叠 64 的成本结果；表 2 的标题与末列表头注明为早期开发样本网格，数值不变。

D056 为三个检索条件准备好分块和 Apple M4 运行手册，详见 §6.3。

之后做了一次独立核对：约 300 个引用数值由独立代码重算（D055 末条）。据此修改的内容：

- 删去第五节一句未经检验的机制解释，即 recursive 的重算为何随 target 上升；
- 1.17 一律注明为新版中位块长比（按两版计，旧版中文 1.18、英文 1.19）；
- “recursive 最长 101/116”改为“最长或并列最长”（有 1 篇中文并列）；
- 第六节小标题改为“Why CDC fails”；
- 回复 2-2 改为只有 fixed 与 recursive 的均值因排除而升高（67.1%→68.4%、55.2%→55.7%），CDC 在失败文章上没有观测；
- 回复 2-1 把“不敏感”改为“变化不足 4（英文）与 6（中文）个百分点”；
- S14 中一个插补区间的上界原为二次舍入得到的 +3.7，更正为 +3.6。

### 4.3 第三轮：按“精确修改”收窄（D057）

用户在第二轮提交后提出 §3 的原则，修订随即收窄：

- `71c43ca`（15:54）：先取消 step_down、step_up 两个检索条件，保留 fixed_overlap_64 作为不进正文的补充检查，同时为 `retrieve`/`summarize` 加 `--conditions` 选项。
- `5edc2da`（16:00）：M4 手册标为“未执行”。重叠检索的结果同样不会进正文，也一并取消。
- 工作区改动（未提交）：恢复投稿原文，删去正文中的重叠成本句，网格段恢复原结构，加入 `\rev{}` 标色机制，重写回复信。明细见 §4.4 和 §7。
- 网格代码核对：报告生成后，`scripts/review_sensitivity.py` 的 hash 从 `8bb736e3…` 变为 `871fa15c…`；按协调者核对，只改了 `prepare`。用新代码复跑的 `runs/review_sensitivity_grid_002` 在完成 22 篇、402 个逐行文件时中断，中断原因据协调记录是共享机器内存不足；这 402 个文件与 `runs/review_sensitivity_grid_001/rows` 的同名文件逐字节一致。完整复跑没有做。

### 4.4 前后反复的几处

| 内容 | 第一、二轮 | 第三轮 | 依据 |
| --- | --- | --- | --- |
| 第五节“Cost in practice” | 第一轮整段删除 | 逐字恢复，只加 non-overlapping（1d） | 非审稿要求的删除 |
| 第六节字面存在检查的两句 | 删除 | 逐字恢复 | 同上 |
| 第三节检索质量段 | 并入了打包规则 | 恢复投稿原文 | 同上 |
| 第六节小标题 | “CDC failures.”→“Why CDC fails” | 恢复“CDC failures.”；第五节新段命名为“CDC failure sensitivity.” | 同上 |
| 机制句“Recursive packing can regroup…” | 第二轮核对时作为未经检验的解释删去 | 作为投稿原文恢复 | D057 核对过全量英文网格：recursive 在 400→448 时由 37.9% 升到 46.2%，CDC 同一步为 43.3%→43.8%，数据支持“recursive 上升明显更多”；该句仍是带“can”的解释，未经检验 |
| 网格段结构 | 合并成“Length settings and mismatch” | 恢复原标题、首句与结构，只把开发网格证据换成全量网格 | 精确修改 |
| 重叠 64 成本 | 第二轮写进限制段 | 从正文删去，正文只留“Fixed-size results use non-overlapping windows only.”，数字只在 S14 与回复信 1d | 审稿人只要求写明“非重叠” |
| 摘要的网格句 | 第二轮整句改写 | 回到原句，只改“cost-only parameter grid”，删“on a fixed subset”和“English”，“reverses”改为“changes” | 点估计在两种语言中都变号，但没有区间低于零 |
| 结论 | 第二轮改写网格句 | 回到原句，只加 1a、1d 的限定并删“English” | 精确修改 |
| 检索 | 第一轮未跑；第二轮为 M4 做好准备 | 不跑 | 1a 允许只作澄清，正文已满 6 页 |
| 1.17 的措辞 | 第二轮一律写作新版中位块长比 | 第四节保留“new-version”；限制段恢复投稿原句“the realised median ratio is 1.17” | 逐字恢复。（判断）两处不矛盾，但措辞不统一，是否统一由作者决定 |

## 5. 逐条意见的取舍

**审稿人 1 总评**：认为问题重要、协议描述清楚。回复信致谢，正文不改。

**审稿人 1a：检索只在冻结配置下评估。**
- 可选做法：(1) 在 step_down、step_up（加重叠）条件下用 BGE-M3 重新检索；(2) 按审稿人给的替代做法写明适用范围。
- 选择：(2)。(1) 的分块已准备并核对，但没有运行。
- 位置：正文 RQ3 加一句，说明找回率及成本—质量比较只对应冻结配置、网格只测成本；摘要加“at these parameters”和“cost-only”；结论加“at the frozen parameters”；限制段原有的“Retrieval quality was measured only at frozen parameters.”不变。回复信说明采用了替代做法。
- 理由：审稿人明确接受澄清；正文已满 6 页，检索结果放不进正文；按原则 4，不进正文的实验不跑。

**审稿人 1b：写清递归切分规则，尤其是中英文差异。**
- 选择：第四节写明 canonical 文本（段落、标题、列表项各为一块，块间空一行）以及 fixed、recursive 的具体规则；规则与语言无关，但中文句末标点很少后接空白，超长的中文块通常回退到 token 窗口。同时更正投稿版的错误：最后一级回退是 token 窗口，不是字符边界。
- 位置：正文第四节（含“566 个递归块中 555 个在块边界结束”）；回复信另给“3,307 个块中 10 个超过 400”；S14 给分语言统计。
- 理由：这是审稿人直接要求的；统计取自已有快照，不需要新运行。

**审稿人 1c：让 4 个 CDC 中文失败更显眼，并把它作为方法的运行特性来讨论。**
- 可选做法：(1) 表 1 加成功率列，正文加段落；(2) 给 CDC 加回退切分来消除失败；(3) 把网格中按最大块长统计的失败数写进正文。
- 选择：(1)。(2) 不做；(3) 只放回复信和 S14。
- 位置：表 1 新增“Succ.”列；摘要加“(it failed on 4 of 62 Chinese articles)”；第五节新段“CDC failure sensitivity”；第六节“CDC failures”加一句，说明这是 CDC 的运行特性，未分词的中文需要分词或回退切分，而这会改变切点且未评估。
- 理由：(2) 相当于新的方法变体，接近“不预先宣称新算法”的纪律，用户也决定不做；(3) 受页数限制。

**审稿人 1d：凡涉及 fixed 的结论都写明“非重叠”。**
- 可选做法：(1) 只改措辞；(2) 另测重叠 64 的成本；(3) 测重叠条件下的检索；(4) 把重叠结果写进正文。
- 选择：(1) 写进正文；(2) 做了，只放 S14 和回复信的一句话；(3) 备好未跑；(4) 第二轮做过，第三轮撤回。
- 位置：摘要、贡献 (iii)、RQ1、Cost in practice、网格段结论、表 1 标题、结论都加 non-overlapping；限制段加一句“Fixed-size results use non-overlapping windows only.”。
- 理由：审稿人只要求措辞。重叠设置是协议 v0.9 第 4 节列为“暂缓”的敏感性设置，成本检查顺带在网格运行中完成，作为补充信息留在正文之外。

**审稿人 2 的肯定评语**（原创性、动机、篇幅、标题、摘要、数学表述、结论）：回复信逐项致谢，并说明标题、记号和摘要结构不变；摘要只加了审稿人 1 要求的限定，以及对全量网格的描述；结论只加限定，并因网格覆盖两种语言而删去“English”。

**审稿人 2 关于表 IV：只有一行，是否必要。**
- 选择：删除表 IV，三个 arXivEdits 均值（94.5%、81.4%、80.2%）写进第五节正文。
- 理由：直接按意见修改，同时节省版面。

**审稿人 2-1：实际中位块长比 1.17，主排序在更严格的块长匹配下是否稳健。**
- 可选做法：(1) 只解释 1.17；(2) 用开发网格（12 英文、5 中文）收紧门槛；(3) 逐篇事后子集；(4) 全量只测成本网格；(5) 在评测集上重调参数；(6) 在块长匹配条件下做检索。
- 选择：(1)+(4) 写进正文；(2)、(3) 只放 S14 和回复信；(5) 不做，因为会用评测数据选参数；(6) 不做。
- 位置：第四节说明 1.17 主要来自 recursive 块在 116 篇中有 101 篇最长或并列最长，并指向第五节；第五节网格段写明 1.17 超过 1.15、不重调参数、中文只用 CDC 在各档都成功的 47 篇，并给出匹配条件下的范围；表 2 末列注明为早期开发样本网格。回复信给出 1.10、1.05 门槛、诊断组和逐篇子集。
- 理由：(1) 是最低要求，(4) 是审稿人建议的敏感性分析，而且只测成本，不涉及模型和标签。开发网格样本太小（中文只有 5 篇），在全量网格出来后不再作为正文证据。

**审稿人 2-2：把失败作为 NA 排除可能带来选择偏差。**
- 可选做法：(1) 维持原来的单一最坏情况句；(2) 多种插补规则加偏差方向讨论；(3) 用回退切分消除失败。
- 选择：(2)。
- 位置：第五节“CDC failure sensitivity”给出范围，取代原第四节的最坏情况句；S14 有完整表格；回复信讨论偏差方向。
- 理由：审稿人点名的就是这两种做法；插补值是情景，不是测量。

**审稿人 2-3：标签未经多人独立裁决。**
- 可选做法：(1) 请第二名标注者抽样，计算一致性；(2) 报告已有的作者抽查；(3) 讨论标签误差的影响；(4) 标签误差模拟；(5) 用更正后的标签重评分。
- 选择：(2)+(3)。
- 位置：限制段写明没有标注者间一致性，并报告 60 项抽查中 57 项同意、3 项不同意都是不可回答标签；RQ3 讨论在配对设计下单个标签的影响范围，因此不按找回率给方法排序。
- 理由：审稿人接受“抽查或讨论”。(1) 需要新的人工工作，用户倾向不做；(4) 信息增益小，解析上界已够用；(5) 曾在 PR #25 做过（2026-09-20 合并），后由 PR #26 撤回，本轮也规定不改标签。

## 6. 新增实验与分析

### 6.1 做了并写入正文

**E1 CDC 成功率与失败插补**（审稿人 1c、2-2）
- 目的：让失败可见，并估计把失败排除为 NA 时可能带来的偏差。
- 输入：`reports/paper_summary_002.json` 的逐篇结果，只读，不重新分块。
- 输出：`reports/review_response_001.md` §1；JSON 键 `success_rates`、`cdc_failure_imputation`。
- 成功率：主组中文 fixed 62/62、recursive 62/62、CDC 58/62；主组英文三法都是 58/58；诊断组中文 16/16、英文 7/7，三法都成功。失败的 4 篇为 zhwiki-24386、zhwiki-43886、zhwiki-631739、zhwiki-97710。
- 插补（中文主组 62 篇，按文章配对 bootstrap，2,000 次，seed 20260911）：

  | 规则 | 篇数 | CDC 均值 (%) | CDC−fixed [95% CI] | CDC−recursive [95% CI] |
  | --- | ---: | ---: | --- | --- |
  | 排除失败（冻结表 2） | 58 | 54.0 | −14.4 [−21.5, −7.9] | −1.7 [−6.8, +3.7] |
  | 全量重算（R = 1） | 62 | 57.0 | −10.1 [−17.9, −2.7] | +1.9 [−4.1, +8.1] |
  | 成功中文 CDC 的均值 | 62 | 54.0 | −13.1 [−19.8, −6.8] | −1.1 [−6.6, +4.2] |
  | 按改动幅度分组的成功中文 CDC 均值 | 62 | 54.3 | −12.8 [−19.4, −6.6] | −0.8 [−6.1, +4.4] |
  | 同篇 recursive 值 | 62 | 53.6 | −13.5 [−19.9, −7.4] | −1.6 [−6.7, +3.5] |
  | 同篇 fixed 值 | 62 | 53.7 | −13.4 [−19.8, −7.3] | −1.5 [−6.7, +3.6] |
  | 同篇两基线中较大者 | 62 | 53.8 | −13.3 [−19.6, −7.2] | −1.3 [−6.5, +3.8] |

- 偏差方向：失败的 4 篇在两个基线下的重算比例偏低（fixed 48.3%、recursive 46.8%；其余 58 篇为 68.4%、55.7%），两个基线在这 4 篇上的找回率都是 1。排除它们只会抬高 fixed 与 recursive 的均值（67.1%→68.4%、55.2%→55.7%），CDC 在这 4 篇上没有观测值。
- 校验：“排除失败”规则必须逐位重现冻结表 2 的中文区间，否则脚本报错。
- 用在哪：表 1 成功率列；第五节“CDC failure sensitivity”（只给范围和全量重算区间）；S14 完整表；回复信 1c、2-2。

**E2 递归切分规则的实际触发情况**（审稿人 1b）
- 输入：Actions artifact `10268978420` 中 24 篇敏感性文章的重渲染快照（48 个版本中 46 个与冻结正文 hash 一致：中文 22/24，英文 24/24）和固定 tokenizer。
- 输出：`reports/review_response_001.md` §3；JSON 键 `recursive_rule_profile`。
- 结果：中文 1,473 个块中 4 个超过 400；块内句末标点 1,316 个，只有 144 个后接空白；202 个递归块中 198 个在块边界结束。英文 1,834 个块中 6 个超过 400；句末标点 2,722 个，2,399 个后接空白；364 个递归块中 357 个在块边界结束。两种语言都没有单换行。合计 3,307 个块中 10 个超过 400，566 个递归块中 555 个在块边界结束。
- 用在哪：第四节（555/566）；回复信 1b（10/3,307）；S14。

**E3 标签误差的影响范围与抽查汇总**（审稿人 2-3）
- 输入：`paper_summary_002` 逐篇找回率；`reports/label_spot_check_001.json`（18/20 同意）、`reports/label_spot_check_002.json`（39/40 同意）。这里只是汇总已有抽查，没有新做抽查。
- 输出：`reports/review_response_001.md` §4；JSON 键 `label_sensitivity`。
- 结果：中文 58 篇共同成功文章中 54 篇三法全部找回，3 篇三法找回率不同，1 篇三法相同但没有全部找回；英文分别为 51、5、2；合计 105/116 篇三法全部找回。每篇最多 4 个可评分标签，单个标签占语言均值 1/(58m)，即 0.43–1.72 个百分点。抽查合计 60 项：同意 57、不同意 3、不确定 0，3 项不同意都是不可回答标签，而对应版本其实含有相关信息。
- 用在哪：RQ3（105/116、0.4–1.7）；限制段（60/57）；S14；回复信 2-3。

**E4 全量只测成本的块长网格**（审稿人 2-1；结论同时用于 1c、1d 的措辞）
- 预注册：`configs/review_sensitivity_001.json`，sha256 `504cf4e9a6b7…`，在任何新结果出来前写定。其中 `frozen_before` 写明当时只知道已发表的 24 篇网格，`final_held_out_used` 为 false。
- 设计：每种方法 6 档 target（256、304、352、400、448、496；CDC 最大值等于 target，最小值为 target//2），每组 6×6×6 = 216 个组合；块长门槛 1.15、1.10、1.05，新旧两版的文档平衡中位块长比都须满足；不重调参数，全部组合都报告。
- 输入：五个冻结分块运行对应的 143 篇冻结正文（主组中文 62、英文 58；诊断组中文 16、英文 7）和固定 tokenizer。不调用模型，不跑检索，不读标签。
- 代码与输出：`scripts/review_sensitivity.py grid` → `runs/review_sensitivity_grid_001`（不入库；summary sha256 `a8a73c2d…`，2,717 个逐行文件）；`scripts/review_sensitivity_report.py` → `reports/review_sensitivity_001.md/json`。
- 失败：CDC 在中文上共失败 37 次，按最大块长 256/304/352/400/448/496 计，主组为 15/6/4/4/3/2 篇，诊断组为 3/0/0/0/0/0 篇；fixed、recursive 和重叠变体都没有失败，英文也没有失败。失败保留为 NA。每组网格只用在全部档位都成功的文章，因此主组中文用 47/62 篇，诊断组中文用 13/16 篇（JSON 键 `failures`、`groups[].sweep_common_document_ids`）。
- 各档平均重算比例的范围（`groups[].recompute_range_over_targets`）：

  | 组 | 篇数 | fixed (%) | recursive (%) | CDC (%) | fixed 最小值高于另两法最大值 |
  | --- | ---: | --- | --- | --- | --- |
  | 主组中文 | 47/62 | 65.2–70.8 | 46.6–61.3 | 47.8–62.6 | 是 |
  | 主组英文 | 58/58 | 56.5–60.2 | 33.0–46.6 | 41.1–44.5 | 是 |
  | 诊断组中文 | 13/16 | 65.6–70.7 | 48.2–63.2 | 52.2–66.8 | 否（CDC 最大 66.8） |
  | 诊断组英文 | 7/7 | 45.0–51.9 | 22.0–37.4 | 25.7–44.1 | 是 |

- 块长匹配条件（主组；`groups[].gates[]`、`primary_totals`）：

  | 组 | 门槛 | 条件数 | fixed 最高 | CDC−fixed | recursive−fixed | fixed 对比区间 < 0 | CDC−recursive | CDC−recursive 区间 > 0 / < 0 |
  | --- | --- | ---: | ---: | --- | --- | ---: | --- | --- |
  | 中文 | ≤1.15 | 15 | 15 | −16.6 至 −6.6 | −16.4 至 −5.9 | 29/30 | −0.7 至 +5.5 | 6 / 0 |
  | 中文 | ≤1.10 | 7 | 7 | −14.7 至 −6.6 | −16.4 至 −8.3 | 14/14 | −0.7 至 +5.5 | 3 / 0 |
  | 中文 | ≤1.05 | 4 | 4 | −14.7 至 −7.1 | −16.4 至 −8.3 | 8/8 | +0.3 至 +5.5 | 2 / 0 |
  | 英文 | ≤1.15 | 14 | 14 | −16.4 至 −13.7 | −20.8 至 −12.5 | 28/28 | −2.4 至 +6.2 | 7 / 0 |
  | 英文 | ≤1.10 | 6 | 6 | −15.7 至 −14.2 | −20.8 至 −13.6 | 12/12 | −2.2 至 +6.0 | 4 / 0 |
  | 英文 | ≤1.05 | 3 | 3 | −15.7 至 −14.9 | −20.8 至 −14.0 | 6/6 | −1.8 至 +6.0 | 2 / 0 |

  主组合计：≤1.15 时 58 个 fixed 对比中 57 个区间低于零，≤1.10 时 26/26，≤1.05 时 14/14。唯一的例外是中文 recursive−fixed 在 target 352/448/400（fixed/recursive/CDC）下为 −5.9 [−13.6, +0.8]，到 1.10 门槛时这一条件已被排除。CDC−recursive 在 ≤1.15 的 29 个条件中有 13 个区间高于零、0 个低于零，所以网格不支持“CDC 比 recursive 省”，论文也不对二者排序。（负面结果，保留。）
- 诊断组（`diagnostic_totals`）：≤1.15 的 24 个条件中 fixed 都最高，但 48 个 fixed 对比只有 14 个区间低于零（中文 7/28，英文 7/20），多数含零。
- 机制句用到的数字：全量英文 58 篇中，recursive 在 target 400→448 时由 37.9% 升到 46.2%；CDC 在 448 时为 43.8%，400 时为 43.3%。
- 校验：计划、summary 与 manifest 的 hash 一致；2,717 个逐行文件都重算了 hash，失败清单与汇总一致；冻结 target 下 429 个文章×方法与 `paper_summary_002` 逐篇比对，0 个不一致；2,680 个成功行的无编辑对照全为零（`checks`）；报告重放与正式报告逐字节一致；用新代码中断复跑得到的 402 个逐行文件与原网格逐字节一致（§4.3）。
- 解释限制：区间是每个条件单独计算的，各条件共享文章、彼此不独立，也没有做多重比较校正，所以只能算敏感性条件，不是显著性检验。这是敏感性分析，不是指标修改，不新增指标版本。
- 用在哪：第五节网格段（47 篇、14/15 个匹配条件、CDC−recursive 范围、13/29、fixed 对 CDC 高出 13.7–16.4 和 6.6–16.6 个百分点、57/58、更严格门槛全部低于零、37.9/46.2/43.8）；摘要、限制、结论的措辞；S14 完整表；回复信 2-1。`reports/review_sensitivity_001.md` §9 列出每个引用数值及其 JSON 键。

### 6.2 做了，只放补充材料或回复信

- **E5 网格中按最大块长统计的 CDC 失败数**（1c）：数字见 E4“失败”一项，说明最大块长越小，被拒的未分词中文越多。放在回复信 1c 和 S14；正文因页数没有加。
- **E6 诊断组网格**（2-1）：数字见 E4“诊断组”一项。放在回复信 2-1 和 S14。
- **E7 fixed 重叠 64 的成本检查**（1d）
  - 设置：fixed 304 token、与前一窗口最多共享 64 token，recursive 和 CDC 用冻结参数（计划 `overlap` 键；协议 v0.9 第 4 节把 overlap=64 列为暂缓的敏感性设置）。只测成本，在网格运行中一并完成。
  - 结果（`reports/review_sensitivity_001.md` §7，JSON 键 `overlap`）：

    | 组 | 篇数 | fixed (%) | 重叠 (%) | 重叠−fixed [95% CI] | 完整输入倍率 | 重算输入倍率 | recursive−重叠 | CDC−重叠 |
    | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
    | 主组中文 | 62 | 67.1 | 68.1 | +1.0 [−0.5, +2.5] | 1.242 | 1.256 | −14.0 [−20.8, −7.6] | −15.7 [−22.4, −9.4] |
    | 主组英文 | 58 | 57.4 | 57.0 | −0.4 [−2.1, +1.1] | 1.255 | 1.238 | −19.2 [−25.9, −12.5] | −14.2 [−20.3, −8.7] |
    | 诊断组中文 | 16 | 70.8 | 72.3 | +1.4 [−1.8, +5.0] | 1.247 | 1.253 | −9.9 [−20.4, −2.0] | −11.6 [−20.7, −3.6] |
    | 诊断组英文 | 7 | 45.0 | 46.4 | +1.3 [−2.3, +5.4] | 1.249 | 1.271 | −11.1 [−36.2, +6.1] | −10.5 [−26.4, +1.5] |

    回复信引用的“嵌入输入多出 24%–26%”和“recursive、CDC 仍低 14.0–19.2 个百分点”只指主组；诊断组重算输入倍率最高为 1.271。
  - 去向：第二轮写进限制段，第三轮移出正文；现在只在 S14 和回复信 1d 的一句话里，并注明不在正文。没有做检索。
- **E8 逐篇事后块长子集**（2-1，`review_response_001` §2，JSON 键 `per_article_length_matching`）：从冻结主组共同成功池中，按每篇自己的新版中位块长比筛选（按块长筛，不按结果筛）。

  | 语言 | 比值上限 | 篇数 | CDC−fixed [95% CI] | recursive−fixed [95% CI] |
  | --- | --- | ---: | --- | --- |
  | 中文 | 不限 | 58 | −14.4 [−21.5, −7.9] | −12.7 [−19.7, −6.2] |
  | 中文 | ≤1.15 | 22 | −20.3 [−33.4, −7.3] | −17.4 [−31.0, −5.1] |
  | 中文 | ≤1.10 | 10 | −9.8 [−29.1, +3.9] | −7.8 [−28.0, +7.4] |
  | 英文 | 不限 | 58 | −14.7 [−20.5, −9.2] | −19.6 [−26.2, −13.2] |
  | 英文 | ≤1.15 | 23 | −10.8 [−17.8, −4.6] | −17.3 [−26.5, −8.7] |
  | 英文 | ≤1.10 | 12 | −5.1 [−12.4, +1.2] | −10.5 [−19.4, −2.8] |
  | 英文 | ≤1.05 | 4 | −11.3 [−22.5, −0.0] | −13.9 [−27.6, −0.1] |

  中文 ≤1.05 只剩 1 篇，不给区间。≤1.10 时四个对比的点估计都保持同号，但其中 3 个区间含零。第一轮写在正文，第二轮移到 S14 和回复信 2-1 第 3 点。
- **E9 开发网格的更严格门槛**（2-1，`review_response_001` §2，JSON 键 `grid_length_matching`）：Actions artifact 中的 6×6×6 重渲染网格，主组英文 12 篇、中文 5 篇。英文 fixed 在各档为 67.4–75.1%，≤1.15 的 10 个条件中 fixed 都最高，CDC−fixed 为 −24.6 至 −11.0。中文 fixed 为 47.7–56.8%，≤1.15 的 18 个条件中 fixed 只有 14 个最高，CDC−fixed 为 −12.3 至 +3.0，与 CDC 有重叠。第一轮写在正文；全量网格出来后，正文不再使用（第二轮），只在 S14 保留。表 2 末列仍是投稿时的开发样本网格（`basic_validation_001`，四档字节级重放），数值不变，标题和表头注明了这一点。

### 6.3 准备了但没有执行：三个检索条件（审稿人 1a、1d）

- 计划：`configs/review_sensitivity_001.json` 的 `retrieval_conditions` 定义了三个条件：step_down（fixed 256 / recursive 352 / CDC 304）、step_up（352 / 448 / 400）、fixed_overlap_64（fixed 304 重叠 64，另两法用冻结参数）。只用主组三批，沿用冻结的问题和标签，BGE-M3 revision 5617a9f，Apple MPS float32，预算 2048，候选上限 100。
- 已完成的准备（D056）：`runs/review_sensitivity_chunks_001`，每个条件 360 行，CDC 中文失败依次为 6、4、4 篇，与网格同参数下的失败一致。step_down、step_up 的成功行与网格逐行一致（工作量完全相等，重算比例误差不超过 1e-12）；fixed_overlap_64 中 fixed 行与网格的重叠行一致，recursive 和 CDC 与 `paper_summary_002` 完全相同。在不同进程、路径和 `PYTHONHASHSEED` 下都能逐字节复现。参考索引为 `configs/review_sensitivity_001_expected_chunks_index.json`（sha256 `e13a1930…`，只含 hash、文章 ID 和失败列表）。运行手册是 `docs/review_retrieval_m4.md`；`--conditions` 选项见 `71c43ca`。
- 取消经过：`71c43ca` 先取消 step_down、step_up，`5edc2da` 与 D057 再取消 fixed_overlap_64。
- 取消原因：审稿人 1a 接受只作澄清；正文已满 6 页；结果不会进正文。
- 状态：没有任何检索结果，也不据此报告任何结论。计划、索引和手册作为未执行的预注册计划保留。

### 6.4 没有做

| 项目 | 对应意见 | 决定 | 原因 | 替代做法 |
| --- | --- | --- | --- | --- |
| 抽样请第二名独立标注者，计算标注者间一致性 | 2-3 | 用户：能不做就不做（协调记录） | 需要新的人工工作；审稿人接受抽查或讨论 | 限制段写明没有一致性数据，报告 60 项作者抽查 |
| CDC 加回退切分，避免中文失败 | 1c | 用户：不做（协调记录） | 属于新方法变体，接近“不预先宣称新算法”的纪律，且会改变固定版本 CDC 的切点 | 第六节写明需要分词或回退切分、未评估；E1 的六种插补 |
| 标签误差模拟 | 2-3 | 用户：不做（协调记录） | 信息增益小 | 解析上界：单个标签占 0.4–1.7 个百分点；105/116 篇三法全部找回 |
| 用更正后的标签重评分 | 2-3 | 不建议、没做 | PR #25 做过（2026-09-20 合并），后由 PR #26（2026-09-22 合并）撤回；本轮不改标签 | 抽查只报告一致率 |
| 在评测集上重调块长参数 | 2-1 | 不做 | 会用评测数据选参数 | 网格不重调，全部组合都报告 |
| 新参数或重叠条件下的检索 | 1a、1d | 准备后取消 | 见 §6.3 | 正文写明只适用于冻结配置 |

## 7. 为页数保留的非审稿改动与未恢复原文

以下内容取自 D057，与回复信末节“Changes made only to stay within six pages”对应。删掉的文字在标色版里不显示，只能看回复信这一节。

**因页数没能恢复的投稿原文。** 试编时，恢复 RQ1、RQ3 或复现段中任何一处都会变成 7 页；其余几项更长，没有逐一试编。

1. RQ1：“The separate 23-article diagnostic cohort is excluded from the primary analysis.”
2. RQ3：“Unanswerable versions remain outside the denominator.”
3. 限制段的“Residual annotation error could still obscure recall differences of the few percentage points observed.”和“The small observed recall differences do not establish equivalence.”，并入抽查句末尾的“residual errors could still obscure the few-point recall differences”；RQ3 保留了“they do not establish equivalence”。
4. 第四节检索段的预算短语“in rank order, into a 2048-input-token budget”，以及重复的找回率定义“Evidence recall is 1 if the packed chunks cover a sufficient evidence set; unanswerable versions are excluded.”（第三节已有这两项；打包规则保留）。
5. 复现段的压缩措辞：“are derived from frozen experimental runs”→“come from frozen runs”，“is summarised separately and reproduced through”→“is reproduced by”，“but not redistributed”→“, not redistributed”。
6. 图 1、图 2 的图注压缩，内容不变。

**审稿要求的新增文字也做了压缩**，以腾出版面：第四节分块段末句、RQ3 的标签误差讨论、第六节的运行特性句、限制段的抽查句，数字不变。

**为前后一致所做的最少改动**（据 `git diff origin/main -- paper/`；每处都与某条意见挂钩）：

- 第四节把“Chunks do not overlap, and no chunk may exceed…”改为“No chunk may exceed…”，“不重叠”并入 fixed 规则，因为 recursive 与 CDC 本来就是无损划分（1b）。
- 第四节原来关于 CDC 失败的两句和最坏情况句，压成一句“CDC failed on four Chinese articles, which we retain as NA…”，最坏情况由第五节的插补段取代（1c、2-2）。
- 第四节“which we treat as a limitation”改为说明 1.17 的来源（2-1）。
- 摘要删去“on a fixed subset”和“English”，“reverses”改为“changes”；结论删去“English”；限制段“the parameter grid covers only a 24-article subset”改为“the order of recursive chunking and CDC changes across grid settings”，保留“universal”（全量网格覆盖两种语言，2-1）。
- 网格段的例子数字换成全量网格：原来的 42.3%→61.5%、CDC 46.9%，改为 37.9%→46.2%、43.8%；原来 fixed 对 CDC 高 11.0–24.6 个百分点，改为 13.7–16.4（英文）与 6.6–16.6（中文）。
- 表 1 的 `\tabcolsep` 由 4pt 改为 3.5pt，以容纳新增的成功率列；表 2 改了标题与末列表头，数值不变；复现段加入“sensitivity analyses,”。

## 8. 已知但不在本次范围内的问题

以下各项都没有在本轮处理，列出来供作者决定。

1. **标签来源字段**：`reports/paper_summary_002.json` 的 `scope` 为 `development_data_ai_reviewed_labels_not_human_gold`，caveats 也写着 “Evidence labels are AI-reviewed, not human gold…”；协议 v0.9 开头和 D039–D040 记录的也是 AI 复核标签路线。按用户意见以正文的人工标注表述为准，D057 已做勘误，冻结报告与运行不重写。
2. **README 过时**：`README.md` 最后一次修改是 2026-09-20，没有提到审稿修订；正文仍是旧口径，例如“40 项人工抽查已完成（39 同意、1 不同意）”“所测 CDC 有 1/26 篇处理失败”。
3. **CHECKLIST 与现稿不一致**：这几行在投稿版里就已存在，至今仍在。
   - “每节必含”的 Limitations 一项写着“AI 标签与第一批复核接受率（102/104）、抽查一致率（39/40）”，现稿则写人工标注、60 项抽查 57 项同意，且没有引用 102/104。
   - “页数”一节写着“2026-09-13 按 002 口径本地 Tectonic 编译”和“三表两图……（原表 4 退回补充材料）”，现稿是三表三图，表 IV 的数字已并入正文。
4. **报告 §9 的“使用位置”列过时**：`reports/review_sensitivity_001.md` §9 仍写着“paper §V Length settings”，重叠数值仍标为“paper §VII Limitations”。D057 收窄后，这些数值只在 S14 和回复信里。按“历史报告不覆盖”的规则没有改，`reports/README.md` 已加说明。
5. **PR #28 的标题和描述**：已在提交本记录时更新为最终状态（不再写“检索待运行”）。
6. **第三轮之后的测试**：独立核对在第三轮修改后运行全套测试，348 passed；已记入 CHECKLIST。
7. **网格完整复跑没有做**：网格脚本的 hash 已变，只复跑了 22 篇、402 个逐行文件，结果一致（§4.3）。
8. **编译说明不统一**：`docs/paper_reproduction.md` 的通用说明写“`tectonic main.tex` 或 `pdflatex` + `bibtex`”，修订稿实际用 TinyTeX 的 `latexmk -xelatex` 构建；D054 记录未用 Tectonic 复核。
9. **1.17 的措辞不统一**：见 §4.4 最后一行。

## 9. 产物清单

**分支提交**（`git log origin/main..HEAD`，均已推送；PR #28 包含这 4 个）：

| commit | 时间 (UTC) | 内容 |
| --- | --- | --- |
| `b2118c0` | 15:37:50 | 复核分析脚本、网格计划与脚本、报告渲染脚本、参考索引、M4 手册、三份测试、两份报告 |
| `2c84175` | 15:37:50 | 第一、二轮的正文、表 1/2、回复信草稿、S14、D054–D056 |
| `71c43ca` | 15:54:29 | M4 检索只留重叠条件，加 `--conditions` |
| `5edc2da` | 16:00:27 | M4 手册标为未执行（D057） |

**未提交的第三轮改动**（12 个文件）：`docs/current_direction.md`、`docs/decision_log.md`（D057）、`docs/paper_reproduction.md`、`docs/paper_supplement.md`、`paper/CHECKLIST.md`、`paper/main.tex`、`paper/response_to_reviewers.md`、`paper/tables/tab1_main.tex`、`paper/tables/tab2_paired.tex`、`reports/README.md`、`scripts/paper_figures.py`、`tests/test_paper_figures.py`。

**PR**：https://github.com/ql-link/RAG-Chunk-Evolution/pull/28（draft，base `main`，head `paper/reviewer-revision-20261019`）。

**报告与配置（入库）**：
- `reports/review_response_001.md/json`：冻结结果上的复核分析。
- `reports/review_sensitivity_001.md/json`：全量成本网格与重叠检查；§9 为引用数值索引。
- `configs/review_sensitivity_001.json`：预注册计划，sha256 `504cf4e9…`。
- `configs/review_sensitivity_001_expected_chunks_index.json`：检索分块参考索引，sha256 `e13a1930…`。
- `docs/review_retrieval_m4.md`：M4 检索手册，未执行。
- `docs/paper_supplement.md` S14：补充材料中的审稿敏感性表格。
- `paper/response_to_reviewers.md`：回复信草稿，需作者确认。

**脚本与测试**：`scripts/review_response_analysis.py`、`scripts/review_sensitivity.py`、`scripts/review_sensitivity_report.py`、`scripts/paper_figures.py`（生成带 `\rev{}` 的表 1、表 2）；`tests/test_review_response_analysis.py`、`tests/test_review_sensitivity.py`、`tests/test_review_sensitivity_report.py`、`tests/test_paper_figures.py`。

**本地运行目录（不入库）**：`runs/review_sensitivity_grid_001`（正式网格）、`runs/review_sensitivity_grid_002`（中断的复跑，402 个逐行文件）、`runs/review_sensitivity_chunks_001`（检索分块准备）。

**两份修订稿**：由同一份 `paper/main.tex` 生成；`\rev{}` 默认原样输出，构建前定义 `\revmarked=1` 时显示为蓝色。命令见 `docs/paper_reproduction.md`“审稿修订稿：干净版与标色版（D057）”：

```bash
cd paper
latexmk -xelatex -outdir=/tmp/rce_build -interaction=nonstopmode -halt-on-error main.tex
latexmk -xelatex -outdir=/tmp/rce_build_marked -interaction=nonstopmode -halt-on-error \
  -usepretex='\def\revmarked{1}' main.tex
pdftotext -layout /tmp/rce_build/main.pdf /tmp/rce_clean.txt
pdftotext -layout /tmp/rce_build_marked/main.pdf /tmp/rce_marked.txt
cmp /tmp/rce_clean.txt /tmp/rce_marked.txt   # 文本层与分页必须逐字节一致
cp /tmp/rce_build/main.pdf /tmp/AIBDCC2026-C060-revised-clean.pdf
cp /tmp/rce_build_marked/main.pdf /tmp/AIBDCC2026-C060-revised-marked.pdf
```

写作时的构建产物（16:12 UTC 由当时的 `main.tex` 生成；`/tmp` 不持久，正文再改就必须重建）：

| 文件 | 页数 | sha256 |
| --- | ---: | --- |
| `/tmp/AIBDCC2026-C060-revised-clean.pdf` | 6 | `349eeff66d9c…` |
| `/tmp/AIBDCC2026-C060-revised-marked.pdf` | 6 | `ae129ac6f404…` |

D057 记录：两份 PDF 均为 6 页、0 条 Overfull、无未解析引用，`pdftotext -layout` 文本逐字节一致；去掉 `\rev{}` 后的源文件与标记前的版本相同。

**剩余步骤**：作者确认回复信与正文；提交第三轮改动并更新 PR #28 的标题和描述；按会议要求提交标色版、干净版和逐条回复。

## 10. 后续（2026-10-20，D058）

独立复核后用户的决定与随之的改动，详见 [D058](decision_log.md)：

- 审稿人 1a 维持澄清写法；审稿人 1d 补做重叠 fixed 的检索（32 与 64 两档，新计划 `configs/review_sensitivity_002.json`，sha256 `ac4f4f2d…`），第二名标注者不做。
- 图 1、图 2 保留，高度由 2.9 英寸压到 2.4 英寸，为约 40 词的重叠结果句腾位；试编确认当前稿加 65 词会变成 7 页，压图后加 38 词仍为 6 页。
- 表 2 末列由早期开发网格范围改为全量网格 1.15 门槛范围（数值、标题标色），消除与摘要、结论的表面矛盾；开发网格范围保留在 S14 与 `figures_data.json`。回复信开头和 2-1 相应改写。
- 第四节、第六节无定义的"24-article sensitivity set"改为"24-article development subset"。
- §9 中"未提交的第三轮改动"一项已随 `fa309fe` 提交，本节不再重复列出。
- 复核时重跑了 4 个修订相关测试文件（24 项通过），未复跑全套测试。

重叠检索已于 2026-10-20 在 M4 完成并核验（6 个目录 success、分块 hash 与参考索引一致、recursive/CDC 行复现冻结找回率 0 不一致），报告 `reports/review_overlap_002.md`。主要结果：重叠 fixed 的重算比例与非重叠相差不超过 1.3 个百分点，输入多 10%–26%；找回率中文 −0.9（32）与 +0.0（64），区间均含零；英文下降 3.0（32）与 3.9（64，区间不含零）个百分点。独立复核的结果与待改正文见 D058 末条。已写入 RQ3 段一句、限制段、S14 与回复信 1d；两版 PDF 6 页。

## 补记（2026-10-20）：回复信改为邮件

回复信改为一封邮件同时答复两位审稿人，致谢只写一次，只描述修订稿正文中的正式修改；S14、诊断组、事后子集、按最大块长的失败数、重叠检索的对照细节等未写入正文的内容不再在信中出现（D059）。

补记（2026-10-20，D060）：修订稿换上投稿版（`ba73fc3`）的前置部分后为 7 页，经作者块下方空白减 2 行、图 1–2 压至 2.0 英寸与图 3 压至 1.6 英寸、删去第四节重复的 NA 说明句并把图 1–2 图注各压为 2 行，回到 6 页；回复信该句改为图 1–3。

## 补记（2026-10-20）：已提交

修订稿与回复已于 2026-10-20 通过邮件提交；首封邮件附件版本有误，已发更正邮件，以更正邮件为准（D061）。投稿版与修订稿分别见标签 `c060-submitted-2026-09-24`、`c060-revised-2026-10-20`。
