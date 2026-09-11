# 阶段 3：可信度补强

## 作用

用最少的工作量堵住审稿人最可能提的三个问题：AI 标签可信吗、块长不可比、为什么没有 KARA。三项彼此独立，可与阶段 4 并行。

## 为什么需要

主结果本身够硬，但质量指标建立在 AI 复核标签上、中文块长比超门槛、KARA 是直接相关的先行工作而未比较。这三点不处理，会在评审里被放大成"结论不可信"。

## 任务 A：AI 标签人工抽查（1–2 天）

**输入**：`runs/supplement_experiment_inputs_001/*/questions.json`（96 个版本标签及 AI 复核结果）、原文。可用现成核对台（`web/review`，`docs/human_review_007.md`）或直接读 JSON。

**步骤**：

1. 固定随机种子（记录），从 96 项中抽 20 项，按语言各 10、答案状态尽量覆盖保持/改变/新增/消失/无答案。
2. 由作者逐项判断：引文是否支持答案；无答案项是否确实缺失信息。每项记 yes / no / uncertain 与备注。
3. 计算与 AI 判断的一致率，分语言与答案状态列出；不一致的项逐条记录原因。
4. 抽查结果**不用于**修改标签或重跑实验；只作为论文里报告的一致率。

**脚本已就绪**（`scripts/label_spot_check.py`，测试 `tests/test_label_spot_check.py`），在有 `runs/` 的本地机器上分两步：

```bash
# 1. 抽样：主组 72 个版本标签中按语言各抽 10 项，按答案变化与可答性分层轮转；写 items.json 与可读的 form.md
uv run --locked python scripts/label_spot_check.py sample --seed 20260911 --output runs/label_spot_check_001
# 2. 对照 form.md 逐项读原文，把 yes / no / uncertain 填进 runs/label_spot_check_001/items.json 的 judgment（note 写理由）
# 3. 汇总：拒绝任何空判断；写 reports/label_spot_check_001.md 与 .json
uv run --locked python scripts/label_spot_check.py summarise
```

默认只抽主组（论文主结果用的标签）；如要把疑点组也算进总体，加 `--cohort primary_ai_consistent --cohort source_uncertain_diagnostic`。判断标准只有一条："这个标签写得对吗"：有答案的项看引文能否支持草拟答案的每个要点，无答案的项要翻全文确认确实没有。

**产出**：`reports/label_spot_check_001.md/json`（种子、抽样清单、逐项判断、一致率）。

**完成标准**：20 项全部有判断；一致率有分语言数字；写入 Limitations 一句话。

## 任务 B：块长偏差敏感性（已完成，改为引用）

已由合并进 main 的两个 PR 完成，规模比原计划大得多，直接引用即可：

- `reports/basic_validation_001.md`（PR #9）：24 篇历史原文逐字节重放，三法各四档（304/352/400/448），288 条运行；给出"只调 recursive 400→448，重算 42.3%→61.5%，CDC 46.9% 不变"的翻转例子；逐篇块长门槛原实验中文 1/5、英文 5/12 通过。出处最干净，论文正文引用它。
- `reports/basic_experiments_001.md`（PR #8）：同 24 篇新快照，三法各六档（256–496），432 条；附录列出全部长度匹配条件；第 5 节字面存在检查供机制节使用。

论文里的写法：Results 表 2 加一行"敏感性范围"（英文 CDC − recursive −15 至 +15 个百分点，CDC − fixed −11 至 −25），一段文字给翻转例子；Limitations 写逐篇块长通过比例。不需要新运行。

## 任务 C：KARA 说明整理（半天）

**输入**：`docs/kara_integration_assessment_001.md`、`manifests/kara_assessment_001.json`、`docs/literature_audit.md` 第 1 节 KARA 行。

**步骤**：写两段文字，直接可贴进论文：

- Related Work 一段（3–4 句）：KARA 的候选块 DAG 与最短路复用优化；其目标函数为块数与填充代理，不是精确输入 token；需要旧块状态。
- Limitations 一段（2–3 句）：为何未做可比实验——HF token 分块解码后不能逐字还原（25 字符解码为 21）、中文无空格 600 字符段落超过其 64 上限报错、缓存范围与本文无状态设定不兼容。补充材料再放 6 项探查记录表。

**产出**：`paper/snippets/kara.tex`。

## 完成标准（阶段整体）

三份产出齐全；抽查一致率、敏感性结论、KARA 两段各能在论文对应位置直接引用。

## 常见坑

- 抽查不是重新标注，不要因为发现错误就去改标签重跑；改了就要新编号、全部重跑、报告里说明。
- 敏感性实验只动 recursive 一个参数，动多了解释不清。
- KARA 段落不要写成"KARA 不行"，写成"两者口径与设定不兼容，因此本文不作数值比较"。
