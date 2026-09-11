# 内审记录：风险自查与审稿人模拟

2026-09-11，对应 `paper/main.tex` 第三次编译版本（6 页）。目的：在投稿前把审稿人最可能提的问题逐条对到正文段落，没有对应段落的就补。

## A. 风险表逐条对应（`docs/paper_plan.md` §7）

| 风险 | 论文里在哪、怎么应对 | 状态 |
| --- | --- | --- |
| 样本量 44 篇 | Setup 说明两批独立采样、规则相同；Results 按文档配对自助区间，中文区间宽时直说；图 2 用 402 例受控编辑补机制；Limitations 第一句承认 | 已覆盖 |
| AI 标签非金标准 | Metrics 与 Setup 各一句"AI-reviewed, not gold"，说明程序校验与独立复核；Limitations 承认；**抽查一致率待填** | 待抽查 |
| 块长不可比 | Setup 给冻结参数与实际中位比 1.17；Results 给参数网格范围与翻转例子；Limitations 给逐篇通过比例 1/5、5/12 | 已覆盖 |
| 与 Steadlith/KARA 自带基准重复 | Related Work 区分真实修订 vs 合成编辑、稠密模型 vs 哈希、精确输入 token vs 块数；KARA 不可比原因在 Limitations | 已覆盖 |
| 没有真实更新时间 | Metrics 明确 $R_c$ 是模型输入不是时延或价格；"Cost in practice" 段再说一次 | 已覆盖 |
| 中文坐标 NA、位置归因 | 位置分析（图 2）只用受控编辑；正式 ER/UAF 未报的原因在 Limitations | 已覆盖 |

## B. 审稿人模拟（只读 PDF 的视角）

### 最可能质疑的三点

1. **"结论就是 fixed 最差，这不是常识吗？"**
   回应在 Results 末段与 Conclusion：新东西不是排序本身，而是（a）代价差是找回率差的一个量级以上，（b）内容感知两法的顺序随参数翻转，静态评测看不到这两点。Intro 的贡献 (iii) 已按这三点写。
2. **"44 篇维基百科能推广吗？"**
   不推广。全文没有跨领域声明；Limitations 第一句限定"one source, adjacent versions only"。审稿人若要求更多语料，回复为"本文给出的是测量程序与一个可复现的基准，语料扩展是后续工作"。
3. **"AI 标签可信吗？"**
   已把标签描述成"程序校验 + 独立模型复核"，并给出漏检可逐条归因的例子。仍缺人工一致率，这是投稿前最后一项必做。

### 可能看不懂的三处（已改或需注意）

- "source-projected CDC"：Setup 已解释为"把 Steadlith 的切点投影回原文，使三法对同一字符串无损分割"。
- "document-balanced median"：Setup 首次出现处已释义为按文档取中位再取中位；如仍嫌绕，可改为 "per-document median chunk length"。
- "atom"：Metrics 定义为词 / 汉字 / 标点；Intro 开场例子用 "words" 避免术语。

### 觉得多余、已处理的三处

- 原 Intro 用一篇 arXiv 论文 0.69% / 86 倍的旧诊断做开场；仓库自己的案例报告已指出该数字混有抽取误差，容易被抓。**已换成基准内的真实例子**（enwiki-3397：改动 0.13%，fixed 重算 49%，recursive 8%）。
- Related Work 第二段过长，已拆为"Reuse across versions"与"Index maintenance and revision corpora"。
- Results 里的补充表原本只在补充材料，审稿人拿不到；已升为表 3、表 4。

## C. 投稿前仍需人来做的事（按对录用的影响排序）

1. 20 项标签抽查，一致率写进 Limitations（脚本与步骤见 `docs/paper_phases/phase3_credibility.md`）。
2. 请一位没参与写作的合作者只读 PDF 30 分钟，按"最想质疑的三点 / 看不懂的三处 / 多余的三处"记录，回填本文件 B 节。
3. 对照 AIBDCC 的 CFP 与投稿系统逐项核对：是否双盲（若是，去掉作者块与仓库链接）、关键词数量、是否要求 IEEE 版权声明、是否要求邮箱、参考文献格式是否必须 IEEEtran。用会议提供的模板文件替换 `\documentclass`。
4. 英文润色一遍，只改语法与用词，不改数字与限定语。
5. 提前至少两天提交，记录提交版本的 commit、PDF sha256 和时间到 `docs/decision_log.md`。
