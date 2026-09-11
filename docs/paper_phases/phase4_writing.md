# 阶段 4：论文撰写

**状态（2026-09-11）**：全文初稿已写入 `paper/main.tex`（摘要、Introduction、Related Work、Measuring Update Cost、Benchmark and Setup、Results、Why Recomputation Happens、Limitations and Conclusion），两表两图全部引用，KARA 限制句通过 `snippets/kara.tex` 引入。待做：本地编译看页数、按 CHECKLIST 逐节核对、填作者信息、插入抽查一致率。

## 作用

按 `docs/paper_plan.md` 第 5 节的六页分配写出全文与补充材料。

## 为什么这个顺序

材料最全的先写，能尽早发现数字或图表的缺口；依赖全局判断的 Introduction 和摘要最后写，避免反复改。

## 输入

- `paper/` 骨架与 `paper/CHECKLIST.md`（阶段 0）
- `reports/paper_summary_001.md/json`（阶段 1）
- `paper/figures/`、`paper/tables/`（阶段 2）
- 阶段 3 的三份产出（可后补）
- 现有文档：`docs/metric_definitions.md`、`docs/research_protocol.md`、`docs/literature_audit.md`、`docs/revision_dataset_requirements.md`、三篇机制案例报告

## 具体步骤

按下面顺序，每节写完对照 CHECKLIST 勾一次。

### 第 1 步：Setup（1 页，第 1–2 天）

从 `docs/research_protocol.md` 与 `docs/retrieval_diagnostic_001.md` 提炼：来源选取规则与幅度分层（一张小表：语言 × 幅度篇数，数字来自 paper_summary）、问题与证据绑定方式、AI 复核流程一段、三方法配置一段（fixed 304 / recursive 400 / CDC 176–352，上限 512，无重叠）、BGE-M3 与 2048 预算一段、统计一句（按文档自助）。

### 第 2 步：Results（1.75 页，第 3–4 天）

依次：表 1 一段、表 2 一段（含敏感性范围行，来自 `basic_validation_001.json` 的 `groups[].ranges`）、参数翻转例子一段（recursive 400→448）、图 1 一段、按幅度分层一句（表进补充材料）、漏检归因一段（11 条对应 4 题）与中文天花板效应。每个数字都引用 paper_summary 或两份基础实验报告的字段，不手敲。

### 第 3 步：Measuring Update Cost（0.75 页，第 5 天）

从 `docs/metric_definitions.md` 第 2、5 节提炼：复用定义、重算比例公式、atom edit fraction 定义与"非正式 ER"声明、无编辑对照；手算合同一句话。UAF、URBC、传播半径不进正文，脚注指向补充材料。

### 第 4 步：Why Recomputation Happens（0.75 页，第 6 天）

围绕图 2 写：fixed 的位置依赖、recursive 的段落隔离、CDC 居中的原因（块长约束与来源投影）；字面存在一段（`basic_experiments_001.md` 第 5 节：英文 fixed 未命中输入里 50% 的完整新块逐字存在于旧文，recursive 12%，CDC 33%）；CDC 失败原因一段（无空格长单元超过 352）。删除接缝与三篇 arXiv 案例只在补充材料。

### 第 5 步：Related Work（0.5 页，第 7 天）

三段：静态分块评测（Qu、Wang、Shaukat、Caspari）；文本复用工具（LBFS、FastCDC、KARA、Steadlith，插入阶段 3 任务 C 的段落）；动态索引与修订数据集合并一段。

### 第 6 步：Introduction（0.75 页，第 8 天）

开场例子（0.69% 改动放大 86 倍）→ 问题定义 → 三个 RQ → 三条贡献。贡献措辞照 `paper_plan.md` 3.3。

### 第 7 步：Limitations & Conclusion（0.5 页，第 9 天）

限制七条：样本量与分层仅描述；逐篇块长门槛中文 1/5、英文 5/12 通过；AI 标签非人工金标准与天花板效应（插入抽查一致率）；正式 UAF 未报；新参数下未测检索质量；单模型单语料；KARA 缺席（插入 `paper/snippets/kara.tex` 第二段）。结论两句加一条实践建议。

### 第 8 步：摘要与补充材料（第 10 天）

摘要 150 词内。补充材料：指标完整定义与手算合同摘要、来源规则与污染处理时间线、疑点组结果、402 例分层表、三篇机制案例摘要、KARA 探查表、复现命令与 manifest hash。

### 第 9 步：全文过检查表（第 11–12 天）

逐句核对 CHECKLIST：三个禁用表述（更新放大率、质量不下降/非劣、无条件的 CDC 不如 recursive）一处不留；每条主张在证据对照表中有对应行；页数在六页内。

## 产出

`paper/main.tex` 完整初稿、`docs/paper_supplement.md`、编译后的 PDF。

## 完成标准

- 正文六页内，两表两图全部引用。
- CHECKLIST 全部勾完。
- 所有数字可追溯到 paper_summary 字段或阶段 3 报告。

## 常见坑

- 不要从旧报告 markdown 里抄数字，两批口径不同。
- Results 里不要出现"显著"，区间只描述不确定性。
- Introduction 不要写"首次系统研究"，文献审计明确未确认这一点。
- 不要写任何"方法 X 比方法 Y 少重算 N 个百分点"的方法级结论；一律限定"在冻结参数下"，并紧跟敏感性范围。
- 中文 100% 找回率要主动解释为天花板效应，不能让审稿人先发现。
