# 基础实验 001：来源、块长与计量验证

2026-09-11。协议 v0.9 的独立开发实验补充条件，指标公式仍为 v0.2。
本轮只运行来源核查、重算输入量、块长敏感性和计量检查，不运行新的检索或生成实验。

## 来源冻结

`configs/basic_experiments_001.json` 以文件 SHA-256 绑定既有 24 对修订、18/6 篇分组和代码。
不搜索替代文章、不按方法结果改变来源分组，不新增人工或 AI 接受记录。
校验 page ID、old/new revision ID、相邻关系、时间戳和原始 wikitext；疑点组另查后续最多五次修订的元数据。
回退关键词只是风险提示，不自动判定破坏，也不因未命中关键词而宣布来源可靠。

历史 HTML、逐题标签和它们的完整原始包未随 Git 保存。本轮固定相同 revision ID，重新获取 HTML、冻结新的正文与 hash，明确为**新的渲染快照**。
版本相同或 token 数相同都不能替代与历史正文的逐字比较。旧分组在新快照上只表示历史来源状态，不是重新认证。
保持原正文抽取器不变，同时记录去掉“遇参考标题停止”条件后的字符量，作为抽取范围诊断，不把这份扩展文本拿来评分。
失败、无正文改变及超出既有 1024–20000 token 门槛的条目保留；不通过降低门槛补数。

## 块长敏感性

三种现有方法都运行预先固定的 target：256、304、352、400、448、496；CDC 使用既有 `settings_for` 规则，min=target/2。
保持 overlap=0、共同正文上限512，CDC 的原生长单元失败不通过临时分词或截断修复。
重新测量 frozen 参数 fixed=304、recursive=400、CDC=352 在新快照上的表现，但不称旧结果重放。

每个来源组/语言先固定“所有六档、三法均成功”的文章交集，用相同文章比较整个敏感性矩阵；全部失败和被排除文章 ID 另列。
三法六档共有216种配置组合。每种组合同时检查旧版和新版的文档平衡中位块长，最大/最小均不超过1.15才标记长度接近。
所有组合和未通过块长门槛的条件照常报告，不选择最省重算的组合。配置数量不是独立样本数，不能用通过条件的个数做显著性推断。
中位块长接近仍不代表长度分布、文档结构等因素已被完全控制。

工作量同时报告唯一未命中输入 token、完整新版输入 token 和文档平均重算比例。
缓存严格限定同文档、同方法、同配置的上一版本；重复 miss 输入只计算一次。
每个成功条件都执行无编辑对照。冻结参数的配对差值按文档重采样2000次，seed=20260911，少于3篇不报区间。

## 机制与指标边界

对新块作独立的逐字查询：完整新块是否在旧正文中存在、是否恰好存在于旧块缓存。
输出其完整输入量及一个旧版出现位置。这是“逐字存在但旧布局没有缓存该块”的证据，不是唯一对齐、不证明内容实际从该位置移动，也不是理论可节省计算量。

20个手算合同与13项真实 tokenizer 检查继续重跑。另按真实旧/新全文检查 token offsets。
自然对齐未独立验证时，ER、未改文字重算量及 UAF 保持 NA；不通过重新命名代理指标解除限制。
无新 qrels 时不复用旧坐标，也不生成替代标签来补出检索分数。

## 运行

使用新目录，不覆盖已有运行：

```bash
uv sync --locked
uv run python scripts/dataset_pilot.py fetch
uv run python scripts/basic_source_recheck.py \
  --plan configs/basic_experiments_001.json --output runs/basic_sources_local_001
uv run python scripts/basic_length_sensitivity.py \
  --plan configs/basic_experiments_001.json --sources runs/basic_sources_local_001 \
  --output runs/basic_lengths_local_001
uv run python scripts/metric_contract_validation.py --output runs/basic_metrics_local_001
uv run pytest -q
```

重新获取会产生新的渲染。逐字重放必须先恢复某次已保存的来源 artifact/本地包，再运行第二条实验命令；程序会核对源包 manifest 中所有 hash。
原文、第三方代码和依赖包仅在忽略目录/受仓库访问控制的 artifact 内保存，不提交到 Git。
报告应分别写清执行是否完成、来源是否清除疑点、长度条件是否通过、自然对齐是否验证，不能用 CI 成功代替研究验收。
