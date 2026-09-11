# 基础验证与块长敏感性：复现说明

2026-09-11。协议 v0.9、指标 v0.2。本轮不改分片器、问题、标签、来源分组或自然指标公式。

## 不需要原文的检查

从仓库根目录运行：

```bash
uv sync --locked
uv run python scripts/basic_validation.py \
  --plan configs/basic_validation_001.json \
  --output runs/basic_validation_local_new_001
uv run pytest -q
```

第一个命令核对已提交的来源记录、版本身份、排除名单和逐篇块长，并做历史结果的配对重抽样及删一篇敏感性检查。它不是新的分片或检索实验。分片失败保留，长度筛选明确标为事后诊断，不能把筛选后的文章称为公平测试集。输出目录必须不存在。

核心手算与 tokenizer 合同需要锁定 tokenizer，可先运行：

```bash
uv run python scripts/dataset_pilot.py fetch
uv run python scripts/metric_contract_validation.py --output runs/basic_metric_local_new_001
```

## 使用已核验快照续跑真实分片网格

首次实验产物来自 GitHub Actions run `34611663337`，artifact `10268113854`。下载并解压后，其中 `runs/basic_validation_ci_001` 是续跑的输入目录。该目录的 manifest SHA-256 被 `configs/basic_validation_002.json` 锁定；原文、原始响应和各文件也逐项校验。GitHub 临时 artifact 会过期，长期复现应保存在本地忽略目录，不把文章全文或模型提交到 Git。

```bash
uv run python scripts/resume_basic_validation.py \
  --plan configs/basic_validation_002.json \
  --resume-from /path/to/extracted/runs/basic_validation_ci_001 \
  --output runs/basic_grid_local_new_001
uv run python scripts/summarize_validation_grid.py \
  --rows runs/basic_grid_local_new_001/grid_rows.json \
  --plan configs/basic_validation_002.json \
  --output runs/basic_grid_local_new_001/constant_pool_summary.json
uv run python scripts/validation_source_checks.py \
  --run runs/basic_grid_local_new_001 \
  --output runs/basic_grid_local_new_001/literal_source_checks.json
```

这里保留原来的 fixed、recursive、Steadlith 来源投影实现与 tokenizer，参数网格为每方法 304/352/400/448 四档。CDC 的参数是既有 `settings_for` 规则定义的内部上限，并非把三种方法同名参数误当实际等长。

网络请求间隔 8 秒，共用一次有界重试预算；不提前于 `Retry-After` 再请求。再次限流或服务器要求等待超过预算时，停止后续请求并保留未取得状态，不换主机绕过限制。已经核验的快照直接复用。重新渲染的正文必须与历史两版 SHA 和 token 数完全一致，否则不进入本轮网格。

汇总同时保留各配置能处理的文章数、所有配置共同成功的固定文章池、失败明细、全部参数组合、整体和逐篇块长门槛。不会按重算成绩选择最优参数。常规 push/PR CI 只运行不抓取文章的检查；重新获取原文需显式手动触发工作流选项。

## 解释边界

快照身份正确不等于来源内容可信。三篇原文字面探针是在看过开发材料后选择的，只追踪疑点是否出现在原始 wikitext，不是双人独立审核，不清除来源保留意见。

新网格只测完整输入精确缓存下的工作量，不调用 embedding 模型、不重做检索，也不把旧参数的检索分数转用于新参数。自然 ER/UAF 仍为 NA。共同成功文章池不能代表失败文章；整体块长接近不意味着每篇文章都接近。
