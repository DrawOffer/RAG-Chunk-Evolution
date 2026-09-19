# 阶段 2：图表制作

**状态（2026-09-11）**：`scripts/paper_figures.py` 已完成并生成表 1、表 2（含敏感性范围列）、三张补充表和图 1；4 项测试通过，两次运行逐字节一致。图 2 需要本地 `runs/calibrated_coverage_001/coverage.json`，在有该目录的机器上运行同一命令即可生成：

```
uv run --locked --extra paper python scripts/paper_figures.py --png
```

matplotlib 放在可选依赖 `paper` 里，普通 `uv sync --locked` 不安装。PNG 预览不入 Git，PDF 与 `paper/figures_data.json` 入 Git。

## 作用

把阶段 1 的数字变成论文里的两张表、两张图，全部单栏宽度，风格统一，每个数字可追溯到 JSON 字段。

## 为什么需要

六页短文只放得下两表两图，它们承担了 Results 与 Mechanisms 两节的全部证据。手工画图无法复现，审稿返修时改一个数字要全部重画。

## 输入

- `reports/paper_summary_001.json`（表 1、表 2、图 1）
- `runs/calibrated_coverage_001/coverage.json`（图 2；本地）。结构：`cases[]` 每例含 `operation`、`position`、`size_band`、`display_type`、`atom_edit_fraction`、`results[]`（每方法 status 与 `recompute_input_fraction`）。

## 具体步骤

### 步骤 1：写 `scripts/paper_figures.py`（1 天）

依赖：matplotlib（加入 `pyproject.toml` 的可选 extra `paper`，不进默认依赖）。输出目录 `paper/figures/`、`paper/tables/`。

**编辑量分组柱状图（当前正文图 1、图 2）**：分别输出 `fig_edit_band_means_zh.pdf` 和 `fig_edit_band_means_en.pdf`，每张独立图均为完整单栏宽、相同尺寸和纵轴。直接采用表 3 的冻结分组均值，横轴为 small、medium、large、extreme 四个编辑量区间，纵轴为平均重算比例（%，0–100）。每种语言 12 根柱，三种方法以固定颜色和组内位置区分，不堆叠；柱顶数值保留一位小数，每组下方标注样本数。中文 extreme 只有 2 篇，图注注明仅作描述性比较。原始逐篇散点图仍输出为 `fig1_edit_vs_recompute_zh.pdf` 和 `fig1_edit_vs_recompute_en.pdf`，全部 348 个方法点保留，不再插入正文。

**图 2 `fig2_position.pdf`**：来自 402 例中的受控编辑。横轴为编辑位置（按 `position` 字段的离散档，如文首/四分之一/中部/四分之三/文末；具体取值以 coverage.json 为准），纵轴为平均重算比例，三方法三条线，固定一种编辑幅度（建议用 1% 插入，与报告里的例子一致）。两个面板：中文三篇、英文三篇各自平均。图注写明这是受控编辑、6 篇来源、CDC 失败例不计入。

**表 1 `tab1_main.tex`**：行 = 语言 × 方法，列 = 篇数、平均重算比例、平均 evidence recall、中位块长。脚注写 CDC 失败数与共同子集口径。

**表 2 `tab2_paired.tex`**：行 = 语言 × 对照，列 = 重算比例差值 [95% 区间]、evidence recall 差值 [95% 区间]、参数敏感范围（来自 `reports/basic_validation_001.json` 的 `groups[].ranges`，取 `aggregate_length_pass` 条件的 CDC − fixed 与 CDC − recursive 范围；recursive − fixed 无现成范围则留空）。单位百分点。脚注写明区间与范围的区别。

脚本从 JSON 读数、格式化为 booktabs 表格，直接 `\input` 进 main.tex。

### 步骤 2：核对（半天）

- 表中每个数字与 `reports/paper_summary_001.md` 对得上。
- 图 1 的点数 = 共同成功篇数 × 3。
- 图 2 每条线的点数 = 位置档数；每档篇数在图注或补充材料表给出。
- 在模板里以单栏宽度插入，字号不小于正文脚注。

### 步骤 3：补充材料表（半天）

同脚本生成补充材料用：全集含 NA 版表 1、疑点组表、按幅度分层表、402 例完整分层表。

## 产出

- `scripts/paper_figures.py`
- `paper/figures/fig1_edit_vs_recompute.pdf`、`fig2_position.pdf`
- `paper/tables/tab1_main.tex`、`tab2_paired.tex`、补充材料表

## 完成标准

- 一条命令重新生成全部图表，输出确定（关闭随机与时间戳）。
- 每个图表在 main.tex 里被引用。
- 图注自带样本数与口径说明。

## 常见坑

- 图 1 若不用对数横轴，小改动会挤在左侧看不清。
- 图 2 不要把不同幅度的受控编辑混在一条线上；幅度固定，位置变化。
- 中文字体：图里避免中文文字，用 zh/en 标签。
- 表格里的百分比统一保留一位小数，区间用方括号。
