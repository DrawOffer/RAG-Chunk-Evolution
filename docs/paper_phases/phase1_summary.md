# 阶段 1：数据整合

## 作用

产出论文所有数字的唯一来源 `reports/paper_summary_001.json`。表 1、表 2、图 1、补充材料分层表都从它读取，不再从两份旧报告手抄。

## 为什么需要

两批实验各自有汇总，但口径不同、没有合并，且 26 篇那批的逐篇数据只在本地 `runs/`。没有这一步，论文里 50 篇的均值和区间没法给，图 1 也没有数据。

## 输入

全部在阶段 0 冻结的本地目录里：

| 文件 | 内容 | 关键字段 |
| --- | --- | --- |
| `runs/comparison_002/summary.json` | 26 篇 × 3 方法逐行 | `rows[]`: document_id, language, size_band, method, status, `workload.saved_input_fraction`, `workload.miss_input_tokens_estimated`, `workload.full_new_input_tokens_estimated`, `workload.new_chunk_tokens.p50` |
| `runs/comparison_002/cases.json` | 26 篇原文 | old_text, new_text（用于算 atom_edit_fraction） |
| `runs/dense_retrieval_002/results.json` | 26 篇检索逐条 | `rows[]`: document_id, method, pool, evidence_recall, answerable, status；`pool_document_ids.common_success` |
| `runs/supplement_comparison_001_primary_ai_consistent/summary.json` | 18 篇 × 3 方法 | 同 comparison rows 结构 |
| `runs/supplement_comparison_001_primary_ai_consistent/cases.json` | 18 篇原文与 atom_edit_fraction | 已带 `atom_edit_fraction`、`size_band` |
| `runs/supplement_retrieval_001_primary_ai_consistent/results.json` | 18 篇检索 | 同 dense_retrieval 结构 |
| `runs/supplement_comparison_001_source_uncertain_diagnostic/...`、`runs/supplement_retrieval_001_source_uncertain_diagnostic/...` | 疑点组 6 篇 | 只进补充材料 |

可复用的现成函数：

- `scripts/supplement_results.py`：`document_scores`（逐篇质量宏平均，NA 不当 0）、`interval`（按文档自助，少于 3 篇不给区间）、`method_table`（按语言/幅度出方法表）
- `scripts/comparison_delivery.py`：`paired_interval`（2000 次、seed 20260908）
- `scripts/revision_coverage.py`：算 `atom_edit_fraction` 的函数（第 20–37 行）
- `scripts/dataset_pilot.py`：`read_json`、`write_json`、`digest`
- `scripts/revision_coverage.py`：`verify_run`

## 具体步骤

### 步骤 1：写 `scripts/paper_summary.py`（1–2 天）

命令行：

```
uv run --locked python scripts/paper_summary.py \
  --comparison runs/comparison_002 --retrieval runs/dense_retrieval_002 \
  --supplement-primary-comparison runs/supplement_comparison_001_primary_ai_consistent \
  --supplement-primary-retrieval runs/supplement_retrieval_001_primary_ai_consistent \
  --supplement-diagnostic-comparison runs/supplement_comparison_001_source_uncertain_diagnostic \
  --supplement-diagnostic-retrieval runs/supplement_retrieval_001_source_uncertain_diagnostic \
  --output runs/paper_summary_001
```

脚本逻辑，按顺序：

1. 对每个输入目录调 `verify_run`，任一失败即退出。
2. 读两批 `summary.json` 的 rows，给每行加 `batch`（"comparison" / "supplement_primary" / "supplement_diagnostic"）和 `recompute_fraction = 1 − saved_input_fraction`（失败行为 None，`na_reason` 记录错误类型）。
3. 对 comparison 批的 26 篇，从 `cases.json` 读 old_text/new_text，调 `revision_coverage` 里的 atom 编辑量函数得到 `atom_edit_fraction`；supplement 批直接读 cases.json 已有值。两批的 size_band 分档规则相同（≤5% 小、≤20% 中、≤50% 大、>50% 特大），核对一致。
4. 读两批检索 `results.json`，用 `document_scores` 得到每篇每方法的 evidence recall；只取 `pool == "common_success"` 的行做正文，`pool == "full"` 的行做补充材料。
5. 生成**逐篇明细表** `per_document`：每篇每方法一行，字段 batch, document_id, title, language, size_band, atom_edit_fraction, method, status, recompute_fraction, chunk_p50, evidence_recall, common_success。这是图 1 的数据源。
6. 生成**表 1 数据** `table1`：合并两批主组（26 + 18 = 44 篇），按语言 × 方法给：篇数、共同成功篇数、平均重算比例、平均 evidence recall、中位块长、CDC 失败数。同时给"共同成功子集"与"全集含 NA"两版。
7. 生成**表 2 数据** `table2`：按语言，CDC − fixed、CDC − recursive 两个对照，重算比例与 evidence recall 两个指标，用 `paired_interval` 在共同成功子集上算，seed 固定为 20260911，2000 次。另外给 recursive − fixed 一组，正文可能用到。
8. 生成**分层描述表** `by_size_band`：语言 × 幅度 × 方法的平均重算比例与篇数，标 `descriptive_only: true`。
9. 生成**长度检查** `length_ratios`：合并后按语言的三方法中位块长 max/min。
10. 疑点组 6 篇单独一个 `diagnostic` 块，结构同 table1。
11. 写 `summary.json`、`per_document.csv`（方便画图）、`manifest.json`（输入 manifest hash、代码 hash、输出 hash，沿用其它脚本的写法）。输出目录必须不存在，禁止覆盖。

### 步骤 2：写测试（半天）

`tests/test_paper_summary.py`，用小型合成 fixture（3 篇 × 3 方法，含 1 篇 CDC 失败、1 个无答案标签）验证：

- recompute_fraction 与 saved_input_fraction 互补；失败行为 None 且 na_reason 非空。
- 共同成功子集排除了 CDC 失败篇；全集版该篇 CDC 为 NA 而 fixed/recursive 有值。
- 无答案标签不进 evidence recall 分母。
- 两次运行输出逐字节一致（除计时字段）。
- 对 supplement 主组，脚本算出的按语言重算比例与 `reports/supplement_experiment_001.json` 中 `cohorts.primary_ai_consistent.tables` 的 `macro_recompute_fraction`（pool = common）一致到小数点后 6 位。这是对齐旧报告的回归测试。

### 步骤 3：核对与写报告（半天）

1. 对比 comparison 批：脚本算出的按语言 `1 − recompute` 应等于 `reports/comparison_001.json` 里 `comparisons[].saved_fraction`。
2. 把 `runs/paper_summary_001/summary.json` 复制为 `reports/paper_summary_001.json`，写 `reports/paper_summary_001.md`：说明输入、口径、表 1/表 2/分层表的数字、与旧报告的核对结果、限制。
3. 在 `reports/README.md` 追加一行；`docs/decision_log.md` 加 D041 记录口径统一的决定。

## 产出

- `scripts/paper_summary.py`、`tests/test_paper_summary.py`
- `runs/paper_summary_001/`（本地）
- `reports/paper_summary_001.json/md`

## 完成标准

- 44 篇主组每篇每方法一行的明细表存在，字段齐全。
- 表 1、表 2、分层表、长度比全部由脚本生成，无手填。
- 两项回归核对（与 supplement 报告、与 comparison 报告）通过并写入报告。
- 两次运行逐字节一致。
- pytest 通过，专项 ruff 通过。

## 常见坑

- 两批的 `document_id` 命名空间不同（comparison 用 `zhwiki-64902`，supplement 用 `zhwiki-132197`），合并时按 (batch, document_id) 作键，不要只用 document_id。
- comparison 批的检索 `results.json` 有 `full` 和 `common_success` 两个 pool，同一篇同一方法会出现两次，按 pool 过滤后再算。
- 疑点组 6 篇的绝对分数与主组不可比（不同检索池），不要合并到 44 篇里。
- atom_edit_fraction 把移动计成增删，论文里必须说明它是代理量、不是正式 ER。
- 表 2 的 seed 不要复用旧的 20260908/20260909，新运行用新 seed 并记录。
