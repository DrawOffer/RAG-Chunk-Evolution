# 阶段 8：锚定打包（recursive 切分 + 内容锚定打包）

2026-09-12 定。目的：把论文已解释的机制（recursive 贪心打包让一处编辑后面的段落逐块重组，直到遇到装不下的段落才复位）变成一个修法，并在同一基准、同一冻结参数流程下报告它的成本与召回。论文由"度量 + 基准"变为"发现问题、解释机制、给出修法"。所有历史运行与报告不动，新产物用新编号。

## 方法

`scripts/anchored_chunking.py`。单元切分与 recursive 完全相同（段落 → 换行 → 句子 → 超长单元退化为定长窗口），只改最后的打包步：

- 单元装不下时强制切（与 recursive 相同）；
- 当前块已达 `min_tokens`，且该单元规范化文本（空白折叠、首尾去空）的 blake2b 哈希低 `mask_bits` 位为零时，在该单元后切（锚定）。

边界只取决于附近单元的内容，不取决于累计长度，所以一处编辑只移动它附近的边界。单元由标点和换行定义，与空白无关，中文长串不会像 Steadlith 那样失败。分块器只看当前文本和固定参数，不读旧版、不读标签。`mask_bits` 极大时退化为 recursive（测试保证）。

参数：`max_tokens`（对应 recursive 的 target）、`min_tokens`、`mask_bits`。校准只看块长，不看重用或检索分数。

## 预登记的成功标准（跑前写死，跑完不改）

1. 中文零失败。
2. 冻结参数下（校准通过的设置），anchored 的平均重算比例不差于 min(recursive, CDC)，以配对自助区间为准。
3. 冻结参数下召回与 recursive 的差距在 3 个百分点以内（沿用 RQ3 口径）。
4. 参数网格上，anchored 减 CDC 与 anchored 减 recursive 的范围明显窄于现有 CDC 减 recursive 的 −15 至 +15 点。
5. 字面存在份额（未命中输入中在旧文逐字存在的整块）明显高于 recursive 的 12%。

只满足 1、4、5 而 2 不成立时，论点写成"以 recursive 的边界质量取得 CDC 的局部性，并消除中文失败与参数翻转"；2 成立时再写"最省"。任一条不成立照样报告。

## 步骤与命令

本地机器，仓库根目录，需要 `runs/calibration_sources_002`、`runs/length_calibration_001`、三个冻结比较运行、`runs/basic_validation_001`（含 `restored_cases.json`）、`.cache/tokenizers/bge-m3.json`、BGE-M3 模型缓存。

### 1. 校准（十分钟）

```bash
uv run --locked python scripts/anchored_experiment.py calibrate --output runs/anchored_calibration_001
# 网格：max 304/352/400/448 × min 1/4、1/2 × mask_bits 2/3/4/5；四法文档平衡中位块长两两 ≤ 1.15 且零失败者中取最接近 320 的
```

`selection.status` 必须为 `passed`。不通过则不改门槛，写进决策日志并停止。

### 2. 成本（每个冻结比较运行几分钟）

```bash
for c in comparison_002 supplement_comparison_001_primary_ai_consistent supplement_comparison_001_source_uncertain_diagnostic; do
  uv run --locked python scripts/anchored_experiment.py cost --comparison runs/$c \
    --calibration runs/anchored_calibration_001 --output runs/anchored_cost_001_$c \
    --report reports/anchored_cost_001_$c.md
done
# 重放一次任一运行到 *_replay 目录，cmp summary.json 逐字节一致
```

输出目录镜像比较运行的布局（`cases.json`、`chunks/<case>--anchored.json`、`summary.json`、`manifest.json`），基线三法的行直接读自冻结运行不重跑；`summary.json` 的 `paired` 给每语言的四法均值、anchored 减各基线的配对差值与区间、按幅度分层、字面存在份额。

### 3. 召回（每批一到两小时，编码有缓存）

```bash
uv run --locked python scripts/dense_retrieval.py --comparison runs/anchored_cost_001_comparison_002 \
  --questions runs/dense_retrieval_002/questions.json --output runs/anchored_retrieval_001_comparison_002 --methods anchored
# 第二批同理，questions 取 supplement 检索运行冻结的 questions.json
```

`--methods anchored` 让检索只读锚定块；池子构成、编码器、预算、候选上限与原运行一致。对照 recursive 的召回数字读原检索运行。

### 4. 参数网格（半小时）

```bash
uv run --locked python scripts/anchored_experiment.py grid --grid-run runs/basic_validation_001 \
  --calibration runs/anchored_calibration_001 --output runs/anchored_grid_001 --report reports/anchored_grid_001.md
```

在同一批还原文本上按网格的四档跑 anchored（mask_bits 与 min 比例取校准值），与冻结网格行组合，只汇总四法中位块长两两 ≤ 1.15 的组合，报 anchored 减各基线的范围。

### 5. 入库

```bash
git add reports/anchored_*.md && git commit -m "reports: anchored packing 001" && git push origin <branch>
```

决策日志加 D044：方法定义、校准选择、五条标准逐条判定。`runs/` 不提交。

### 6. 论文

- 标题与摘要加一句方法贡献；引言贡献列表加第四条。
- Measuring 节后加 "Anchored packing" 小节（半栏）：机制、规则、参数、与 Steadlith 的区别（切点粒度）。
- 表 1、表 2 加 anchored 行；表 2 加 anchored 减 recursive、anchored 减 CDC。`paper_summary.py` 需支持第四法（待做）。
- Results 加一段：五条标准的结果；网格范围写进 "parameter-dependent" 段。
- 腾版面顺序：arXivEdits 小表退回补充材料、Related Work 压缩、Cost in practice 删。
- 仍为 6 页。

## 完成标准

- [ ] `runs/anchored_calibration_001` 校准通过。
- [ ] 三个成本报告入库，重放一致。
- [ ] 两批召回运行完成，anchored 与 recursive 的召回差距已算。
- [ ] `reports/anchored_grid_001.md` 入库。
- [ ] 决策日志 D044，五条标准逐条判定。
- [ ] 论文改动并重新编译为 6 页。
