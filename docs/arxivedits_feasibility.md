# arXivEdits 初步可行性与数据计划

首次核查：2026-09-06。以下为最初分片探查记录。2026-09-07 的 [十篇原论文试水](../reports/dataset_pilot_001.md) 已发现引言截断与摘要范围不一致，三篇隔离；长度合格不能视为全文可靠。当前数据入口与复现方法见 [数据集说明](dataset_pilot_001.md)，尚未完成双人人工审核或正式评测。

## 1. 本次实际检查

来源：[chaojiang06/arXivEdits](https://github.com/chaojiang06/arXivEdits)，SHA `113913d68522c1c8428d8e191d5c9bed633da6ce`，文件 `data/sentence_alignment/dev.json`，7,992,738 bytes。SHA-256 和可复查结果见 [probe manifest](../manifests/arxivedits_dev_probe.json)。未读取该数据集 test/train 的内容来调参。

| 项目 | 本分片观察值 |
| --- | --- |
| 文档 | 75 |
| 版本总数 | 188 |
| 两版本文档 | 51 |
| 三版本文档 | 11 |
| 四版本文档 | 12 |
| 五版本文档 | 1 |
| 各版本空白分词后的长度 min/median/max | 545 / 3434 / 8526 words |
| 许可证字段 | 145 个版本标 nonexclusive-distrib；43 个标 assumed-1991-2003 |

words 由 `str.split()` 计算，**不是 embedding token 数**。版本数量不能自动证明中间版本完整；合法相邻 transition 还需按实际版本号和正文检查。

外层键为 document ID，数字版本键下为 `sentence_id -> text`。并列存在 `alignment`、`auto_identical_alignment`、`auto_nearly_identical_alignment`、`manual_alignment_paragraph_alignment`、其他 alignment 诊断、`license` 与 `arxiv_link`。这些字段不互斥，不把各列表长度相加当作独立标注数。

## 2. 抽样发现与范围限制

按 `Random(17).sample(sorted(document_ids), 5)` 抽取了 hep-th-0308084、1906.06378、1608.00709、1805.06408、1606.06490，检查字段、版本长度及少量 alignment 片段。这是代理阅读检查，不是两位人工审阅者的质量标注。

发现标题标记被保留；存在 `[MATH]`、`[EQUATION]`、`[REF]`、`[CITATION]` 等占位符；有句子拆分和跨多个相邻版本的 alignment 边。因此：

- 不能假设句子 ID 的序号或 alignment 列表顺序就是全文顺序；按 ID 右侧版本/段落/句子数字解析，并核验。老式 arXiv ID 含连字符，必须从右侧切分。
- alignment 先按实际 old/new version 过滤；many-to-many 关系按候选组处理，不能直接作一对一“未变原子”。
- `[MATH]` 内容相同不证明原公式相同。本语料主结果只针对抽取后的可观察文本，无法观测的公式变化不计为“已证明稳定”。
- 某版本包含相同抽取文本可能是无变化，也可能是不可见内容变化；无编辑输入适合测试 pipeline 噪声，不证明原论文无编辑。
- 不在该抽取文本上臆造原始表格 / 图片结构。结构受控编辑先用原创 Markdown fixtures，真实结构语料另设恢复检查。

## 3. 重建与筛选合同

按版本内 paragraph/sentence 索引排序；同段句子以单个空格连接，段落以双换行连接。这个重建文本与原 LaTeX / PDF 并非逐字一致，命名为 `released_sentence_reconstruction_v1`，保存序列化规则及 hash；保留到每个原始 sentence ID 的 offset 映射。缺失 / 重复索引、孤立 alignment 端点、无法解析 ID 都作为数据错误输出。

先筛选每版本至少 1024 个冻结 tokenizer tokens 的长文档候选；不足者单列 short-document，不默默消失。该阈值是 P0 工程筛选起点。保留 0 编辑、小编辑、中编辑、大改写各层的数量；实际编辑比例和各类比例须完成字符对齐后计算，本次未测。

每篇至少一个合法 pair 即可进入 P0；连续版本子集按真实序列测 CMC。每篇 2–3 次修订不再作为首轮所有文档的硬条件。不得将人工合成修订填到真实版本链里。

原文使用依据和可公开重分发依据分别记录；仓库当前为私有，第三方数据仍只保存来源、ID、hash、配置和汇总统计。作者仓库逐版本声明不同原文许可，不能将整个数据包直接标为 MIT 或统一 CC BY。本次不复制该语料全文到 GitHub。

## 4. 后续数据工作

| 任务 | 完成证据 |
| --- | --- |
| 全部分片结构与版本清单 | file hash、文档 ID、实际版本号、可连接 pair、异常清单；final held-out 只做不暴露结果的完整性检查 |
| 重建核验 | 随机检查 10 篇的段落顺序/标题与可获得原文的对应，量化缺失范围；不是仅看 JSON 可解析 |
| tokenizer 长度和占位符分布 | min/quantiles/max、不同许可证/领域的覆盖率、有效样本流程表 |
| 真实编辑与对齐审计 | 协议要求的 20 个 transition 参考检查，至少 10 个双人复核；记录指标偏差 |
| 跨语料防泄漏 | arXiv/source ID 和正文 hash 去重，原始文档组不跨本研究划分 |
| 许可 / 发布记录 | 逐版本 provenance 和发布决策，缺失字段显式列出 |

## 5. 备用语料

[IteraTeR](https://github.com/vipulraheja/IteraTeR/blob/41adc0818356f78b362a9382a3732e0529f3fe35/dataset/README.md) 的 document-level 记录包含 doc_id、revision_depth、before_revision、after_revision、edit_actions 与 domain。后续只先筛选足够长的 Wikipedia/Wikinews 来源，并核对源版本和条款。v2/Plus 与原始 IteraTeR 不混用，Newsela 相关条款单独处理。

[ARIES](https://github.com/allenai/aries) 提供 S2ORC parses、source/target pdf ID 与段落级 edits，可作为同科学域备用。作者声明数据 ODC-BY 1.0、代码 Apache-2.0；本次未下载全文包或验证恢复质量。ARIES 评论—编辑标签不能直接转成检索 qrels。

需要更长真实历史时才考虑 Wikimedia revisions；在 P0 数据不能满足时调整计划，而不立即扩大下载规模。
