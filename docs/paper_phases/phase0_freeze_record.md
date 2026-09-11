# 阶段 0 冻结记录

更新：2026-09-12。本记录一经填齐即冻结，后续阶段不得更改口径或替换数据来源；需要改动时新开 002。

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

## 2. 论文使用的运行目录（本地核对通过）

只用下表目录，其它历史运行不进论文。核对命令在仓库根目录执行：

```
uv run --locked python scripts/paper_freeze_check.py --output runs/paper_freeze_check_001.json
```

脚本对每个目录执行 `verify_run`（状态为 success 且全部输出 hash 一致），并把 26 篇批次的 run manifest hash 与 `manifests/comparison_001.json` 里的记录比对。核对结果：`overall: passed`（2026-09-12）。

| 用途 | 目录 | 自检 | 与仓库记录 | manifest sha256 |
| --- | --- | --- | --- | --- |
| 26 篇分块与重算量 | `runs/comparison_002` | 通过 | 一致 | `67286537d9c0dd9c0694a2e7f6f5e24e44b15c23d50f00d20d2798ef38fc6f47` |
| 26 篇检索 | `runs/dense_retrieval_002` | 通过 | 一致 | `43f3ef3c82670225df1210ad77e770e1736b08de0a2433489564563d661bf2be` |
| 402 例受控编辑（冻结参数重跑） | `runs/calibrated_coverage_001` | 通过 | 一致 | `fd16f39bd85f7b9cf97ea2b2932da227fd244a825f927b612ab1d76fdde33904` |
| 长度校准 | `runs/length_calibration_001` | 通过 | 一致 | `5a8dc4223d737efb65ffbbd873755a68045f6280f96fe0e6ce47a24db63a6d60` |
| 24 篇输入（问题与 AI 标签） | `runs/supplement_experiment_inputs_001` | 通过 | 仓库未记录 | `6a1f9cf4cdde41feff389f0ed902f69912f636b5287eb5dabc8e28917ead7530` |
| 24 篇主组分块 | `runs/supplement_comparison_001_primary_ai_consistent` | 通过 | 仓库未记录 | `f6fc4beca84d0a170c7a40d23b4503495c42feb71103e7cfdca5e2489d0c71d4` |
| 24 篇主组检索 | `runs/supplement_retrieval_001_primary_ai_consistent` | 通过 | 仓库未记录 | `92e7ec02b1a9010e1a733ff55f6ccf0c61a15e0a8e1a22a8ad2670875bfa1e14` |
| 疑点组分块 | `runs/supplement_comparison_001_source_uncertain_diagnostic` | 通过 | 仓库未记录 | `4fece96df2f06efe143264738562373e16f4be52ad5ad0586f7bc5a89deb8bd8` |
| 疑点组检索 | `runs/supplement_retrieval_001_source_uncertain_diagnostic` | 通过 | 仓库未记录 | `241e9120fc2adb4eb5b64594acf776d4239e48a7b59768953003527f5b1313fe` |

补充集的目录在仓库 manifests 里没有记录 run manifest hash，只能做自检；核对后把 hash 填入本表即成为仓库记录。

## 3. 统一口径（已定）

1. **重算比例**（recompute fraction）= `miss_input_tokens_estimated / full_new_input_tokens_estimated` = `1 − saved_input_fraction`。每篇一个值，按语言宏平均；token 加权值只进补充材料。
2. **编辑量代理**用 `atom_edit_fraction`（`scripts/revision_coverage.py`，按词与汉字做 diff，移动计为增删），论文称 atom-level edit fraction，明确 `is_formal_ER: False`。正式 ER/UAF 不报。
3. **质量指标**为 AI-reviewed evidence recall@2048：每篇先对问题与版本平均，再按语言宏平均；无答案版本记 NA 不进分母；标签来源标 `ai_reviewed_not_human_gold`。
4. **CDC 失败 2 篇**：正文用三方法共同成功子集，补充材料给全集含 NA 版；不静默丢样。
5. **疑点组 6 篇**不进主表，只进补充材料；跨检索池的绝对分数不比较。
6. **不确定性**：按原始文档自助 2000 次、95% 百分位区间；新运行 seed = 20260911；少于 3 篇不给区间。

## 4. 论文骨架（已建）

`paper/main.tex`（IEEEtran conference，九节标题与篇幅注释）、`paper/refs.bib`（复制自 `references.bib`）、`paper/figures/`、`paper/tables/`、`paper/snippets/`、`paper/CHECKLIST.md`。2026-09-12 使用 Tectonic 0.17.0 本地编译通过，日志确认加载 `IEEEtran 2015/08/26 V1.8b`；产物为 2 页 letter 双栏 PDF。无 LaTeX 错误；参考文献有 3 个 underfull 和 1 个 18.05208 pt overfull 行宽警告，渲染检查未见裁切、重叠或黑块。

## 5. 完成状态

- [x] 会议与页数规则
- [x] 九个目录 hash 核对
- [x] 口径六条
- [x] 骨架与检查表（Related Work 与 Metrics 两节已有初稿；KARA 段落在 `paper/snippets/kara.tex`）
- [x] `main.tex` 空编译通过
