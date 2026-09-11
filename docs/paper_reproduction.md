# 论文复现说明

对应 `paper/main.tex`。仓库公开的内容足以从冻结的汇总文件重建论文里的每一张表和图 1；图 2 与汇总文件本身需要本地 `runs/` 目录（不入库）。

## 公开仓库里有什么、没有什么

有：`scripts/paper_summary.py`、`scripts/paper_figures.py`、`scripts/paper_freeze_check.py`、`scripts/label_spot_check.py`、全部配置与 manifest、`reports/paper_summary_001.json`（逐篇明细、配对区间、分层、疑点组）、`reports/basic_validation_001.json`（参数网格）、`paper/figures_data.json`（每个绘图数值）。

没有：文章全文、PDF、模型权重、`runs/` 批量产物。文章由 revision id 与内容哈希标识，可按 `docs/` 各实验条件文档重新获取。

## 只凭仓库能做的（干净环境）

```bash
uv sync --locked --extra paper
uv run --locked --extra paper python -m pytest tests/test_paper_summary.py tests/test_paper_figures.py tests/test_label_spot_check.py -q
uv run --locked --extra paper python scripts/paper_figures.py --output /tmp/paper_rebuild
diff <(sed 's/[[:space:]]*$//' /tmp/paper_rebuild/tables/tab1_main.tex) <(sed 's/[[:space:]]*$//' paper/tables/tab1_main.tex)
cmp /tmp/paper_rebuild/figures/fig1_edit_vs_recompute.pdf paper/figures/fig1_edit_vs_recompute.pdf
```

预期：表 1 到表 4 与三张补充表逐字节一致；图 1 逐字节一致（PDF 元数据已固定）；图 2 被跳过并在 `figures_data.json` 里记为 `skipped_no_coverage_run`。

## 需要本地 `runs/` 的部分

```bash
# 0. 冻结检查：九个运行目录的 manifest 哈希与 docs/paper_phases/phase0_freeze_record.md 一致
uv run --locked python scripts/paper_freeze_check.py --output runs/paper_freeze_check_001.json
# 1. 汇总（输出目录必须不存在；任何输入哈希不符即拒绝）
uv run --locked python scripts/paper_summary.py \
  --comparison runs/comparison_002 --retrieval runs/dense_retrieval_002 \
  --supplement-primary-comparison runs/supplement_comparison_001_primary_ai_consistent \
  --supplement-primary-retrieval runs/supplement_retrieval_001_primary_ai_consistent \
  --supplement-diagnostic-comparison runs/supplement_comparison_001_source_uncertain_diagnostic \
  --supplement-diagnostic-retrieval runs/supplement_retrieval_001_source_uncertain_diagnostic \
  --output runs/paper_summary_001
# 2. 图 2 需要 runs/calibrated_coverage_001/coverage.json（402 例受控编辑，冻结参数重跑）
uv run --locked --extra paper python scripts/paper_figures.py --png
# 3. 标签抽查
uv run --locked python scripts/label_spot_check.py sample --seed 20260911 --output runs/label_spot_check_001
uv run --locked python scripts/label_spot_check.py summarise
```

## 论文数字对应的字段

| 论文位置 | 来源 |
| --- | --- |
| 表 1 | `paper_summary_001.json` → `primary.table1_common` |
| 表 2 前两列 | `primary.table2_paired`（seed 20260911，2000 次） |
| 表 2 网格范围列 | `basic_validation_001.json` → `groups[].ranges[condition_filter=aggregate_length_pass]` |
| 表 3 | `primary.by_size_band` |
| 表 4 | `primary.table1_full` 与 `diagnostic.table_common` |
| 图 1 | `per_document`（role=primary，common_success） |
| 图 2 | `paper/figures_data.json` → `figure2.points` |
| 字面存在比例 | `reports/basic_experiments_001.md` §5 |
| 漏检归因 | `reports/supplement_experiment_001.md` |
| Intro 开场例子 | `per_document` 中 `enwiki-3397` |

编译：`paper/` 目录下 `tectonic main.tex` 或 `pdflatex` + `bibtex`，需要 IEEEtran 类。
