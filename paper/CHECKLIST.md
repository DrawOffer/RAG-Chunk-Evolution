# 写作检查表

## 投稿前残留检查

2026-09-20：当前标注说明经追溯审计后恢复为 `AI-reviewed, not human gold`，见[追溯检查](../reports/label_traceability_001.md)与决策日志 D054。作者报告已完成人工核验，但在最终人工结果与冻结评分输入缺少逐项映射时，不将后者升级为人工金标准。三条人工异议已按决策日志 D055 裁决并重评分，当前数字来自 `paper_summary_003`；这项定向裁决不构成全部标签的独立人工金标准。

- 正文用“主实验结果”“外部检查”等研究名称；内部汇总文件名、运行编号和对应字段仅保留在[复现说明](../docs/paper_reproduction.md)及仓库记录中。
- 检查实际导出的 PDF：搜索内部文件编号、本地路径、TODO、占位符和作者修改指令，再结合上下文人工判断；不将第三方软件版本或必要的方法披露当作残留删除。
- 标注说明与作者确认的实际流程一致；人工标注不等于每个标签都有多名标注者独立裁决，也不自动证明样本筛选是人工完成。
- 历史抽查记录留在原始报告中，不用抽查数量代表最终标注覆盖范围，不改写历史标签或运行的来源记录。
- 检查 PDF 属性、XMP 和内嵌附件，确认匿名信息及文件来源字段；投稿 PDF 由已审核源码直接编译，不以旧 PDF 的附件清理代替正文同步。

2026-09-19：正文现以用户提供的修订 PDF 为准，见 [同步记录](../docs/paper_reference_sync.md)。摘要及七节正文已比对；按用户最新选择，两张单语分组柱状图分别编号图 1、图 2，原始散点图保留供查阅，受控编辑图为图 3。下方 2026-09-13 检查记录作为历史保留，不用于覆盖本次修订稿的标签状态表述。

每写完一节勾一次。来源：`docs/paper_plan.md` 3.1、3.2、3.4。2026-09-20 重核：主结果数字逐项对到 `reports/paper_summary_003.json`，三条异议对到 `reports/label_adjudication_001.json`；参数敏感性和机制证据继续对到 `basic_validation_001.md`、`basic_experiments_001.md`、`update_amplification_pilot_001.md` 与 `paper/figures_data.json`。

## 禁用表述（一处不留）

- [x] "更新放大率 / update amplification factor" 作为本文结果指标（正式 UAF 为 NA；只说 recompute fraction）
- [x] "质量不下降 / no quality loss / non-inferior"（只说 "no systematic quality loss observed"）
- [x] 不加条件的 "CDC 不如 recursive"（须限定"冻结参数下"并紧跟敏感性范围；块长比 1.17 已在 Setup 与 Limitations 说明）
- [x] "首次系统研究 / first systematic study"
- [x] "显著 / significant"（区间只描述不确定性）
- [x] 任何不加"在冻结参数下"限定的方法级排名（recursive < CDC 之类）；敏感性实验证明它随参数翻转

## 主张与证据

| 主张 | 证据来源 | 强度 | 已核 |
| --- | --- | --- | --- |
| fixed 重算最多，所有块长匹配英文条件下都最差 | paper_summary table2；basic_validation groups.ranges | 强 | [x] |
| 冻结参数下 fixed 成本最高；recursive 与 CDC 顺序因语言而异 | paper_summary_003 table2 | 中 | [x] |
| CDC 与 recursive 排序随参数翻转 | basic_validation_001 §4 例子；basic_experiments_001 附录 | 强 | [x] |
| 未命中块一半逐字存在于旧文（fixed） | basic_experiments_001 §5 | 强 | [x] |
| 小改动可牵连大量输入 | calibrated_coverage 受控编辑；图 2 | 强 | [x] |
| 三方法找回率接近，漏检可逐条归因 | paper_summary table1；漏检诊断 | 中 | [x] |
| 测量可靠 | core_metric_contracts_001 | 强 | [x] |
| 不把 recursive 与 CDC 排成跨语言普遍顺序 | paper_summary_003 table2；块长敏感性范围 | 强 | [x] |
| 按幅度分层 | by_size_band，仅描述 | 弱 | [x] |
| 编辑量与重算量关系 | 图 1（atom edit fraction） | 中 | [x] |

## 每节必含

- [x] Intro：开场例子、三个 RQ、三条贡献
- [x] Metrics：复用定义、重算比例公式、atom edit fraction 非正式 ER 声明、无编辑对照
- [x] Setup：语言 × 幅度小表、三方法参数、BGE-M3、2048 预算、按文档自助
- [x] Results：表 1、表 2（含敏感性范围行）、图 1、参数翻转例子、双语找回率与区间
- [x] Mechanisms：图 2、字面存在比例、CDC 失败原因
- [x] Limitations：样本量、块长比、AI 标签与第一批复核接受率（102/104）、抽查一致率（39/40）、UAF 未报、新参数下未测质量、单模型单语料、KARA 缺席
- [x] 每个主结果数字可追溯到 `reports/paper_summary_003.json`；三条异议裁决可追溯到 `reports/label_adjudication_001.json`，模型复核与人工抽查记录继续保留

## 页数

- [x] 含参考文献 = 6 页（IEEE 双栏；2026-09-20 按 003 口径本地 Tectonic 编译 6 页、0 条 Overfull、无未解析引用）
- [x] 三表两图全部被引用；表 2 跨双栏，其余单栏（原表 4 退回补充材料）
