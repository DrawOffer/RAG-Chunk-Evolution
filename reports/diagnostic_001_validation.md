# diagnostic_001 验证记录

绑定计算提交：`e289f7009a43f2256aeb753dcab9d47bfd081631`。正式运行和独立重放均从该提交的干净工作区启动；后续提交只保存结果与验证记录，不更改计算实现。

| 检查 | 实际结果 |
| --- | --- |
| `uv run pytest -q` | 55 passed；包含固定 hash 的真实 BGE-M3 tokenizer 集成测试，无 skip |
| `uv run ruff check src tests` | 通过 |
| `git diff --check` | 通过 |
| 数据 / tokenizer SHA-256 | 与固定配置相同 |
| `diagnostic_001` 与 `diagnostic_001_replay` | 均 success，5 篇 v1→v2 × 2 方法，共 10 行 |
| 两次运行确定性 | 42 个输出文件 hash 完全相同；`summary.md` 仅运行 ID 不同，manifest 的时间/运行 ID 独立记录 |
| 来源覆盖 | 10 行旧新版本 source 覆盖均为 1；core 在生成时逐字符验证无缝分区 |
| 完整 payload | 均未超 8192 tokens；不截断；实际 embedding 请求/输入 tokens 均为 0 |
| 主对齐计算限额 | 五篇均没有跳过 diff 区域；仍存在重复歧义及低可比覆盖 |
| 无 hints 敏感性 | `1606.06490` 有 1 个窗口因限额跳过，不能把该未匹配量完全解释为真实编辑 |
| 文件检查 | 已检查所有跟踪 JSON 和 Markdown 本地链接；无 raw/cache/runs 文件跟踪 |
| 发布内容抽查 | 变更文件未包含样本中任何完整的 ≥100 字符语料句子；机器汇总不含 payload 字段 |

汇总 JSON SHA-256：`6a41f531460db71d9ca79a93cff68ff5d70b449be7ff84b36e37121492f50a3a`。原始输出逐文件 hash、环境和输入快照见[运行 manifest](../manifests/diagnostic_001.json)。

报告是基于自动精确字符对应的诊断。对齐 precision/recall 尚未经过人工标注；两次确定性相同不代表对齐正确。recursive 的实际块长明显不同于 fixed，且没有检索质量评估，因此不能把本次成本均值解释为方法优劣。

开发运行 `dev-001`、`dev-002`、`dev-003` 保留在本地忽略目录。它们用于修正实现和对齐窗口策略，不并入正式诊断统计。
