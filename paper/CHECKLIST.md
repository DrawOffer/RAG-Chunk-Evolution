# 写作检查表

每写完一节勾一次。来源：`docs/paper_plan.md` 3.1、3.2、3.4。

## 禁用表述（一处不留）

- [ ] "更新放大率 / update amplification factor" 作为本文结果指标（正式 UAF 为 NA；只说 recompute fraction）
- [ ] "质量不下降 / no quality loss / non-inferior"（只说 "no systematic quality loss observed"）
- [ ] 不加条件的 "CDC 不如 recursive"（须限定英文主组，中文标注块长比 1.232）
- [ ] "首次系统研究 / first systematic study"
- [ ] "显著 / significant"（区间只描述不确定性）

## 主张与证据

| 主张 | 证据来源 | 强度 | 已核 |
| --- | --- | --- | --- |
| recursive < CDC < fixed 重算比例，两批方向一致 | paper_summary table1 / table2 | 强 | [ ] |
| 小改动可牵连大量输入 | calibrated_coverage 受控编辑；图 2 | 强 | [ ] |
| 三方法找回率接近，漏检可逐条归因 | paper_summary table1；漏检诊断 | 中 | [ ] |
| 测量可靠 | core_metric_contracts_001 | 强 | [ ] |
| CDC 在文本上不占优 | table2 英文；中文标块长偏差 | 中 | [ ] |
| 按幅度分层 | by_size_band，仅描述 | 弱 | [ ] |
| 编辑量与重算量关系 | 图 1（atom edit fraction） | 中 | [ ] |

## 每节必含

- [ ] Intro：开场例子、三个 RQ、三条贡献
- [ ] Metrics：复用定义、重算比例公式、atom edit fraction 非正式 ER 声明、无编辑对照
- [ ] Setup：语言 × 幅度小表、三方法参数、BGE-M3、2048 预算、按文档自助
- [ ] Results：表 1、表 2、图 1、分层"仅描述"、中文天花板效应
- [ ] Mechanisms：图 2、CDC 失败原因
- [ ] Limitations：样本量、块长偏差、AI 标签与抽查一致率、UAF 未报、单模型单语料、KARA 缺席
- [ ] 每个数字可追溯到 `reports/paper_summary_001.json` 字段或阶段 3 报告

## 页数

- [ ] 含参考文献 ≤ 6 页（IEEE 双栏）
- [ ] 两表两图全部被引用，单栏宽度
