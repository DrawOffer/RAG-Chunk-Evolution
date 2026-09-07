# 数据集试水包 001

更新：2026-09-07。用途：用一小批真实修订验证来源、重建、隔离规则与版本证据数据格式。本批只供开发，不是正式 P0、方法比较或人工金标准。

后续进展：这份冻结数据包的 5 篇 smoke 候选已用于 [基础分块试水](chunking_pilot_001.md)和 [更新放大自动诊断](../reports/update_amplification_pilot_001.md)。这些是独立运行，没有修改本数据包，也没有将来源、证据或自然对齐的人工审核状态改为通过。跨阶段状态统一见 [当前工作总览](pilot_readiness_report.md)。

## 已经准备的内容

| 项目 | 数量 / 状态 |
| --- | --- |
| 固定候选 | 10 篇 dev 文档，每篇 v1→v2，共 20 版本 |
| 正文修订试水 | 5 篇 / 10 版本 / 5 对 |
| 另外保留 | 1 篇高占位符压力样本、1 篇抽取正文相同对照 |
| 隔离 | 3 篇，保留原始候选及隔离原因 |
| 原论文 | 20 份固定版本 PDF 均下载并保存 SHA-256 |
| 问答格式试水 | 5 个代理草稿问题、10 条逐版本证据；含一个答案随版本改变的问题 |
| 人工审核 / 正式 qrels | 0；机器核验和代理阅读不能代替两位人工审阅 |

最重要的发现是：原数据中的文本可重建、长度合格，并不证明论文正文被完整保留。详见 [本轮发现](../reports/dataset_pilot_001.md)。此前全量清点中的 739 篇是长度合格候选，不是经过原文审核的可用数；本批是分层风险抽样，也不能用 3/10 推算整个数据集的问题率。

## 来源、划分与抽样

来源为 arXivEdits 作者仓库 113913d68522c1c8428d8e191d5c9bed633da6ce 的 sentence_alignment/dev.json，原文件 SHA-256 为 2252147b738a52133f7617b352c7e77639b0efe951adeacb3e371a4cd6dbfadf。只读取这一分片，不打开 train/test；原 dev 的全部 75 篇登记为本研究 development，所有版本与衍生问题保持同组。

每篇只使用数值连续的 v1、v2。两侧至少 1,024 个固定 BGE-M3 tokenizer source tokens。先分抽取文本相同对照，再分任一侧占位符字符占比 ≥0.15 的风险样本；其余正文变化样本按两侧较短长度分为 <4,096、4,096–8,191、≥8,192 三层。每层按 SHA-256("20260907:" + document_id) 排序取前两篇。0.15 是本批风险抽查的工作阈值，不是领域标准。

抽样不读取分块结果、对齐优劣或检索成绩。候选名单与 20 份正文 hash 已冻结在 [配置](../configs/dataset_pilot_001.json)，脚本会重新计算抽样并验证一致。其目的是覆盖不同输入情况，不估计总体均值。

## 本地文件怎么用

本次实际产物在 data/processed/pilot_001/。全文和 PDF 均在 Git 忽略目录；仓库只保存原创工具、配置、问答草稿、来源标识、hash 与汇总。

| 文件 | 用途 |
| --- | --- |
| review.html | 可展开的旧新全文、逐句差异、问答草稿和隔离原因；差异仅辅助阅读 |
| smoke_documents.jsonl | 当前正文试水入口，5 篇 × 2 版本；已供基础分块使用，不是人工认证的完整论文 |
| smoke_transitions.jsonl | 对应 5 个 v1→v2 配对 |
| documents.jsonl / transitions.jsonl | 全部 10 篇候选，保留隔离和对照样本以便复查 |
| curation.json | 逐篇使用决定、代理检查范围、理由和版本来源；人工状态仍 pending |
| questions.jsonl | 5 个英文问题及按版本区分的答案草稿 |
| qrels.draft.jsonl | 10 条证据，绑定 document_id、version_id、canonical hash 与字符区间 |
| split_registry.json | 原 dev 75 篇的 development 登记；不能混入 final held-out |
| review_tasks.csv | 两位人工审阅者的空白任务表；先另存副本再填写 |
| manifest.json / summary.json | 数据、配置、实现、依赖与输出 hash，生成状态和统计 |

请从 smoke 文件开始后续开发。全部候选文件用于追踪和异常检查；不能忘记读取 curation 后直接将 10 篇作为主实验数据。即使进入 smoke，仍只针对抽取后可观察正文，不能声称已经验证公式、表格、图片或全文语义。

## 数据与证据合同

canonical_document_v1 使用 Python Unicode 字符坐标，区间左闭右开。句子 ID 从右侧解析版本、段落和句子序号，按数值排序；仅将 CRLF/CR 变为 LF。同段句子拼一个空格，段落拼两个换行，新增分隔符单列。正文不会转小写、去占位符、删参考文献或按答案改写。每句保留源 ID、字符区间和句子 hash，段落区间也验证一致。

重建内容等于作者发布的抽取句子，不等于原 PDF。正文 hash 固定后，修复抽取范围必须使用新数据版本和新的证据坐标，不能直接覆盖已有文件。PDF、tokenizer、发布 JSON 分别锁定 hash，下载发现已有错误文件会报错，不覆盖。

version_evidence_draft_v1 的证据集合绑定具体版本原文；本批每个问题每版只有一个充分证据区间。校验版本、句子归属、区间边界、正文 hash、片段 hash，并拒绝把公式/引用占位符用作本批答案证据。没有任何方法的 chunk ID。四个问题选用未变证据，一个问题逐版本记录不同答案。

所有问题都带 agent_draft 标记，human_reviewers=0、eligible_for_final_evaluation=false。当前未覆盖无答案、多段联合证据、充分证据替代集合，也没有建立固定多文档检索 distractor 池。因此这 5 个问题只验证标注数据格式，不能用于得出检索质量结论。

## 原论文检查的能力边界

用 pdftotext 26.04.0 提取固定 PDF 的文本。在每个 canonical 版本的前、中、后附近选择较长自然语言片段，检查 12 个规范化连续词能否在某一 PDF 页面中找到。60 个探针中 59 个自动匹配；剩余一个横跨 PDF 第 12、14 页，代理查阅确认文本存在，保留自动失败记录。

19/20 个版本能读到匹配的首页 arXiv 版本水印。0907.1345v2 未读到水印，另外用固定版本 URL、PDF hash、官方 v2 页面题名及摘要交叉核对。页脚日期可能由排版时生成，不能据它替代版本身份。

正文词数与 PDF 提取词数的比值仅作排查提示；它受到公式、图表、参考文献与 PDF 读取顺序影响，不是“全文保留率”。尤其是引言截断样本，其三个锚点也能全部匹配，所以锚点通过不能证明全文完整。本轮结合开头、结尾、章节标题和原 PDF 后续正文，隔离了三篇范围不一致样本。

原文审查是代理阅读及有限机器检查；协议中的自然对齐精确率/召回率和双人复核均未完成。

## 重新生成

需要 Python 3.12+、uv；原 PDF 审计另需系统提供 pdftotext。在仓库根目录运行：

    uv sync --locked
    uv run python scripts/dataset_pilot.py fetch
    uv run python scripts/dataset_pilot.py build --output data/processed/pilot_local_001
    uv run python scripts/dataset_pilot.py validate --output data/processed/pilot_local_001
    uv run python scripts/pilot_sources.py fetch
    uv run python scripts/pilot_sources.py audit --pack data/processed/pilot_local_001 --output data/interim/pilot_sources_local_001
    uv run pytest -q

输出目录必须不存在；本次的 pilot_001、pilot_001_replay 和早期开发包全部保留。机器 manifest 锁定输出文件，因此填写审核表时先复制到 data/interim/ 中以审阅者命名的新文件，不修改冻结包。下载只涉及 dev 数据、tokenizer 和这 20 份论文 PDF，不下载模型权重。

可以直接打开 review.html；本次另在 127.0.0.1:8766 提供临时本地预览，不发布到公网。

## 后续数据工作

先核对这 5 篇的 10 个版本及 10 条证据，记录标题/段落范围、正文头尾、占位符损失、证据充分性与版本答案是否一致。5 篇中若再发现抽取范围不一致，继续隔离，不为了凑数改成通过。

本批验证流程与人工意见一致后，再从 dev 沿用质量要求、另冻抽样配置和名单，扩大到 20–30 篇；不得根据分块表现选样。三个隔离样本的修复独立进行：比较可获得的原始源文件与发布句子范围，决定统一重建范围或更换抽取来源；重建后另建 canonical 版本。没有完成这些之前，不重新估计主实验可用总数，也不做方法排名。
