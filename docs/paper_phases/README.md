# 论文阶段文档索引

总路线见 [`docs/paper_plan.md`](../paper_plan.md) 第 6 节。每份阶段文档结构相同：这一阶段是干什么的、为什么需要、输入、具体步骤、产出与完成标准、常见坑。

| 阶段 | 文档 | 时长 | 前置 |
| --- | --- | --- | --- |
| 0 冻结与盘点 | [phase0_freeze.md](phase0_freeze.md) | 1–2 天 | 无 |
| 1 数据整合 | [phase1_summary.md](phase1_summary.md) | 3–5 天 | 阶段 0 |
| 2 图表制作 | [phase2_figures.md](phase2_figures.md) | 2–3 天 | 阶段 1 |
| 3 可信度补强 | [phase3_credibility.md](phase3_credibility.md) | 3–5 天 | 阶段 0；与阶段 4 并行 |
| 4 论文撰写 | [phase4_writing.md](phase4_writing.md) | 1.5–2 周 | Metrics/Related 可在阶段 0 后开写；Results/Setup 需阶段 1、2 |
| 5 内审与投稿 | [phase5_submission.md](phase5_submission.md) | 3–5 天 | 阶段 3、4 |

一个贯穿所有阶段的规则：**历史 runs 与 reports 不覆盖，新产物用新编号目录；所有论文数字只从阶段 1 的 `reports/paper_summary_001.json` 读取。**
- `phase6_external_check.md`：选样清单发布与 arXivEdits 外部一致性检查（投稿前两周加做）。
- `phase7_scale_up.md`：第三批扩样（成本与检索质量各扩五倍），与阶段 6 并行。
- `phase8_anchored_packing.md`：锚定打包（recursive 切分 + 内容锚定打包）作为方法贡献；校准、成本、召回、网格四步与预登记的成功标准。
