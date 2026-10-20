# 论文复现说明

对应 `paper/main.tex`。正文基于用户提供的修订 PDF，见[2026-09-19 同步记录](paper_reference_sync.md)；随后按作者补充说明更新标注流程并清理投稿残留，见[决策日志 D053](decision_log.md)。仓库中的冻结汇总可重建生成表格与中英文分组柱状图（正文图 1、图 2），并保留逐篇散点图导出；受控编辑图（正文图 3）与汇总文件本身需要本地 `runs/` 目录（不入库）。外部检查的三个均值自 2026-10-19 审稿修订起直接写在正文（原单行表 4 已删除）。审稿修订新增的敏感性分析见下文“审稿修订分析”。

## 公开仓库里有什么、没有什么

有：`scripts/paper_summary.py`、`scripts/paper_figures.py`、`scripts/paper_freeze_check.py`、`scripts/label_spot_check.py`、全部配置与 manifest、`reports/paper_summary_002.json`（逐篇明细、配对区间、分层、疑点组）、`reports/basic_validation_001.json`（参数网格）、`reports/review_sensitivity_001.json`（审稿修订的全量成本网格汇总，2026-10-19）、`paper/figures_data.json`（每个绘图数值）。

没有：文章全文、PDF、模型权重、`runs/` 批量产物。文章由 revision id 与内容哈希标识，可按 `docs/` 各实验条件文档重新获取。

## 只凭仓库能做的（干净环境）

```bash
uv sync --locked --extra paper
uv run --locked --extra paper python -m pytest tests/test_paper_summary.py tests/test_paper_figures.py tests/test_label_spot_check.py -q
uv run --locked --extra paper python scripts/paper_figures.py \
  --summary reports/paper_summary_002.json --output /tmp/paper_rebuild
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
# 1. 汇总（输出目录必须不存在；任何输入哈希不符即拒绝）
uv run --locked python scripts/paper_summary.py \
  --comparison runs/comparison_002 --retrieval runs/dense_retrieval_002 \
  --supplement-primary-comparison runs/supplement_comparison_001_primary_ai_consistent \
  --supplement-primary-retrieval runs/supplement_retrieval_001_primary_ai_consistent \
  --supplement-diagnostic-comparison runs/supplement_comparison_001_source_uncertain_diagnostic \
  --supplement-diagnostic-retrieval runs/supplement_retrieval_001_source_uncertain_diagnostic \
  --batch batch3_primary=runs/supplement_comparison_005_primary_ai_consistent,runs/supplement_retrieval_005_primary_ai_consistent,primary \
  --batch batch3_diagnostic=runs/supplement_comparison_005_source_uncertain_diagnostic,runs/supplement_retrieval_005_source_uncertain_diagnostic,diagnostic \
  --output runs/paper_summary_002_replay
cmp runs/paper_summary_002_replay/summary.json reports/paper_summary_002.json
# 2. 正文图 3 需要 runs/calibrated_coverage_001/coverage.json（402 例受控编辑，冻结参数重跑）
uv run --locked --extra paper python scripts/paper_figures.py --summary reports/paper_summary_002.json --png
# 3. 标签抽查
uv run --locked python scripts/label_spot_check.py sample \
  --inputs runs/supplement_experiment_inputs_005 --per-language 20 --seed 20260925 \
  --output runs/label_spot_check_002_replay
# 人工 judgment 不能由复现脚本生成；已完成汇总见 reports/label_spot_check_002.md/json。
```

## 论文数字对应的字段

正式正文使用研究名称，不直接引用内部汇总编号、运行名或本地路径。下表保留正文结果与内部文件、字段的对应关系；清理正文中的文件代号不重命名或覆盖冻结产物。论文可复现性段落中的“主实验结果”对应 `reports/paper_summary_002.json`，“外部分析”对应 `reports/arxivedits_cost_check_001.md`。

| 论文位置 | 来源 |
| --- | --- |
| 表 1 | `paper_summary_002.json` → `primary.table1_common` |
| 表 2 前两列 | `primary.table2_paired`（seed 20260911，2000 次） |
| 表 2 末列（2026-10-20 起为全量网格 1.15 门槛下的范围，D058） | `reports/review_sensitivity_001.json` → `groups[cohort=primary].gates[gate=1.15].{recursive_minus_fixed,cdc_minus_fixed,cdc_minus_recursive}_range_pp`；早期开发网格范围（`basic_validation_001.json` → `groups[].ranges[condition_filter=aggregate_length_pass]`）只记录在 `figures_data.json` 的 `development_grid_ranges_pp` |
| 第五节 The content-aware ranking is parameter-dependent、摘要、限制与结论的网格表述 | `reports/review_sensitivity_001.json` → `cited_values` 与 `groups[cohort=primary].by_target`（逐项来源键见该报告第 9 节；该节“使用位置”列写于 D057 收窄正文之前） |
| 第五节 RQ3 的重叠句、限制段与 S14 重叠检索表、回复信 1d | `reports/review_overlap_002.json` → `conditions[fixed_overlap_32|64].versus_frozen_fixed` 与 `paired_within_condition`（M4 检索，计划 `configs/review_sensitivity_002.json`） |
| S14 的 overlap 64 成本表（网格） | `reports/review_sensitivity_001.json` → `overlap[cohort=primary]` 与 `cited_values` |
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

### 审稿修订稿：干净版与标色版（D057）

两份 PDF 由同一个 `main.tex` 生成，使用 `paper/` 下作者提供的 `IEEEtran.cls`（V1.8b，D060）。正文与 `scripts/paper_figures.py` 生成的表 1、表 2 用 `\rev{}` 标出相对投稿版新增或改写的文字；默认 `\revmarked=0` 时 `\rev{}` 原样输出参数，构建时预先定义 `\revmarked=1` 则把这些文字显示为蓝色。删除的文字不显示，由回复信列出。构建产物只写到 `/tmp`。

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

两次构建都须为 6 页、日志中 0 条 Overfull、无未解析引用或文献。

## 审稿修订分析（2026-10-19）

`reports/review_response_001.md/json` 由下列命令生成，只读冻结汇总，不调用模型、不重跑分块或检索、不改标签。CDC 失败插补、逐篇块长子集和标签影响范围只需仓库文件；网格门槛与递归规则统计需要 Actions artifact `10268978420`（`basic-experiments-measurements`，保存至 2026-12-10），脚本会核对其 summary hash 与 `reports/basic_experiments_001.json` 的记录一致，并核对 tokenizer hash。

```bash
uv run --locked python scripts/review_response_analysis.py --output /tmp/review_response_repo_only
# 带网格与原文快照（先把 artifact 解压到新目录，例如 /tmp/rce_extract）：
uv run --locked python scripts/review_response_analysis.py \
  --grid-summary /tmp/rce_extract/basic_lengths_001/summary.json \
  --sources /tmp/rce_extract/basic_sources_001 \
  --tokenizer /tmp/rce_extract/assets/.cache/tokenizers/bge-m3.json \
  --output /tmp/review_response_replay
diff <(sed 1d /tmp/review_response_replay.md) <(sed 1d reports/review_response_001.md)
```

`--tokenizer` 来自同一 artifact 内 `basic_sources_001/assets.tar.gz`。脚本拒绝覆盖已有报告；“排除失败”规则必须逐位重现冻结表 2 的中文配对区间，否则报错。

### 重叠检索报告（D058）

`reports/review_overlap_002.md/json` 由下列命令生成，只读 M4 回传的检索目录经 `summarize` 得到的汇总、开发机准备的分块目录和冻结 `paper_summary_002`；不调用模型、不重新分块、不改标签，拒绝覆盖已有报告。M4 侧命令见 `docs/review_retrieval_m4.md`。

```bash
uv run --locked python scripts/review_sensitivity.py summarize --plan configs/review_sensitivity_002.json \
  --chunks runs/review_sensitivity_chunks_002 --retrieval runs/review_sensitivity_retrieval_002 \
  --output runs/review_sensitivity_retrieval_002_summary.json
uv run --locked python scripts/review_overlap_report.py --output /tmp/review_overlap_replay
cmp /tmp/review_overlap_replay.json reports/review_overlap_002.json
```

### 全量成本网格与报告（D055）

`reports/review_sensitivity_001.md/json` 只读 `runs/review_sensitivity_grid_001`（不入库）及计划 `configs/review_sensitivity_001.json`。渲染脚本核对计划与 summary 的 hash 是否等于运行 manifest 的记录，逐行文件存在时重算 hash 并复核失败清单；不调用模型、不跑检索、不读标签，拒绝覆盖已有报告。

```bash
# 报告重放（需要本地网格运行目录）
uv run --locked python scripts/review_sensitivity_report.py --output /tmp/review_sensitivity_replay
cmp /tmp/review_sensitivity_replay.json reports/review_sensitivity_001.json
cmp /tmp/review_sensitivity_replay.md reports/review_sensitivity_001.md
# 网格本身（需要计划列出的五个冻结分块运行和固定 tokenizer；输出目录必须不存在；本次未复跑）
uv run --locked python scripts/review_sensitivity.py grid --output runs/review_sensitivity_grid_001_replay
cmp runs/review_sensitivity_grid_001_replay/summary.json runs/review_sensitivity_grid_001/summary.json
```

2026-10-19 报告重放与正式报告逐字节一致。网格运行时 `scripts/review_sensitivity.py` 的 sha256 为 manifest 记录的 `8bb736e3…`；此后该脚本已被修改（报告生成时为 `871fa15c…`），网格复跑结果只有在网格路径未变时才应与原 summary 一致。表 2 改标题后用 `scripts/paper_figures.py` 重新生成：除 `tab2_paired.tex` 的标题与末列表头外，其余表格、图和 `figures_data.json` 逐字节不变。D057 按投稿原文收窄表 1、表 2 标题并加入 `\rev{}` 标记后再次重新生成：只有 `tab1_main.tex` 与 `tab2_paired.tex` 变化，图和 `figures_data.json` 逐字节不变。2026-10-20（D058）：表 2 末列改为全量网格范围并由 `scripts/paper_figures.py --review-grid` 生成；图 1、图 2 的高度由 2.9 英寸改为 2.4 英寸（`figure_band_means`），数值与图例不变。2026-10-20（D060）：图 1、图 2 再压到 2.0 英寸、图 3（`figure2`）由 1.9 英寸压到 1.6 英寸，标题与图例的绝对位置不变；重新生成后表格与 `figures_data.json` 逐字节不变。D057 另核对：用当前代码中断的网格复跑 `runs/review_sensitivity_grid_002`（22 篇、402 个逐行文件）与 `runs/review_sensitivity_grid_001/rows` 的同名文件逐字节一致；完整复跑未做。
