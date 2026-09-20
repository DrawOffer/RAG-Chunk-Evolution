# 论文复现说明

对应 `paper/main.tex`。正文主体以用户提供的修订 PDF 为准，见[2026-09-19 同步记录](paper_reference_sync.md)；随后按作者补充说明更新标注流程并清理投稿残留，见[决策日志 D053](decision_log.md)。标签 provenance 经[追溯检查 001](../reports/label_traceability_001.md)收紧为 `AI-reviewed, not human gold`，三条人工异议再按[裁决报告 001](../reports/label_adjudication_001.md)进入新版评分；这项定向裁决不升级其余标签的 provenance。仓库中的冻结汇总可重建生成表格与中英文分组柱状图（正文图 1、图 2），并保留逐篇散点图导出；受控编辑图（正文图 3）与汇总文件本身需要本地 `runs/` 目录（不入库）。正文表 4 的外部检查汇总直接保存在 `main.tex`。

## 公开仓库里有什么、没有什么

有：`scripts/label_adjudication_rescore.py`、`scripts/paper_summary.py`、`scripts/paper_figures.py`、`scripts/paper_freeze_check.py`、`scripts/label_spot_check.py`、全部配置与 manifest、`reports/paper_summary_003.json`（输入绑定、逐篇明细、配对区间、分层、疑点组）、`reports/basic_validation_001.json`（参数网格）、`paper/figures_data.json`（每个绘图数值）。

没有：文章全文、PDF、模型权重、`runs/` 批量产物。文章由 revision id 与内容哈希标识，可按 `docs/` 各实验条件文档重新获取。

## 只凭仓库能做的（干净环境）

```bash
uv sync --locked --extra paper
uv run --locked --extra paper python -m pytest tests/test_label_adjudication_rescore.py tests/test_paper_summary.py tests/test_paper_figures.py tests/test_label_spot_check.py -q
uv run --locked --extra paper python scripts/paper_figures.py \
  --summary reports/paper_summary_003.json --output /tmp/paper_rebuild
diff <(sed 's/[[:space:]]*$//' /tmp/paper_rebuild/tables/tab1_main.tex) <(sed 's/[[:space:]]*$//' paper/tables/tab1_main.tex)
cmp /tmp/paper_rebuild/figures/fig1_edit_vs_recompute_zh.pdf paper/figures/fig1_edit_vs_recompute_zh.pdf
cmp /tmp/paper_rebuild/figures/fig1_edit_vs_recompute_en.pdf paper/figures/fig1_edit_vs_recompute_en.pdf
cmp /tmp/paper_rebuild/figures/fig_edit_band_means_zh.pdf paper/figures/fig_edit_band_means_zh.pdf
cmp /tmp/paper_rebuild/figures/fig_edit_band_means_en.pdf paper/figures/fig_edit_band_means_en.pdf
```

预期：表 1 到表 4 与三张补充表逐字节一致；两张分组柱状图及两张保留的散点图逐字节一致（PDF 元数据已固定）；受控编辑图被跳过并在 `figures_data.json` 的历史键 `figure2` 下记为 `skipped_no_coverage_run`。正文图 1、图 2 的数值在 `edit_band_means` 下，直接取自冻结汇总的 `primary.by_size_band`，与表 3 一致；散点图仍使用历史键 `figure1` 保存全部逐篇数据。受控编辑图为正文图 3。

## 需要本地 `runs/` 的部分

```bash
# 0. 冻结检查：基础运行、第三批运行和外部检查的 manifest 均通过自检
uv run --locked python scripts/paper_freeze_check.py --output runs/paper_freeze_check_002_replay.json \
  --extra batch3_inputs=runs/supplement_experiment_inputs_005 \
  --extra batch3_primary_chunking=runs/supplement_comparison_005_primary_ai_consistent \
  --extra batch3_primary_retrieval=runs/supplement_retrieval_005_primary_ai_consistent \
  --extra batch3_diagnostic_chunking=runs/supplement_comparison_005_source_uncertain_diagnostic \
  --extra batch3_diagnostic_retrieval=runs/supplement_retrieval_005_source_uncertain_diagnostic \
  --extra arxivedits_cost=runs/arxivedits_cost_check_001
# 1. 三条异议裁决重放：只重算冻结 packed chunks 的证据覆盖，不重新编码或排序
uv run --locked python scripts/label_adjudication_rescore.py \
  --plan configs/label_adjudication_001.json --output-suffix _replay
cmp runs/supplement_retrieval_001_primary_adjudicated_001_replay/results.json \
  runs/supplement_retrieval_001_primary_adjudicated_001/results.json
cmp runs/supplement_retrieval_005_primary_adjudicated_001_replay/results.json \
  runs/supplement_retrieval_005_primary_adjudicated_001/results.json
# 2. 汇总（输出目录必须不存在；任何输入哈希不符即拒绝）
uv run --locked python scripts/paper_summary.py \
  --comparison runs/comparison_002 --retrieval runs/dense_retrieval_002 \
  --supplement-primary-comparison runs/supplement_comparison_001_primary_ai_consistent \
  --supplement-primary-retrieval runs/supplement_retrieval_001_primary_adjudicated_001 \
  --supplement-diagnostic-comparison runs/supplement_comparison_001_source_uncertain_diagnostic \
  --supplement-diagnostic-retrieval runs/supplement_retrieval_001_source_uncertain_diagnostic \
  --batch batch3_primary=runs/supplement_comparison_005_primary_ai_consistent,runs/supplement_retrieval_005_primary_adjudicated_001,primary \
  --batch batch3_diagnostic=runs/supplement_comparison_005_source_uncertain_diagnostic,runs/supplement_retrieval_005_source_uncertain_diagnostic,diagnostic \
  --output runs/paper_summary_003_replay
cmp runs/paper_summary_003_replay/summary.json reports/paper_summary_003.json
# 3. 正文图 3 需要 runs/calibrated_coverage_001/coverage.json（402 例受控编辑，冻结参数重跑）
uv run --locked --extra paper python scripts/paper_figures.py --summary reports/paper_summary_003.json --png
# 4. 标签抽查（历史抽样输入保持不变）
uv run --locked python scripts/label_spot_check.py sample \
  --inputs runs/supplement_experiment_inputs_005 --per-language 20 --seed 20260925 \
  --output runs/label_spot_check_002_replay
# 人工 judgment 不能由复现脚本生成；已完成汇总见 reports/label_spot_check_002.md/json。
```

## 论文数字对应的字段

正式正文使用研究名称，不直接引用内部汇总编号、运行名或本地路径。下表保留正文结果与内部文件、字段的对应关系；清理正文中的文件代号不重命名或覆盖冻结产物。论文可复现性段落中的“主实验结果”对应 `reports/paper_summary_002.json`，“外部分析”对应 `reports/arxivedits_cost_check_001.md`。

| 论文位置 | 来源 |
| --- | --- |
| 表 1 | `paper_summary_003.json` → `primary.table1_common` |
| 表 2 前两列 | `primary.table2_paired`（seed 20260911，2000 次） |
| 表 2 网格范围列 | `basic_validation_001.json` → `groups[].ranges[condition_filter=aggregate_length_pass]` |
| 表 3 | `primary.by_size_band` |
| 正文表 4 | `reports/arxivedits_cost_check_001.md` 的外部检查；数值存于 `main.tex` |
| 补充全量表 | `primary.table1_full` 与 `diagnostic.table_common` |
| 正文图 1、图 2 | `primary.by_size_band`，与表 3 相同的冻结分组均值，按语言分别绘制 |
| 保留的逐篇散点图 | `per_document`（role=primary，common_success），全部 348 个方法点 |
| 正文图 3 | `paper/figures_data.json` → `figure2.points`（保留历史键名） |
| 字面存在比例 | `reports/basic_experiments_001.md` §5 |
| 漏检归因 | `reports/supplement_experiment_001.md` |
| Intro 开场例子 | `per_document` 中 `enwiki-3397` |

编译：`paper/` 目录下 `tectonic main.tex` 或 `pdflatex` + `bibtex`，需要 IEEEtran 类。
