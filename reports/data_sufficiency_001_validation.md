# 数据充分性评估：验证记录

日期：2026-09-06。

两次运行均成功，执行代码 commit 为 b52ec175425d0b382b5b3b8a4325f5294210931c，运行时工作区均干净。

- 62 项 pytest 测试通过，无 skip。
- 本轮新增脚本与测试的 Ruff lint/format、diff 空白检查通过。
- 全仓 Ruff 检查发现历史 scripts/inspect_arxivedits.py 的 I001 import 排序问题；该文件与基线一致，本轮未修改。不能将本轮通过写成全仓 lint 全绿。
- 与历史诊断的 5 篇 × 2 方法核对：10/10 个 RER_compute 浮点值、10/10 个 planned_embedding_tokens 整数完全相同。
- 重放的 summary.json、inventory.json 均逐字节一致。
- 两次 manifest 的配置与实现指纹一致；时间戳不同。
- 原始文件、tokenizer、逐文档清单和逐版本工作量仅留本地忽略目录。

## 输出指纹

- 本地 inventory.json: f4056c1066d02175b0b0fa991989f5f36d803dbfc12dcb3117bbe481fde8ae41
- 本地 summary.json: e6717cfd26dccf1f2007229cde4899bd8f772727e4e45ae8b22c41727e5ae447
- 仓库汇总 JSON: 1935aecf106f4275dc4aae2fa7999d34a8420a2ba6cd1318c2de0e218d278755

仓库 JSON 去掉逐文档结果，并增加导出来源和正文变化子集的压力规划表，因此其 hash 与完整运行 summary.json 不同；manifest 中记录的是完整本地运行文件。

[正式 manifest](../manifests/data_sufficiency_001.json) · [重放 manifest](../manifests/data_sufficiency_001_replay.json)

这些验证证明可复现性和口径一致，不能代替数据真实性、人工对齐准确性或检索质量评估。
