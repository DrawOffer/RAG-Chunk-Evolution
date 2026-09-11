# 阶段 0：冻结与盘点

## 作用

把"论文用哪些数据、什么口径、投哪里"一次定死。后面五个阶段都以此为准，不再回头改。这一阶段不产生任何新实验数字。

## 为什么需要

现在两批实验的报告口径不一致（comparison_001 报"预计少重算"，supplement 报"重算比例"），投稿会议未定，页数规则未定。这三件事不先定，阶段 1 的脚本会返工，阶段 4 的篇幅分配会推倒重来。

## 输入

- `docs/paper_plan.md` 第 3 节（论点、证据对照表、禁用词）和第 5 节（六页结构）
- `reports/comparison_001.md/json`、`reports/supplement_experiment_001.md/json`
- `manifests/comparison_001.json`、`manifests/supplement_experiment_001.json`（列出本地 runs 目录及其 manifest hash）

## 具体步骤

### 步骤 1：定会议与页数规则（半天）

1. 选定目标会议，记录：正文页数上限、参考文献是否计页、附录是否允许、双栏模板名、截止日期。
2. 若参考文献计页，启用 `paper_plan.md` 第 5 节的降级方案：Related Work 压到半栏，机制节删去一段。
3. 把以上写入本阶段冻结记录（见产出）。

### 步骤 2：冻结论文使用的产物（半天）

论文只用以下运行目录，其它历史运行一律不进论文：

| 用途 | 本地目录 | manifest hash 来源 |
| --- | --- | --- |
| 26 篇分块与重算量 | `runs/comparison_002` | `manifests/comparison_001.json` → run_manifests |
| 26 篇检索 | `runs/dense_retrieval_002` | 同上 |
| 402 例受控编辑（冻结参数重跑） | `runs/calibrated_coverage_001` | 同上 |
| 24 篇输入（含问题与 AI 标签） | `runs/supplement_experiment_inputs_001` | `manifests/supplement_experiment_001.json` |
| 24 篇分块 | `runs/supplement_comparison_001_primary_ai_consistent`、`..._source_uncertain_diagnostic` | 同上 |
| 24 篇检索 | `runs/supplement_retrieval_001_primary_ai_consistent`、`..._source_uncertain_diagnostic` | 同上 |
| 长度校准 | `runs/length_calibration_001` | 两个 manifest 都引用 |

操作：在装有这些目录的机器上，对每个目录执行 `revision_coverage.verify_run`（各脚本开头都调用它），确认 manifest hash 与仓库 manifests 里记录的一致。把核对结果写入冻结记录。

**注意**：这些目录只在本地，仓库里的 `reports/comparison_001.json` 没有逐篇数据。阶段 1 必须在有 `runs/` 的机器上跑。

### 步骤 3：定统一口径（1 小时）

写进冻结记录，阶段 1 照此实现：

- 主指标叫**重算比例**（recompute fraction）= `miss_input_tokens_estimated / full_new_input_tokens_estimated`，等于 `1 − saved_input_fraction`。两批的 workload 字段名相同，直接换算。
- 汇总方式：每篇一个值，按语言宏平均；token 加权值另列不进正文。
- 编辑量横轴用 `atom_edit_fraction`（`scripts/revision_coverage.py` 已实现，按词/汉字 diff），论文里称 character-level edit fraction 或 atom edit fraction，明确标 `is_formal_ER: False`。
- 质量指标叫 **AI-reviewed evidence recall@2048**，每篇先对问题和版本平均再按语言宏平均，无答案版本记 NA 不进分母。
- CDC 失败的 2 篇：同时给"三方法共同成功子集"和"全集，CDC 该篇记 NA"两种口径，正文用共同子集，全集进附录。
- 疑点组 6 篇不进主表，只进附录。

### 步骤 4：建论文骨架（半天）

```
paper/
  main.tex          # 会议模板，九节标题与每节篇幅注释
  refs.bib          # 从 references.bib 复制，后续按需增补 Caspari、Shaukat、Steadlith
  figures/          # 阶段 2 产出
  tables/           # 阶段 2 产出
  appendix.tex
```

每节标题下用注释写篇幅上限和"本节引用的 paper_summary 字段"，写作时对照。

### 步骤 5：固定写作检查表（1 小时）

把 `paper_plan.md` 3.2 证据对照表和 3.1 的三条禁用表述复制到 `paper/CHECKLIST.md`，阶段 4 每写完一节勾一次。

## 产出

- `docs/paper_phases/phase0_freeze_record.md`：会议与页数规则、冻结目录清单与 hash 核对结果、口径定义。
- `paper/` 骨架与 `paper/CHECKLIST.md`。

## 完成标准

- 会议、页数、参考文献计页规则三项都有明确答案。
- 七个运行目录全部 hash 核对通过并记录。
- 口径定义五条写入冻结记录。
- `main.tex` 能空编译通过。

## 常见坑

- 不要为了"补齐"把 comparison_001 早期被来源污染退出的初跑重新拉进来；D032 已记录该运行退出解释。
- 不要在这一阶段重新校准块长或调参；参数已冻结，改了就得全部重跑。
- 参考文献是否计页会改变全篇结构，务必第一天确认。
