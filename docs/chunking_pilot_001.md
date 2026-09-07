# 五篇文档的基础分块试水

2026-09-07。已运行，属于开发演示；尚未达到协议中正式 P0 的规模和验收条件。

后续进展：PR #5 已用同一批输入和两种方法完成 [更新放大自动诊断](../reports/update_amplification_pilot_001.md)，估算修改与重算字符。该诊断尚未经人工对齐审核；下面保留基础分块本轮的实现范围，当前跨阶段状态见 [工作总览](pilot_readiness_report.md)。

本轮接在数据试水包后面：对已筛选的 5 篇论文分别切分 v1、v2，保存每块的完整文本和原文位置，再检查新版的块是否在旧版中完整出现过。这样可以直接看见未来哪些向量有复用可能。它不执行 embedding，也不检索问题答案。

## 输入与方法

仅使用 `pilot_001` 的 `smoke_documents.jsonl` 和 `smoke_transitions.jsonl`，两个文件 hash 固定在 [配置](../configs/chunking_pilot_001.json)。3 篇隔离样本、压力样本和抽取文本相同对照都没有进入本轮自然修订结果。全部输入属于 development，未读取 train/test。原数据包及旧实验记录保持原样。

两种方法均为本仓库的简易确定性实现，版本 `source_preserving_chunkers_v1`，不声称等价于某个外部框架的默认实现。共同参数为正文 token 上限 512、overlap=0，固定 BGE-M3 tokenizer revision 和文件 hash，关闭截断与 padding。只使用 tokenizer，不下载或运行模型权重。

| 方法 | 本轮的具体规则 |
| --- | --- |
| fixed | 从剩余原文起点读取 token offsets，选择目标长度附近的字符切点；保留原始 Unicode 字符和空白，重新计数该原文切片，若超过上限则退到更早的合法切点。最后一块可较短。 |
| recursive | 超长文本依次按空行、换行、句末标点后空白拆分；仍超长时用 fixed 拆分。分隔符保留在左侧，随后贪心合并相邻单元，上限仍为 512。句末规则是简单启发式，会受缩写等影响，不是语义模型。 |

分块函数只接收当前版本的正文、tokenizer、方法与目标长度，不接收旧版、原始句子标签、对齐关系或 qrels。段落和句子候选完全由输入文本推得。分块结果是原文的无损连续切片，不先解码 token 再拼接，不清理空白、不添加标题或摘要。

## “复用”与“需计算”是什么意思

假设将来 embedding 的模型配置和完整输入模板不变，以同一篇文档、同一方法的旧版所有块作为缓存候选。新版块的 UTF-8 文本与任意旧版块完全相同，才记为可复用。判断比较实际字节，hash 仅用于记录身份；块号、版本号和原文位置不进入文本复用条件。

没有完全相同的旧块就记为 cache miss。一个 miss 块可能只修改了一个字，也可能只是边界发生变化；不能将 miss 块的全部正文解释成作者改写的内容。重复的 miss 文本在新版本内只计一次预计计算，块出现次数另外保留。这里只计算潜在向量复用，没有实现真正的 embedding 配置缓存键，也没有执行索引记录匹配或写入。

预计输入 token 数对每个唯一完整 payload 独立编码，包含 tokenizer 特殊 token，不含 padding。正文上限 512 不含特殊 token；本轮完整输入最长为 514。拆块后重新编码的 token 总数可能不同于整篇一次编码的 token 数。

`saved_input_fraction = (full_new_input_tokens_estimated - miss_input_tokens_estimated) / full_new_input_tokens_estimated`。分母是该方法新版唯一 payload 的全量输入；空分母记 NA。这是本轮报告 schema v1 的工作量描述量，不能与指标规格的 RER 分母混用。每篇单列，汇总节省比例先按篇计算再等权平均；汇总绝对 token 数仅描述这批运行的总量。

本轮没有实现或重定义 ER、URBC、UAF、传播半径，也没有把粗略阅读差异当作自然修订对齐真值。只有完成对齐审计，才能回答“未改正文有多少受到牵连”。

## 产物与复现

实际运行目录为 `runs/chunking_pilot_001/`：

| 文件 | 内容 |
| --- | --- |
| review.html | 每篇每种方法的旧新分块、可展开正文、颜色标记及可复用块对应的旧块号；可离线打开 |
| chunks.jsonl | 20 条文档版本 × 方法记录；每块带 Unicode 半开区间、core/source spans、完整文本、hash、token 数；新版另带复用状态和旧块匹配列表 |
| summary.json | 10 组逐篇方法比较、块数、预计输入、块长分位数和失败记录；明确未执行的指标 |
| manifest.json | 输入与配置 hash、实现与依赖 hash、Git 状态、执行环境、产物 hash |

在已准备好本地数据包的情况下执行：

```bash
uv sync --locked
uv run python scripts/chunking_pilot.py --pack data/processed/pilot_001 --output runs/chunking_local_001
uv run pytest -q
```

新机器先按 [数据集说明](dataset_pilot_001.md)重建数据包，再将 `--pack` 指向新目录。分块器只验证两个 smoke 文件的固定内容，不要求数据包重建时处于同一个 Git 提交。每次运行使用新输出目录，已有目录会拒绝覆盖。输入校验或方法执行失败会保留失败 manifest/记录，命令返回失败状态。

运行中的全部正文和 HTML 均留在忽略目录；Git 只提交实现、配置、汇总、manifest 和报告。实际结果及验证记录见 [本轮报告](../reports/chunking_pilot_001.md)。

## 下一步的范围

自动诊断已提供线索，下一步优先核查 `1309.7626`、`hep-lat-0108006`、`hep-ph-9812485` 三篇的真实修改及分块边界，并记录来源和证据审核意见。之后推进合成指标验证、自然对齐审计、实际块长可比设置和开发扩样；具体顺序与验收见 [工作总览](pilot_readiness_report.md)。5 篇结果及当前不等长的块不足以决定哪种方法更好，也不能推算全库效果。
