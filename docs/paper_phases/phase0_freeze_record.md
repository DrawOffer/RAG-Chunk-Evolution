# 阶段 0 冻结记录

更新：2026-09-11。本记录一经填齐即冻结，后续阶段不得更改口径或替换数据来源；需要改动时新开 002。

## 1. 投稿目标（已定）

| 项目 | 规则 |
| --- | --- |
| 会议 | AIBDCC 2026 |
| 模板 | 官网 IEEE 双栏会议模板，Word 或 LaTeX 均可；本项目用 LaTeX（IEEEtran conference） |
| 页数 | 整篇共 6 页，**参考文献计入** |
| 超页 | 允许，每页 50 美元 |
| 附录 | 官网未说明；按计入总页数处理，不放附录，补充材料放仓库 `docs/paper_supplement.md`。待向会议秘书确认 |
| 页数表述 | 官网"至少 5 页"与"至少 6 页"不一致，按含参考文献共 6 页准备 |
| 截止日期 | 待填 |

## 2. 论文使用的运行目录（待本地核对）

只用下表目录，其它历史运行不进论文。核对命令在仓库根目录执行：

```
uv run --locked python scripts/paper_freeze_check.py --output runs/paper_freeze_check_001.json
```

脚本对每个目录执行 `verify_run`（状态为 success 且全部输出 hash 一致），并把 26 篇批次的 run manifest hash 与 `manifests/comparison_001.json` 里的记录比对。跑完把 `overall` 结果和各目录 hash 贴到下表。

| 用途 | 目录 | 自检 | 与仓库记录 | manifest sha256 |
| --- | --- | --- | --- | --- |
| 26 篇分块与重算量 | `runs/comparison_002` | 待填 | 待填 | 待填 |
| 26 篇检索 | `runs/dense_retrieval_002` | 待填 | 待填 | 待填 |
| 402 例受控编辑（冻结参数重跑） | `runs/calibrated_coverage_001` | 待填 | 待填 | 待填 |
| 长度校准 | `runs/length_calibration_001` | 待填 | 待填 | 待填 |
| 24 篇输入（问题与 AI 标签） | `runs/supplement_experiment_inputs_001` | 待填 | 仓库未记录 | 待填 |
| 24 篇主组分块 | `runs/supplement_comparison_001_primary_ai_consistent` | 待填 | 仓库未记录 | 待填 |
| 24 篇主组检索 | `runs/supplement_retrieval_001_primary_ai_consistent` | 待填 | 仓库未记录 | 待填 |
| 疑点组分块 | `runs/supplement_comparison_001_source_uncertain_diagnostic` | 待填 | 仓库未记录 | 待填 |
| 疑点组检索 | `runs/supplement_retrieval_001_source_uncertain_diagnostic` | 待填 | 仓库未记录 | 待填 |

补充集的目录在仓库 manifests 里没有记录 run manifest hash，只能做自检；核对后把 hash 填入本表即成为仓库记录。

## 3. 统一口径（已定）

1. **重算比例**（recompute fraction）= `miss_input_tokens_estimated / full_new_input_tokens_estimated` = `1 − saved_input_fraction`。每篇一个值，按语言宏平均；token 加权值只进补充材料。
2. **编辑量代理**用 `atom_edit_fraction`（`scripts/revision_coverage.py`，按词与汉字做 diff，移动计为增删），论文称 atom-level edit fraction，明确 `is_formal_ER: False`。正式 ER/UAF 不报。
3. **质量指标**为 AI-reviewed evidence recall@2048：每篇先对问题与版本平均，再按语言宏平均；无答案版本记 NA 不进分母；标签来源标 `ai_reviewed_not_human_gold`。
4. **CDC 失败 2 篇**：正文用三方法共同成功子集，补充材料给全集含 NA 版；不静默丢样。
5. **疑点组 6 篇**不进主表，只进补充材料；跨检索池的绝对分数不比较。
6. **不确定性**：按原始文档自助 2000 次、95% 百分位区间；新运行 seed = 20260911；少于 3 篇不给区间。

## 4. 论文骨架（已建）

`paper/main.tex`（IEEEtran conference，九节标题与篇幅注释）、`paper/refs.bib`（复制自 `references.bib`）、`paper/figures/`、`paper/tables/`、`paper/snippets/`、`paper/CHECKLIST.md`。容器内没有 LaTeX，空编译在本地完成后在此填结果：待填。

## 5. 完成状态

- [x] 会议与页数规则
- [ ] 九个目录 hash 核对（需本地 `runs/`）
- [x] 口径六条
- [x] 骨架与检查表（Related Work 与 Metrics 两节已有初稿；KARA 段落在 `paper/snippets/kara.tex`）
- [ ] `main.tex` 空编译通过
