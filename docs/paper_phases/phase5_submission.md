# 阶段 5：内审与投稿

## 作用

以审稿人视角自查，整理复现材料，压页到规则以内，提交。

## 输入

- 阶段 4 的 PDF 与源文件
- `docs/paper_plan.md` 第 7 节风险表
- 阶段 1、2、3 的脚本与报告

## 具体步骤

### 步骤 1：风险自查（1 天）

按第 7 节风险表逐条写一句"论文里在哪一段如何应对"：样本量、AI 标签、块长不可比、与 Steadlith/KARA 基准重复、无真实更新时间、中文坐标 NA。任何一条没有对应段落就补。

### 步骤 2：审稿人模拟（1 天）

让一位未参与的人（或用独立子代理）只读 PDF，列出：最想质疑的三点、看不懂的三处、觉得多余的三处。逐条处理，记录在 `paper/REVIEW_NOTES.md`。

### 步骤 3：压页与格式（1 天）

- 超页时按顺序砍：Related Work 压半栏 → 机制节删除删除接缝一段 → 分层一段并入表注 → 图 2 缩为单面板。
- 参考文献格式、图表编号、脚注、匿名要求核对。

### 步骤 4：复现包（半天）

公开仓库包含：`scripts/paper_summary.py`、`scripts/paper_figures.py`、配置、`reports/paper_summary_002.json`、manifests hash、复现命令说明 `docs/paper_reproduction.md`。**不包含**原文全文、PDF、模型权重、`runs/` 批量产物（与现有仓库规则一致）。在干净环境验证 `paper_figures.py` 能仅凭 `reports/paper_summary_002.json` 重新生成表 1、表 2、图 1。图 2 依赖本地 402 例，说明获取方式。

### 步骤 5：提交（半天）

按会议系统要求提交；记录提交版本的 git commit、PDF hash 与截止时间到 `docs/decision_log.md`。

## 产出

- 投稿版 PDF
- `paper/REVIEW_NOTES.md`
- `docs/paper_reproduction.md`

## 完成标准

- 页数合规、格式合规。
- 风险表每条有对应段落。
- 干净环境能从 `reports/paper_summary_002.json` 重建表 1、表 2、图 1。
- 决策日志记录提交版本。

## 常见坑

- 压页时不要删 Limitations，删了比留着更容易被拒。
- 匿名投稿时检查仓库链接与 manifest 里的路径是否暴露身份。
- 提交后不要覆盖 `reports/paper_summary_002.json`；需要改动时增加新编号。

## AIBDCC 2026 格式核对结果（2026-09-11，作者对照官网与官方模板）

- 双盲评审：是。评审版无作者、单位、邮箱、致谢、基金与可识别仓库链接；CMT 元数据照常填写。`paper/main.tex` 用 `\anonymoustrue` 切换，终稿改为 `\anonymousfalse` 并为每位作者补邮箱。
- 关键词：无硬性数量，模板示例 5 个；本文 5 个。
- IEEE 版权声明：初投稿不加；录用后按 camera-ready 通知处理版权表。
- 模板：官方模板即 `\documentclass[conference]{IEEEtran}`，不改布局参数。
- 页数：至少 5 页，超过 6 页每页 50 美元；附录未被明确排除，按计入处理。本文无附录。
- 投稿指南要求作者与邮箱，与双盲冲突；执行方式为评审 PDF 匿名、终稿恢复。
