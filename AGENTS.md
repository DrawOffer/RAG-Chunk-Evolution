# 协作与研究规则

回答避免过分夸赞，优先准确性；区分事实、假设和待核实项。先读 README.md、docs/research_protocol.md 和 docs/decision_log.md。docs/handoff 是原始交接快照，不能覆盖当前指标规格。

## Git 远端分支操作

- 禁止直接向共享远端分支（尤其是 dev、main、master）推送、合并或改写历史。
- “合入 dev”“推到 dev”“并入远端分支”默认表示推送独立功能分支、创建以目标分支为 base 的 PR，等待审核。
- 只有用户明确允许绕过 PR 直接推送远端共享分支时才可操作，执行前复述目标与影响。
- 创建 PR 前核实 base/head、提交范围和 diff；创建后交用户审核，不擅自合并。

## 实验纪律

- 第一阶段是实证研究。KARA/CDC 属于先行工作；不预先宣称新算法。
- 不引入 LinkRag-Eval 的融合、reranker 或事实冲突方法。LinkRag 仅为固定版本的分块基线。
- 真实修订、受控编辑、随机性对照分开。按原始文档分组划分和统计，final held-out 不用于调参。
- chunker 不读取 harness 的对齐真值或 qrels。证据标签绑定原文/version，而非某方法 chunk ID。
- 指标修改须增加版本、记录决策；未实现或未运行的工作明确标记。保留 NA、失败和负面结果。
- 历史 runs/reports 不覆盖；原文、凭据、缓存和批量数据不提交到公开仓库。
