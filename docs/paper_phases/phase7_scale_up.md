# 阶段 7：第三批扩样（成本与检索质量各扩五倍）

2026-09-11 定。原目标：主组从 44 篇扩到约 200 篇，检索质量在其中已完成出题与复核的文章上报告。2026-09-13 用户决定停止扩大采集，保留严格筛选后的实际结果及缺口；这改变了样本量验收口径，但不取消人工抽查、冻结检查、论文追溯和入库要求。所有历史运行与报告不动；新产物用新编号；只有完成 Issue 收尾后，论文数字才改从 `reports/paper_summary_002.json` 读取。详见决策 D044--D047。

## 时间与截止规则

- 截止投稿前两周开始。第 9 天为标签截止：到时哪些文章的问题已冻结并通过复核，检索质量就在哪些文章上报；其余文章只进成本表。这条规则写进论文 Setup，不是失败，是口径。
- 成本线（采集、分块）不依赖标签，必须完成。
- 分工：一人跑采集与分块检索；一人盯问题起草与 AI 复核；一人做人工抽查与 A、B 两项（阶段 6）。

## 步骤与命令

所有命令在仓库根目录、有 `runs/`、`.cache/`、`data/raw/` 的本地机器上执行。

### 1. 采集（机器 1 到 2 天，串行限速请求）

计划文件已写好：`configs/revision_supplement_acquisition_006.json`。135 个新主题组，中英各一篇候选文章，按幅度每语言每档 20 篇配额，目标 160 篇；排除已用的 49 个主题组和已知文档 id；自动污染过滤（回滚标记、长度越界、公式节点数变化、后续被回滚）全部记入 `failures.json`。

运行前先把阶段 6A 生成的 `reports/paper_benchmark_ids_001.json` 里所有 `document_id` 补进计划的 `excluded_document_ids`（计划里现在只有配置中能查到的 36 个）。

```bash
uv run --locked python scripts/supplement_sources.py --plan configs/revision_supplement_acquisition_006.json
# 产物：runs/revision_supplement_sources_006/{cases.json, selected_ids.json, failures.json, manifest.json}
```

不足 160 篇时不加主题、不放宽门槛，按计划的 on_shortfall 报告缺口。

### 2. 冻结来源（半天）

照 `configs/revision_supplement_curation_001.json` 写 `revision_supplement_curation_002.json`：`source_runs` 指向第 1 步目录，`cases` 列入选案例，`excluded_cases` 列自动过滤淘汰的案例与原因，`output_directory` 为 `runs/revision_supplement_sources_curated_002`。

```bash
uv run --locked python scripts/supplement_delivery.py --plan configs/revision_supplement_curation_002.json --curate
```

### 3. 出题与复核（人 + 模型，3 到 6 天，与第 4 步并行）

流程与第二批相同（`configs/revision_supplement_ai_001.json`），每次最多 24 篇：

1. 起草：让模型代理按 `scripts/supplement_review.py` 的 spec 格式为每篇写两道题。每题含 `query_text`、`question_zh`、`answer_state`（stable/changed/introduced/removed）、`direct_edit_related`、`change_explanation_zh`，以及 `labels.old/new` 的 `answerable`、`evidence_quotes`（原文逐字引文，程序绑定坐标）、`answer_draft`、`answer_zh`；无答案的要有 `absence_reason` 与全文检索记录。
2. 冻结：
   ```bash
   uv run --locked python scripts/supplement_review.py --sources runs/revision_supplement_sources_curated_002 \
     --specs data/raw/revision_supplement_006/specs/*.json --output runs/revision_supplement_questions_002
   ```
   引文找不到、可答性与引文不一致、答案状态与两版可答性矛盾都会被拒绝，回去改 spec。
3. 复核：由另一个模型实例按 `revision_supplement_ai_001.json` 的七个维度逐题逐版复核，输出 reviews JSON；照 `revision_supplement_delivery_001.json` 写 `revision_supplement_delivery_002.json` 并运行
   ```bash
   uv run --locked python scripts/supplement_delivery.py --plan configs/revision_supplement_delivery_002.json
   ```
   来源判断不一致或复核不接受的文章自动落入 `source_uncertain_diagnostic` 队列，不进主组。

### 4. 分块与检索（机器半天到一天）

照 `configs/supplement_experiment_001.json` 写 `supplement_experiment_002.json`：改 `source_delivery_plan`、`prior_exclusion_plan`（指向 006 采集计划）、`workflow_path`/`workflow_sha256`（第 3 步产物）、四个输出前缀改为 `_002`，`method_settings` 与 `calibration_run` 保持不变（不重新校准）。

```bash
uv run --locked python scripts/supplement_experiment.py --plan configs/supplement_experiment_002.json
uv run --locked python scripts/supplement_results.py --plan configs/supplement_experiment_002.json --output runs/supplement_experiment_results_002
```

若到第 9 天仍有文章没有冻结问题，用只测成本的路径：把这些文章单独做一个来源目录，直接跑
```bash
uv run --locked python scripts/comparison_run.py --sources <该来源目录> --calibration runs/length_calibration_001 --output runs/supplement_comparison_002_cost_only
```
（`--questions` 省略即为成本专用运行。）

### 5. 汇总（半小时）

`scripts/paper_summary.py` 现在接受任意数量批次，`--batch NAME=CHUNK_DIR,RETRIEVAL_DIR|none,ROLE`，`none` 表示成本专用批次（找回率记 NA）。

```bash
uv run --locked python scripts/paper_summary.py \
  --comparison runs/comparison_002 --retrieval runs/dense_retrieval_002 \
  --supplement-primary-comparison runs/supplement_comparison_001_primary_ai_consistent \
  --supplement-primary-retrieval runs/supplement_retrieval_001_primary_ai_consistent \
  --supplement-diagnostic-comparison runs/supplement_comparison_001_source_uncertain_diagnostic \
  --supplement-diagnostic-retrieval runs/supplement_retrieval_001_source_uncertain_diagnostic \
  --batch batch3_primary=runs/supplement_comparison_002_primary_ai_consistent,runs/supplement_retrieval_002_primary_ai_consistent,primary \
  --batch batch3_diagnostic=runs/supplement_comparison_002_source_uncertain_diagnostic,runs/supplement_retrieval_002_source_uncertain_diagnostic,diagnostic \
  --batch batch3_cost_only=runs/supplement_comparison_002_cost_only,none,primary \
  --output runs/paper_summary_002
cp runs/paper_summary_002/summary.json reports/paper_summary_002.json
```

然后冻结检查加入新目录：
```bash
uv run --locked python scripts/paper_freeze_check.py --output runs/paper_freeze_check_002.json \
  --extra batch3_inputs=runs/supplement_experiment_inputs_002 \
  --extra batch3_primary_chunking=runs/supplement_comparison_002_primary_ai_consistent \
  --extra batch3_primary_retrieval=runs/supplement_retrieval_002_primary_ai_consistent
```

### 6. 人工抽查（半天）

```bash
uv run --locked python scripts/label_spot_check.py sample --inputs runs/supplement_experiment_inputs_002 \
  --per-language 20 --seed 20260925 --output runs/label_spot_check_002
# 填 judgment 后
uv run --locked python scripts/label_spot_check.py summarise --items runs/label_spot_check_002/items.json --output reports/label_spot_check_002
```

### 7. 图表与论文（1 到 2 天，由我做）

```bash
uv run --locked --extra paper python scripts/paper_figures.py --summary reports/paper_summary_002.json --png
```

论文改动清单：摘要篇数与三法区间；Setup 样本流改三批、总篇数、各语言各幅度分布、第三批自动过滤说明、"质量在其中 M 篇上测"；Results 表 1 到表 3 与图 1 换数，漏检归因重写，分档段给区间；Limitations 样本量、抽查条数与一致率、块长比；Reproducibility 汇总编号与目录数；决策日志 D048；检查表重核；压回 6 页。

## 完成标准

- `reports/paper_summary_002.json` 入库；按 2026-09-13 的范围变更保留实际主组 120 篇、共同成功 116 篇及原计划缺口，不再扩采，也不写成达到原来的 150 篇门槛；检索质量篇数写明。
- `reports/label_spot_check_002.md` 入库。
- 冻结检查 002 通过。
- 论文重新编译 6 页，所有数字可追溯到 002。

当前逐项状态见 `reports/issue_11_completion_audit_001.md`。人工抽查 002 已完成（39/40 同意），论文已切换到 120 篇主组、116 篇共同成功的 `paper_summary_002` 口径。

## 常见坑

- 不要重新校准块长；参数与前两批相同，否则三批不可合并。
- 第三批没有逐篇人工看 wikitext，论文必须写明是自动过滤；不要写成"人工筛选"。
- 采集时 zh 标题若指向消歧义页或极短文章，会记为失败，不要手工换成别的页面；缺口按计划报告。
