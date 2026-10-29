# 代码只读审查（2026-10-29）

性质：审查记录，不是决策，不改动任何代码、指标或协议（D062）。审查由 Opus 子代理在只读约束下完成，协调者整理并复核了第 5.1 条。标注"已核实"的条目有路径或命令依据；标注"推断"的条目未经实测。审查对象是本地检出（`origin/main` 当时为 PR #36 之后的状态）。

测试运行一次：`uv run pytest -q`，341 passed、2 skipped，约 41 秒。默认环境没有安装 matplotlib 与 numpy，`tests/test_paper_figures.py` 的 8 个测试和 1 个 numpy 测试未执行，实际覆盖 341/350。ruff 报 1 处错误（`scripts/inspect_arxivedits.py:3`，导入顺序）。

## 结论

代码在单次冻结运行上是严谨的：每一步校验输入 hash，输出目录不覆盖，失败记为 NA，分块器只拿到原文。但整套代码按"一次实验写一个脚本"的方式长成，没有可复用的模块；两篇新论文要的规模、方法数和编码器数，它都没有为之设计。两篇新论文计划的测量，目前没有一项有正式代码路径。

## 1. 架构地图（已核实）

数据流：

1. 抓取：`scripts/wikipedia_snapshot.py`、`scripts/revision_coverage_sources.py:93`（修订对）。正文由 `scripts/simplewiki_pilot.py:169 canonical` 从 HTML 抽出；这个名字带 pilot 的模块是核心依赖。
2. 组包与核验：`scripts/supplement_experiment.py`（检查 hash、主组与疑点组划分、防止校准文档泄漏）。
3. 长度校准：`scripts/length_calibration.py:56 choose`，规则是两种语言的中位块长之比不超过 1.15。
4. 分块：`scripts/comparison_run.py` 调用 `length_calibration.split_text`，再分派到 `chunking_pilot.fixed_spans/recursive_spans`（固定窗口、递归）和 `steadlith_adapter.chunk_projected`（CDC）。
5. 重算量：`scripts/chunking_pilot.py:139 compare_payloads`，按上一版本的精确 payload 计算。
6. 向量化与检索：`scripts/dense_retrieval.py`（BGE-M3，CLS 池化，暴力相似度，2048 token 预算）。
7. 统计与出表：`scripts/paper_summary.py` 到 `scripts/paper_figures.py`；冻结检查 `scripts/paper_freeze_check.py`。

运行记录：每个 run 目录写 `manifest.json`（status、code_sha256、output_sha256），由 `scripts/revision_coverage.py:159 verify_run` 校验。配置在 `configs/`（77 个），模型与上游资产 hash 在 `manifests/`。`web/review` 是 React + Vite 的人工核对台，配合 `scripts/review_server.py`；`deploy/` 只有一份 nginx 配置示例。两者与实验主流程无关。

## 2. 质量评估

### 2.1 分块器接口：没有（已核实）

- 方法名写死为三元组 `scripts/length_calibration.py:16 METHODS`；`dense_retrieval`、`paper_summary` 和公共池都依赖它。分派靠 if/else 字符串（`split_text`、`review_sensitivity.split`）。重叠实验借用 "fixed" 槽位完成。
- `supplement_experiment.prepare` 逐个核对校准 manifest 记录的 `chunking_pilot.py`、`length_calibration.py`、`steadlith_adapter.py` 的 hash。改这三个文件中的任何一行，C060 的复跑链即断。
- 结论：新增段落原子分块、Chonkers 移植、语义分块、late chunking，都只能另起一个包。

### 2.2 确定性：基本可控，记录不全

- 有 `torch.manual_seed(0)`、eager attention、两次推理差 1e-6 的探针、bootstrap 固定 seed、`write_json` 用 sort_keys。
- 不足：向量缓存按 batch_size 区分，但同一批里放了哪些文本也会通过 padding 影响数值，未记录；manifest 不记 git SHA、`uv.lock` hash 和 GPU 型号（`scripts/comparison_run.py:68`、`scripts/dense_retrieval.py:235`）；`dense_retrieval` 只记录自身文件的 hash，导入的模块不记。

### 2.3 向量缓存

- 键是 sha256(输入文本) 加运行时配置的 hash（`scripts/dense_retrieval.py:174`），内容寻址。分块文本变了就不会命中，相位扫描是安全的，但几乎省不下计算。
- 每个向量一个 `.npy` 加一个 `.json`，每次读取重新算 hash。相位扫描规模下会有数百万个小文件，存储方式不可用。
- query 与 passage 共用命名空间。BGE-M3 无前缀，暂无问题；换 e5、Jina v3 这类区分角色的编码器会撞键。

### 2.4 编码器抽象：没有（已核实）

- 写死 BGE-M3 的 manifest、CLS 池化断言和 1024 维。只支持 `--device mps/cpu`，没有 cuda；只有 fp32；batch=4 不能从命令行改。
- 只输出 CLS 向量，没有 token 级 hidden states，late chunking 无从实现。
- 有 8192 token 上限检查，超长直接拒绝而不截断；这一点符合协议。

### 2.5 检索框架

- 有多文档池：其他文档固定为旧版本，只替换目标文档。指标有 EvidenceRecall@2048 与 K=5/10/20 辅助指标，逻辑有测试覆盖（`tests/test_comparison_pipeline.py`）。
- 每个"问题 × 版本 × 方法"组合都重新拼一次矩阵，复杂度 O(Q·pool)；池子只能由 METHODS 生成。

### 2.6 统计（已核实）

- bootstrap 至少有 6 处独立实现（`paper_summary:34`、`basic_validation:61`、`basic_length_sensitivity:14`、`comparison_delivery:17`、`arxivedits_cost_check`、`review_*`）。
- 分位数有两种约定：直接取下标 [49]/[1949]，与线性插值（`basic_validation`）。论文表 2 和网格范围用的不是同一种。
- 配对在文档级差值上做。TOST、Kaplan–Meier、嵌套相位因子都没有实现（grep 确认）。

### 2.7 数据来源

- 原文 hash、相邻修订号（parentid）、资产 hash 都有校验。CDC 失败按 status=failed 记录并保留为 NA（`scripts/steadlith_adapter.py:91`）。中文用 `variant=zh` 抓取，递归分块按中文句末标点切分。
- 推断：`action=parse` 渲染旧修订时套用的是当前模板，事后重新抓取可能对不上冻结的 hash。
- 抓取逻辑重复 5 份（`comparison_sources`、`basic_source_recheck`、`revision_coverage_sources`、`pilot_sources`、`resume_basic_validation`）。

### 2.8 测试

- 主要是手算合同、拒绝篡改、拒绝覆盖。测试里用相对 CWD 的路径（`.cache/tokenizers/...`）。
- 没有已提交的"分块输出黄金 hash"测试，改动分块代码时没有保护。CI 只绑定在旧分支或带路径过滤的 PR 上，main 上没有。

### 2.9 冗余与杂乱

- 73 个脚本，其中 18 个 `phase7_*`；12 个脚本只被 configs 或 reports 引用。11 处 `sys.path.insert`。公共工具放在 `dataset_pilot.digest` 这种 pilot 模块里。

### 2.10 规模与续跑

- `fixed_spans` 每切一块都把剩余全文重新分词，复杂度 O(n²/target)。
- 推断：fp32、batch=4、eager 的配置在 L40S 上约每秒数千到一万 token；`plan_server_runs.md` 的估算按 fp16 每秒 3 到 5 万 token，两者对不上。
- 断点续跑不支持：输出目录必须不存在，跑到 1500/2000 篇崩溃只能整体重跑，只有向量缓存能接上。JSON 写入不是原子操作。日志只有 print。

## 3. 两篇新论文的缺口

| 测量 | 现状 | 可复用 |
| --- | --- | --- |
| 随机单 token 编辑 | 无 | `revision_coverage.controlled_cases`（字符级、首中尾三个位置，需改为 token 级） |
| 相位扫描 | 无 | scratch 的 `fixed_phase_spans`；`review_sensitivity.fixed_overlap_spans`（重叠） |
| 上游插入攻击 | 无 | `controlled_cases` 的 insert 分支、`synthetic()` |
| 修订链与 Kaplan–Meier | 无 | `revision_coverage_sources`（相邻修订、revert 标记） |
| 重同步距离、边界对称差 | 无 | `compare_payloads` 只能算 payload 级 |
| 两种绑定下的标签存活 | 无 | 标签本已按原文坐标与版本绑定（`validate_questions`） |
| 有界上下文 late chunking | 无 | 只有 8192 上限检查 |
| 删除残余召回、反演训练 | 无 | `pack_ranked`、`evidence_found` 可沿用 |

scratch 里的雏形不能直接沿用：绝对路径 `/home/ubuntu/...`；pickle 缓存键不含模型 ID；允许截断（`truncation=True`，max 512），违反协议；依赖 mwparserfromhell，不在 lock 里，且从 wikitext 抽正文的方式与 C060 的 HTML 流程不同。因此 `plan_paper1_sensitivity.md` 第 3 节的全部试点数字只能当方向性证据。

## 4. 重构方案（子代理建议，未采纳）

原则：不修改任何被 manifest 记录了 hash 的旧文件（`chunking_pilot`、`length_calibration`、`steadlith_adapter`、`comparison_run`、`dense_retrieval`、`paper_summary`）；新代码放进新包，旧实现以只读适配器接入。人日为子代理估计，未复核。

必须：

| 编号 | 内容 | 对应审稿风险 | 估计 | 对 C060 数字 |
| --- | --- | --- | --- | --- |
| M1 | 回归护栏：合成文本上的分块 span 黄金 hash 测试；复跑 `runs/comparison_002` 与 `supplement_comparison_00x` 的分块并比对 payload hash；`paper_summary_002` 逐字节比对；CI 带 `--extra paper` | 复现性 | 1.5 人日 | 本身是护栏 |
| M2 | `Chunker` 协议（name、冻结 config hash、`chunk(text) -> spans`）、注册表、统一块记录校验；三种旧方法包成适配器 | 公平性；加方法不碰冻结文件 | 2 到 3 人日 | 不影响，前提是 M1 证明适配器与旧实现一致 |
| M3 | 统一 run manifest：git SHA、dirty diff、`uv.lock`、所有已导入模块的 hash、GPU 与驱动、seed；原子写入；分片完成标记以支持续跑 | 复现性（协议 §9） | 2 人日 | 不影响 |
| M4 | `Encoder` 协议（query/passage 角色、token 级输出、dtype、cuda、按 token 预算分批）；分片向量库，键为角色 + 文本 + 编码器身份 | 规模、第二编码器、late chunking | 3 到 4 人日 | 默认保持 fp32，先对照 C060 |
| M5 | 统一统计模块：保留旧 bootstrap 用于复现，新版明确分位数约定，支持文档聚类加嵌套相位因子；实现 TOST 与 KM；按指标 v0.3 记决策 | 统计可信度 | 2 到 3 人日 | 旧函数原样保留 |
| M6 | 向量化检索框架（池子构建与方法解耦，所有 query 一次矩阵乘），指标只在一处定义 | 规模 | 2 到 3 人日 | M1 比对后才能用于旧数据 |

应该：快速 token 网格固定窗口（相位与重叠参数，附与 `fixed_spans` 的等价性报告，用新名字）1.5 到 2 人日；统一抓取与采样（限速加 maxlag、按大小分层、修订链与回退编辑、按文档 hash 划分 development/held-out）3 到 4 人日；编辑生成器与敏感度指标（含手算合同）3 到 4 人日；四种新分块器加有界上下文 late chunking 6 到 9 人日，Chonkers 需先核实许可证并固定 SHA；把 plan 引用的 scratch 结论用正式代码重跑，否则在论文里标注为不可复现。

可选：改成可安装的包、去掉 `sys.path` hack，1 人日；旧脚本不移动（路径会让 hash 链失效），另写"论文到脚本"的索引；反演训练单独建子项目，按周计。

## 5. 风险清单（审稿人索要代码时会暴露的）

1. 已核实（协调者复核）：`runs/comparison_002/manifest.json` 记录的 `scripts/comparison_run.py` hash（`6d166ee2…`）与 `runs/dense_retrieval_002/manifest.json` 记录的 `scripts/dense_retrieval.py` hash（`f191b2d0…`），在 `git rev-list --all` 的任何提交中都没有对应文件内容（逐提交 sha256 比对）。同一 manifest 里 `chunking_pilot.py`、`length_calibration.py`、`steadlith_adapter.py` 的 hash 都能对上提交 `0b428a8b`，说明哈希方法一致，差异只在这两个脚本。C060 主批次（26 篇）很可能是带未提交改动跑的。补救路线待用户决定：从 run 产物反推当时代码并归档，或在论文复现说明里如实写明。
2. plan 第 3 节的试点数字全部来自 gitignored 的 scratch，且 scratch 代码有截断、缓存键不含模型、抽文方式不同三个问题。
3. 指标与 bootstrap 分散多处，分位数约定不一致。
4. 多处依赖 CWD 的相对路径（`scripts/supplement_experiment.py` 里的 `Path("configs/...")`）；设备参数只有 MPS；文档里的命令用 macOS 的 `caffeinate` 和 `.venv/bin/python`。
5. 默认测试会跳过论文回归测试；main 上没有 CI。
6. 新论文要宣称"可再分发的千对基准"，但仓库规则禁止提交原文，需要单独的发布渠道。
7. 推断：parse API 用当前模板渲染，重新抓取后原文 hash 可能对不上。

## 6. 待用户决定

- 第 5.1 条的补救路线。
- 是否沿用本仓库：子代理的方案是在本仓库内新建包并冻结旧脚本；另一个选项是新建仓库承载两篇新论文的代码与基准发布管线，本仓库作为 C060 的归档打标签封存。
- 重构方案是否采纳、采纳到哪一级。
