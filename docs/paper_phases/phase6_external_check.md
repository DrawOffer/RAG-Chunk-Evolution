# 阶段 6：选样可信度（A）与外部语料一致性检查（B）

2026-09-11 起，截止前两周。目的：回应"自建数据集可能为结果而构建"的质疑。A 把选样过程公开成可复核的清单；B 在一个不由我们构建的语料上只测成本，看方向是否一致。两项都不改主结果、不改冻结参数、不动 `reports/paper_summary_001.json`。

## A. 发布基准文章清单（半天）

脚本 `scripts/paper_benchmark_ids.py` 从冻结的运行目录读 `cases.json`，只导出文档 id、标题、新旧 revision id、来源 URL、内容哈希、幅度与角色，不含正文。

```bash
git pull origin claude/lucid-bell-yme10b
uv run --locked python scripts/paper_benchmark_ids.py
# 生成 reports/paper_benchmark_ids_001.md 与 .json；检查一遍表格，然后提交这两个文件
git add reports/paper_benchmark_ids_001.md reports/paper_benchmark_ids_001.json
git commit -m "reports: benchmark identity list 001"
git push origin claude/lucid-bell-yme10b
```

做完后论文 Setup 里"the selection log … is released with the code"这句就有了对应文件；补充材料 S1 加一行指向它。

## B. arXivEdits 成本一致性检查（三到四天）

脚本 `scripts/arxivedits_cost_check.py`。输入是本地的 arXivEdits JSON（`docs/literature_audit.md` 记录你们之前读过开发集；文件放在忽略目录，永不提交）。流程：每篇取第一对连续版本，按句子 id 拼回全文（`#` 行作标题，节间空行），长度 1024 到 20000 分词单位且有可见修改的入选，按 seed 抽 30 篇，三法用论文冻结参数跑，无编辑对照，失败照记，输出配对自助区间。

```bash
# 1. 先看文件概况（不输出正文）
uv run --locked python scripts/inspect_arxivedits.py data/raw/arxivedits/dev.json --sample-size 3
# 2. 跑检查；运行目录与报告都不能已存在
uv run --locked python scripts/arxivedits_cost_check.py --input data/raw/arxivedits/dev.json \
  --output runs/arxivedits_cost_check_001 --report reports/arxivedits_cost_check_001.md --size 30
# 3. 重放一次确认逐字节一致（换一个目录名，不写报告）
uv run --locked python scripts/arxivedits_cost_check.py --input data/raw/arxivedits/dev.json \
  --output runs/arxivedits_cost_check_001_replay --report /tmp/replay.md --size 30
cmp runs/arxivedits_cost_check_001/summary.json runs/arxivedits_cost_check_001_replay/summary.json
# 4. 提交报告（运行目录不提交）
git add reports/arxivedits_cost_check_001.md && git commit -m "reports: arXivEdits cost consistency check 001" && git push origin claude/lucid-bell-yme10b
```

需要本地具备：`.cache/tokenizers/bge-m3.json`（哈希校验）、`data/raw/steadlith_runtime_001`（固定提交的 CDC 运行时），与跑主实验时相同。

### 出来结果后怎么写进论文

- 方向一致（fixed 最差、内容感知两法接近）：Results 加一段四到五句加一行小表，标题 "External check on arXivEdits"，明确"抽取噪声未刻画、无段落边界、块长未按该语料校准、只测成本"。Related Work 那句"repeating the measurement on these corpora … is future work"改为"a cost-only check on arXivEdits is in Sec. X"。Limitations 不变。
- 方向不一致：照样报告，写在 Limitations 或 Results 末尾，说明可能的原因（无段落边界使 recursive 退化为按句切分；占位符密度）。不删、不换 seed、不调参数。
- 页数：新增约六分之一页，需要从 Reproducibility 段压回。

### 结果的口径

- 只报重算比例与配对差值，不报检索、不报"更新放大率"。
- 篇数、失败数、被拒篇数与原因全部写出。
- 不与维基百科主表并列成一张表，避免被读成合并样本。

## 完成标准

- [x] `reports/paper_benchmark_ids_001.md/json` 已生成，篇数 = 44 + 6 + 6；第三批排除清单已同步。
- [x] `reports/arxivedits_cost_check_001.md` 已生成，正式运行与重放的 `summary.json` 逐字节一致。
- [x] 论文对应段落已更新；Tectonic 重新编译为 6 页，未出现 overfull、未定义引用或未定义 citation。

## C. 第一批 52 题的独立模型复核（半天到一天）

第一批（`comparison_002`）标签只有程序校验，第二、三批有独立模型复核。三批合并前用同一合同给第一批补一次复核，只记录接受率，不改标签。脚本 `scripts/batch1_label_review.py`。

```bash
# 1. 打包：每篇一个 packet（问题、两版全文、引文摘录、草拟答案、推导的答案状态）和复核说明 README.md
uv run --locked python scripts/batch1_label_review.py packets
# 2. 让一个未参与起草的模型实例按 packets/README.md 逐题逐版复核，输出 runs/comparison_label_review_001/reviews.json
# 3. 汇总：按第二批合同校验（每题必须覆盖、三项维度、题级三项），写接受率报告
uv run --locked python scripts/batch1_label_review.py summarise --reviewer-model <模型名>
git add reports/comparison_label_review_001.md reports/comparison_label_review_001.json && git commit -m "reports: batch-one label review 001" && git push origin claude/lucid-bell-yme10b
```

论文里的用法：Setup 的标签段改为"三批均经独立模型复核"，并给第一批接受率；若有 revise 项，不改标签，只在补充材料列出。
