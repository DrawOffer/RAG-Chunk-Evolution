# 审稿修订全量成本网格报告 001

本报告只读 `runs/review_sensitivity_grid_001`（`scripts/review_sensitivity.py grid` 的输出）及其计划 `configs/review_sensitivity_001.json`，在 143 篇论文文章的冻结正文上只测重算比例：不调用模型、不跑检索、不读标签，也不改动冻结参数、冻结表格或指标 v0.2。配对区间逐条件计算；各条件共享文章，不独立，未做多重比较校正，因此只是敏感性条件，不是显著性检验。

## 1. 来源与核对

- 计划 `configs/review_sensitivity_001.json` sha256 `504cf4e9a6b70140de137a4cdf7edd5564b22b1550f0d772909daf0e412aa09f`（与运行 manifest 记录一致）
- 网格汇总 `summary.json` sha256 `a8a73c2deab04c82e9fe1f195c4e514cfe6cedfdb1c9322641755aca784e3062`（与 manifest `output_sha256` 一致）；manifest sha256 `07114932440d61a1ef1b8c6d8c86a32a816e9817af0da1444732ebbfb40f140e`
- 逐行文件：manifest 记录 2717 个，本次重算 hash 并核对 2717 个，失败清单与汇总一致
- 运行标记：status=success, model_called=False, labels_read=False, human_gold=False, final_held_out_used=False
- 冻结参数复现：429 个文章×方法在冻结 target 下与 `paper_summary_002` 逐篇比对，不一致 0 个
- 共 2717 行，成功 2680 行，成功行无编辑对照全部为零（2680）
- 网格代码 sha256（manifest 记录）：`scripts/basic_length_sensitivity.py` `2ed01fa8c653…`，`scripts/chunking_pilot.py` `6c61ba0dd450…`，`scripts/dense_retrieval.py` `af16f2635117…`，`scripts/length_calibration.py` `568df8c78bb7…`，`scripts/paper_summary.py` `558ce778f740…`，`scripts/review_sensitivity.py` `8bb736e31e4c…`，`scripts/steadlith_adapter.py` `480b851278d3…`
- 渲染脚本 `scripts/review_sensitivity_report.py` sha256 `27d600fa9842d9bd4d78ec24c2af7d69fd80990467a66708ea437b240df30f11`

设计：每种方法 6 档 target（256, 304, 352, 400, 448, 496）；CDC 内部最大值等于 target、最小值为 target//2；块长门槛 1.15, 1.1, 1.05，指三法文档平衡中位块长的 max/min，旧版和新版都须满足；overlap 变体为 fixed 304 token、重叠 64 token；bootstrap 2000 次、seed 20260911，按原始文章重抽。

## 2. 分块失败（保留为 NA）

共 37 个失败，方法 {'steadlith_projected': 37}，错误类型 {'ValueError': 37}。未出现在下表的方法与组没有失败；overlap 变体失败 0 篇。

| 组 | 方法 | 256 | 304 | 352 | 400 | 448 | 496 | 至少一档失败的文章 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| diagnostic / zh | CDC | 3 | 0 | 0 | 0 | 0 | 0 | 3 |
| primary / zh | CDC | 15 | 6 | 4 | 4 | 3 | 2 | 15 |

因任一档失败而退出该组整套网格的文章：
- primary / zh：47/62 篇在全部档位成功；退出 15 篇：zhwiki-1149632, zhwiki-182419, zhwiki-185812, zhwiki-24386, zhwiki-32875, zhwiki-35698, zhwiki-43886, zhwiki-4723, zhwiki-631739, zhwiki-64902, zhwiki-68653, zhwiki-737878, zhwiki-89054, zhwiki-9342, zhwiki-97710
- primary / en：58/58 篇在全部档位成功；无退出
- diagnostic / zh：13/16 篇在全部档位成功；退出 3 篇：zhwiki-144880, zhwiki-18615, zhwiki-48695
- diagnostic / en：7/7 篇在全部档位成功；无退出

## 3. 各档平均重算比例（%，每组固定为全部档位都成功的文章）

**primary / zh（47 篇）**

| 方法 | 256 | 304 | 352 | 400 | 448 | 496 | 范围 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fixed | 65.2 | 67.1 | 67.2 | 69.6 | 69.6 | 70.8 | 65.2–70.8 |
| recursive | 46.6 | 49.6 | 50.6 | 56.8 | 61.3 | 58.6 | 46.6–61.3 |
| CDC | 47.8 | 50.5 | 56.1 | 60.6 | 61.6 | 62.6 | 47.8–62.6 |
| 新版中位块长 | 256/215/225 | 304/262/267 | 352/307/318 | 400/356/370.5 | 448/396/406 | 496/435.5/450 | fixed/recursive/CDC |

fixed 各档最小值高于 recursive 最大值：True；高于 CDC 最大值：True。

**primary / en（58 篇）**

| 方法 | 256 | 304 | 352 | 400 | 448 | 496 | 范围 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fixed | 56.5 | 57.4 | 58.7 | 60.2 | 59.3 | 60.0 | 56.5–60.2 |
| recursive | 33.0 | 36.6 | 38.3 | 37.9 | 46.2 | 46.6 | 33.0–46.6 |
| CDC | 41.1 | 41.1 | 42.8 | 43.3 | 43.8 | 44.5 | 41.1–44.5 |
| 新版中位块长 | 256/213/221 | 304/256.25/255 | 352/295.25/291.25 | 400/342/323.25 | 448/395/354 | 496/432.75/393.75 | fixed/recursive/CDC |

fixed 各档最小值高于 recursive 最大值：True；高于 CDC 最大值：True。

**diagnostic / zh（13 篇）**

| 方法 | 256 | 304 | 352 | 400 | 448 | 496 | 范围 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fixed | 66.1 | 66.0 | 65.6 | 67.2 | 68.7 | 70.7 | 65.6–70.7 |
| recursive | 48.2 | 48.9 | 56.1 | 59.1 | 62.1 | 63.2 | 48.2–63.2 |
| CDC | 52.2 | 55.8 | 55.7 | 54.5 | 64.3 | 66.8 | 52.2–66.8 |
| 新版中位块长 | 256/225/236 | 304/257/267 | 352/310/327 | 400/352/357 | 448/412/419 | 496/456/453 | fixed/recursive/CDC |

fixed 各档最小值高于 recursive 最大值：True；高于 CDC 最大值：False。

**diagnostic / en（7 篇）**

| 方法 | 256 | 304 | 352 | 400 | 448 | 496 | 范围 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fixed | 45.1 | 45.0 | 48.9 | 47.9 | 45.3 | 51.9 | 45.0–51.9 |
| recursive | 22.0 | 26.3 | 37.4 | 35.2 | 36.6 | 36.2 | 22.0–37.4 |
| CDC | 25.7 | 32.1 | 35.8 | 38.9 | 33.2 | 44.1 | 25.7–44.1 |
| 新版中位块长 | 256/221.5/207 | 304/244/241 | 352/284/291.5 | 400/357/314 | 448/363/341 | 496/452/403 | fixed/recursive/CDC |

fixed 各档最小值高于 recursive 最大值：True；高于 CDC 最大值：True。

## 4. 块长匹配门槛与配对差值

差值为百分点；“区间<0”指 fixed 对比（CDC−fixed、recursive−fixed）中 95% 区间上界小于零的个数。

| 组 | 门槛 | 条件数 | fixed 最高 | CDC−fixed | recursive−fixed | fixed 对比区间<0 | CDC−recursive | CDC−recursive 区间 >0 / <0 / 含零 |
| --- | --- | ---: | ---: | --- | --- | ---: | --- | --- |
| primary / zh | ≤1.15 | 15 | 15 | −16.6 to −6.6 | −16.4 to −5.9 | 29/30 | −0.7 to +5.5 | 6 / 0 / 9 |
| primary / zh | ≤1.1 | 7 | 7 | −14.7 to −6.6 | −16.4 to −8.3 | 14/14 | −0.7 to +5.5 | 3 / 0 / 4 |
| primary / zh | ≤1.05 | 4 | 4 | −14.7 to −7.1 | −16.4 to −8.3 | 8/8 | +0.3 to +5.5 | 2 / 0 / 2 |
| primary / en | ≤1.15 | 14 | 14 | −16.4 to −13.7 | −20.8 to −12.5 | 28/28 | −2.4 to +6.2 | 7 / 0 / 7 |
| primary / en | ≤1.1 | 6 | 6 | −15.7 to −14.2 | −20.8 to −13.6 | 12/12 | −2.2 to +6.0 | 4 / 0 / 2 |
| primary / en | ≤1.05 | 3 | 3 | −15.7 to −14.9 | −20.8 to −14.0 | 6/6 | −1.8 to +6.0 | 2 / 0 / 1 |
| diagnostic / zh | ≤1.15 | 14 | 14 | −13.9 to −1.8 | −17.9 to −5.1 | 7/28 | −4.6 to +6.9 | 1 / 0 / 13 |
| diagnostic / zh | ≤1.1 | 8 | 8 | −11.1 to −1.8 | −17.3 to −5.1 | 2/16 | −4.6 to +6.9 | 1 / 0 / 7 |
| diagnostic / zh | ≤1.05 | 4 | 4 | −11.1 to −1.8 | −17.3 to −5.1 | 2/8 | −4.6 to +6.9 | 1 / 0 / 3 |
| diagnostic / en | ≤1.15 | 10 | 10 | −15.7 to −1.3 | −18.8 to −7.7 | 7/20 | −3.4 to +8.8 | 0 / 0 / 10 |
| diagnostic / en | ≤1.1 | 2 | 2 | −15.7 to −15.7 | −13.7 to −12.3 | 3/4 | −3.4 to −2.1 | 0 / 0 / 2 |
| diagnostic / en | ≤1.05 | 1 | 1 | −15.7 to −15.7 | −13.7 to −13.7 | 1/2 | −2.1 to −2.1 | 0 / 0 / 1 |

主组两语言合计：≤1.15 共 29 个条件，fixed 对比区间<0 57/58，CDC−recursive 区间 >0 13、<0 0；≤1.1 共 13 个条件，fixed 对比区间<0 26/26，CDC−recursive 区间 >0 7、<0 0；≤1.05 共 7 个条件，fixed 对比区间<0 14/14，CDC−recursive 区间 >0 4、<0 0。

主组 ≤1.15 下区间未落在零以下的 fixed 对比：zh recursive minus fixed（fixed/recursive/CDC = 352/448/400）−5.9 [−13.6, +0.8]。

**主组 zh 的全部 ≤1.15 条件**

| fixed/rec/CDC target | 旧/新块长比 | 也满足 | fixed / rec / CDC (%) | CDC−fixed | recursive−fixed | CDC−recursive |
| --- | --- | --- | --- | --- | --- | --- |
| 256/304/304 | 1.041/1.043 | ≤1.1, ≤1.05 | 65.2 / 49.6 / 50.5 | −14.7 [−22.4, −8.0] | −15.6 [−23.3, −8.4] | +0.9 [−1.7, +3.7] |
| 304/352/304 | 1.148/1.150 | — | 67.1 / 50.6 / 50.5 | −16.6 [−23.9, −10.1] | −16.4 [−23.9, −9.6] | −0.2 [−5.5, +4.8] |
| 304/352/352 | 1.039/1.046 | ≤1.1, ≤1.05 | 67.1 / 50.6 / 56.1 | −10.9 [−17.6, −4.8] | −16.4 [−23.9, −9.6] | +5.5 [+1.4, +10.0] |
| 352/400/352 | 1.149/1.119 | — | 67.2 / 56.8 / 56.1 | −11.1 [−17.8, −5.1] | −10.3 [−17.8, −3.9] | −0.7 [−7.2, +5.5] |
| 352/400/400 | 1.045/1.053 | ≤1.1 | 67.2 / 56.8 / 60.6 | −6.6 [−13.4, −0.8] | −10.3 [−17.8, −3.9] | +3.7 [+1.1, +6.8] |
| 352/448/400 | 1.094/1.125 | — | 67.2 / 61.3 / 60.6 | −6.6 [−13.4, −0.8] | −5.9 [−13.6, +0.8] | −0.7 [−5.2, +4.2] |
| 400/400/400 | 1.102/1.124 | — | 69.6 / 56.8 / 60.6 | −9.0 [−15.4, −3.9] | −12.7 [−19.5, −6.7] | +3.7 [+1.1, +6.8] |
| 400/400/448 | 1.110/1.140 | — | 69.6 / 56.8 / 61.6 | −8.0 [−14.9, −2.1] | −12.7 [−19.5, −6.7] | +4.7 [−0.5, +9.4] |
| 400/448/400 | 1.087/1.080 | ≤1.1 | 69.6 / 61.3 / 60.6 | −9.0 [−15.4, −3.9] | −8.3 [−15.3, −2.4] | −0.7 [−5.2, +4.2] |
| 400/448/448 | 1.047/1.025 | ≤1.1, ≤1.05 | 69.6 / 61.3 / 61.6 | −8.0 [−14.9, −2.1] | −8.3 [−15.3, −2.4] | +0.3 [−2.1, +2.9] |
| 400/496/448 | 1.086/1.089 | ≤1.1 | 69.6 / 58.6 / 61.6 | −8.0 [−14.9, −2.1] | −10.9 [−18.0, −4.6] | +2.9 [−2.2, +7.9] |
| 400/496/496 | 1.116/1.125 | — | 69.6 / 58.6 / 62.6 | −7.0 [−13.5, −1.1] | −10.9 [−18.0, −4.6] | +3.9 [+1.1, +7.3] |
| 448/496/448 | 1.112/1.103 | — | 69.6 / 58.6 / 61.6 | −8.1 [−14.9, −2.1] | −11.0 [−17.5, −5.1] | +2.9 [−2.2, +7.9] |
| 448/496/496 | 1.031/1.033 | ≤1.1, ≤1.05 | 69.6 / 58.6 / 62.6 | −7.1 [−13.2, −1.6] | −11.0 [−17.5, −5.1] | +3.9 [+1.1, +7.3] |
| 496/496/496 | 1.142/1.139 | — | 70.8 / 58.6 / 62.6 | −8.2 [−14.9, −2.6] | −12.1 [−19.2, −5.9] | +3.9 [+1.1, +7.3] |

**主组 en 的全部 ≤1.15 条件**

| fixed/rec/CDC target | 旧/新块长比 | 也满足 | fixed / rec / CDC (%) | CDC−fixed | recursive−fixed | CDC−recursive |
| --- | --- | --- | --- | --- | --- | --- |
| 256/304/304 | 1.009/1.005 | ≤1.1, ≤1.05 | 56.5 / 36.6 / 41.1 | −15.3 [−22.0, −9.4] | −19.8 [−26.9, −13.3] | +4.5 [+0.3, +8.9] |
| 256/304/352 | 1.130/1.138 | — | 56.5 / 36.6 / 42.8 | −13.7 [−19.6, −8.2] | −19.8 [−26.9, −13.3] | +6.2 [+1.7, +10.6] |
| 304/352/352 | 1.059/1.044 | ≤1.1 | 57.4 / 38.3 / 42.8 | −14.7 [−20.5, −9.2] | −19.1 [−26.0, −12.9] | +4.5 [+0.3, +9.1] |
| 304/352/400 | 1.067/1.095 | ≤1.1 | 57.4 / 38.3 / 43.3 | −14.2 [−20.7, −8.4] | −19.1 [−26.0, −12.9] | +4.9 [+1.1, +8.9] |
| 304/400/400 | 1.125/1.125 | — | 57.4 / 37.9 / 43.3 | −14.2 [−20.7, −8.4] | −19.6 [−26.2, −13.2] | +5.4 [+1.0, +9.8] |
| 352/400/400 | 1.105/1.089 | — | 58.7 / 37.9 / 43.3 | −15.4 [−22.1, −9.3] | −20.8 [−27.4, −14.6] | +5.4 [+1.0, +9.8] |
| 352/400/448 | 1.042/1.035 | ≤1.1, ≤1.05 | 58.7 / 37.9 / 43.8 | −14.9 [−21.6, −8.1] | −20.8 [−27.4, −14.6] | +6.0 [+1.8, +10.1] |
| 352/448/448 | 1.117/1.122 | — | 58.7 / 46.2 / 43.8 | −14.9 [−21.6, −8.1] | −12.5 [−18.7, −6.9] | −2.4 [−7.8, +3.1] |
| 352/448/496 | 1.124/1.122 | — | 58.7 / 46.2 / 44.5 | −14.2 [−20.1, −8.4] | −12.5 [−18.7, −6.9] | −1.8 [−7.0, +2.9] |
| 400/448/448 | 1.123/1.130 | — | 60.2 / 46.2 / 43.8 | −16.4 [−23.4, −9.2] | −14.0 [−20.0, −8.5] | −2.4 [−7.8, +3.1] |
| 400/448/496 | 1.017/1.016 | ≤1.1, ≤1.05 | 60.2 / 46.2 / 44.5 | −15.7 [−21.8, −9.6] | −14.0 [−20.0, −8.5] | −1.8 [−7.0, +2.9] |
| 400/496/496 | 1.097/1.099 | ≤1.1 | 60.2 / 46.6 / 44.5 | −15.7 [−21.8, −9.6] | −13.6 [−19.9, −7.5] | −2.2 [−6.2, +2.0] |
| 448/448/496 | 1.139/1.138 | — | 59.3 / 46.2 / 44.5 | −14.8 [−20.8, −8.7] | −13.0 [−19.0, −7.7] | −1.8 [−7.0, +2.9] |
| 448/496/496 | 1.133/1.138 | — | 59.3 / 46.6 / 44.5 | −14.8 [−20.8, −8.7] | −12.6 [−19.1, −6.6] | −2.2 [−6.2, +2.0] |

## 5. CDC 与 recursive

主组两语言 ≤1.15 共 29 个条件中，CDC−recursive 区间在零以上 13 个（CDC 重算更多），在零以下 0 个。网格因此不支持“CDC 比 recursive 省”的说法；论文不对二者排序。

- primary / zh：≤1.15 共 15 个条件，CDC−recursive −0.7 to +5.5；区间 >0 6、<0 0、含零 9
- primary / en：≤1.15 共 14 个条件，CDC−recursive −2.4 to +6.2；区间 >0 7、<0 0、含零 7
- diagnostic / zh：≤1.15 共 14 个条件，CDC−recursive −4.6 to +6.9；区间 >0 1、<0 0、含零 13
- diagnostic / en：≤1.15 共 10 个条件，CDC−recursive −3.4 to +8.8；区间 >0 0、<0 0、含零 10

## 6. 来源疑点诊断组

诊断组单列，不与主组合并。≤1.15 共 24 个条件，fixed 最高 24 个；fixed 对比区间落在零以下 14/48，含零 34。

- zh：13/16 篇；≤1.15 共 14 个条件，fixed 最高 14，fixed 对比区间<0 7/28；fixed 最小值高于 recursive / CDC 最大值：True / False
- en：7/7 篇；≤1.15 共 10 个条件，fixed 最高 10，fixed 对比区间<0 7/20；fixed 最小值高于 recursive / CDC 最大值：True / True

## 7. 重叠窗口（fixed 304 token、重叠 64 token，只测成本）

overlap−fixed 与两倍率在 fixed 成功的全部文章上计算；recursive / CDC 对 overlap 的差值只用三法冻结参数都成功的文章。倍率为 overlap 与非重叠 fixed 的完整新版输入、重算输入 token 总和之比。

| 组 | 篇数 | fixed (%) | overlap (%) | overlap−fixed | 完整输入倍率 | 重算输入倍率 | recursive−overlap | CDC−overlap |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
| primary / zh | 62/62 | 67.1 | 68.1 | +1.0 [−0.5, +2.5] | 1.242 | 1.256 | −14.0 [−20.8, −7.6] (n=58) | −15.7 [−22.4, −9.4] (n=58) |
| primary / en | 58/58 | 57.4 | 57.0 | −0.4 [−2.1, +1.1] | 1.255 | 1.238 | −19.2 [−25.9, −12.5] (n=58) | −14.2 [−20.3, −8.7] (n=58) |
| diagnostic / zh | 16/16 | 70.8 | 72.3 | +1.4 [−1.8, +5.0] | 1.247 | 1.253 | −9.9 [−20.4, −2.0] (n=16) | −11.6 [−20.7, −3.6] (n=16) |
| diagnostic / en | 7/7 | 45.0 | 46.4 | +1.3 [−2.3, +5.4] | 1.249 | 1.271 | −11.1 [−36.2, +6.1] (n=7) | −10.5 [−26.4, +1.5] (n=7) |

## 8. 解释限制

- Cost only: recompute fraction under byte-identical reuse; no embedding model, retrieval or label was used.
- Bootstrap intervals are computed per condition over articles; conditions share articles and targets, are not independent, and no multiplicity correction is applied. They are sensitivity conditions, not significance tests.
- A group's grid uses only articles that succeeded for every chunker at every target; Chinese articles on which CDC failed at any target are excluded from the whole grid of their group, and the failures stay NA.
- Targets were not retuned on these results; the frozen parameters and frozen tables are unchanged.
- The overlap variant changes only fixed-size chunking (64-token overlap at the frozen 304-token target); recursive and CDC stay at their frozen settings.
- Primary and source-diagnostic cohorts are reported separately and are never pooled.

## 9. 正文与回复信引用的数值

数值为百分点或百分比（由原始比例直接四舍五入到一位小数）；来源键指向 `summary.json`、计划或本报告 JSON。

| id | 数值 | 来源键 | 使用位置 |
| --- | --- | --- | --- |
| `targets` | 256–496, 6 targets | `plan.sensitivity.targets` | abstract, paper §V Length settings, response intro, response R2-1 |
| `target_triples` | 216 per group | `len(summary.groups[].all_triples)` | response R2-1 |
| `articles` | 143 | `len(summary.groups[].attempted_document_ids), summed` | response intro |
| `frozen_reproduction` | 429 checked, 0 mismatches | `summary.frozen_reproduction` | response intro, response R2-1 |
| `zh_excluded` | 15 | `summary.groups[cohort=primary,language=zh].sweep_excluded_document_ids (count)` | paper §V Length settings, response R2-1 |
| `zh_common` | 47/62 | `summary.groups[cohort=primary,language=zh].sweep_common_document_ids (count)` | paper §V Length settings, response R2-1 |
| `en_common` | 58/58 | `summary.groups[cohort=primary,language=en].sweep_common_document_ids (count)` | response R2-1 |
| `primary_zh_fixed_range` | 65.2–70.8 | `summary.groups[cohort=primary,language=zh].recompute_range_over_targets.fixed` | paper §V Length settings, response R2-1 |
| `primary_zh_recursive_max` | 61.3 | `summary.groups[cohort=primary,language=zh].recompute_range_over_targets.recursive[1]` | paper §V Length settings, response R2-1 |
| `primary_zh_cdc_max` | 62.6 | `summary.groups[cohort=primary,language=zh].recompute_range_over_targets.steadlith_projected[1]` | paper §V Length settings, response R2-1 |
| `primary_zh_fixed_min_above_max` | recursive: True, CDC: True | `summary.groups[cohort=primary,language=zh].fixed_minimum_above_maximum` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.15_conditions` | 15 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].conditions` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.15_fixed_highest` | 15/15 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].fixed_highest / conditions` | abstract, paper §V Length settings, conclusion, response R2-1 |
| `primary_zh_gate1.15_fixed_ci_below_zero` | 29/30 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_zh_gate1.15_cdc_minus_fixed` | −16.6 to −6.6 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].cdc_minus_fixed_range` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.15_recursive_minus_fixed` | −16.4 to −5.9 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].recursive_minus_fixed_range` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.15_cdc_minus_recursive` | −0.7 to +5.5 | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].cdc_minus_recursive_range` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.1_conditions` | 7 | `summary.groups[cohort=primary,language=zh].gates[gate=1.1].conditions` | response R2-1 |
| `primary_zh_gate1.1_fixed_highest` | 7/7 | `summary.groups[cohort=primary,language=zh].gates[gate=1.1].fixed_highest / conditions` | response R2-1 |
| `primary_zh_gate1.1_fixed_ci_below_zero` | 14/14 | `summary.groups[cohort=primary,language=zh].gates[gate=1.1].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_zh_gate1.05_conditions` | 4 | `summary.groups[cohort=primary,language=zh].gates[gate=1.05].conditions` | response R2-1 |
| `primary_zh_gate1.05_fixed_highest` | 4/4 | `summary.groups[cohort=primary,language=zh].gates[gate=1.05].fixed_highest / conditions` | response R2-1 |
| `primary_zh_gate1.05_fixed_ci_below_zero` | 8/8 | `summary.groups[cohort=primary,language=zh].gates[gate=1.05].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_zh_gate1.05_cdc_minus_fixed` | −14.7 to −7.1 | `summary.groups[cohort=primary,language=zh].gates[gate=1.05].cdc_minus_fixed_range` | response R2-1 |
| `primary_zh_gate1.05_recursive_minus_fixed` | −16.4 to −8.3 | `summary.groups[cohort=primary,language=zh].gates[gate=1.05].recursive_minus_fixed_range` | response R2-1 |
| `primary_en_fixed_range` | 56.5–60.2 | `summary.groups[cohort=primary,language=en].recompute_range_over_targets.fixed` | paper §V Length settings, response R2-1 |
| `primary_en_recursive_max` | 46.6 | `summary.groups[cohort=primary,language=en].recompute_range_over_targets.recursive[1]` | paper §V Length settings, response R2-1 |
| `primary_en_cdc_max` | 44.5 | `summary.groups[cohort=primary,language=en].recompute_range_over_targets.steadlith_projected[1]` | paper §V Length settings, response R2-1 |
| `primary_en_fixed_min_above_max` | recursive: True, CDC: True | `summary.groups[cohort=primary,language=en].fixed_minimum_above_maximum` | paper §V Length settings, response R2-1 |
| `primary_en_gate1.15_conditions` | 14 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].conditions` | paper §V Length settings, response R2-1 |
| `primary_en_gate1.15_fixed_highest` | 14/14 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].fixed_highest / conditions` | abstract, paper §V Length settings, conclusion, response R2-1 |
| `primary_en_gate1.15_fixed_ci_below_zero` | 28/28 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_en_gate1.15_cdc_minus_fixed` | −16.4 to −13.7 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].cdc_minus_fixed_range` | paper §V Length settings, response R2-1 |
| `primary_en_gate1.15_recursive_minus_fixed` | −20.8 to −12.5 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].recursive_minus_fixed_range` | paper §V Length settings, response R2-1 |
| `primary_en_gate1.15_cdc_minus_recursive` | −2.4 to +6.2 | `summary.groups[cohort=primary,language=en].gates[gate=1.15].cdc_minus_recursive_range` | paper §V Length settings, response R2-1 |
| `primary_en_gate1.1_conditions` | 6 | `summary.groups[cohort=primary,language=en].gates[gate=1.1].conditions` | response R2-1 |
| `primary_en_gate1.1_fixed_highest` | 6/6 | `summary.groups[cohort=primary,language=en].gates[gate=1.1].fixed_highest / conditions` | response R2-1 |
| `primary_en_gate1.1_fixed_ci_below_zero` | 12/12 | `summary.groups[cohort=primary,language=en].gates[gate=1.1].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_en_gate1.05_conditions` | 3 | `summary.groups[cohort=primary,language=en].gates[gate=1.05].conditions` | response R2-1 |
| `primary_en_gate1.05_fixed_highest` | 3/3 | `summary.groups[cohort=primary,language=en].gates[gate=1.05].fixed_highest / conditions` | response R2-1 |
| `primary_en_gate1.05_fixed_ci_below_zero` | 6/6 | `summary.groups[cohort=primary,language=en].gates[gate=1.05].fixed_contrasts_with_ci_below_zero / fixed_contrasts` | response R2-1 |
| `primary_en_gate1.05_cdc_minus_fixed` | −15.7 to −14.9 | `summary.groups[cohort=primary,language=en].gates[gate=1.05].cdc_minus_fixed_range` | response R2-1 |
| `primary_en_gate1.05_recursive_minus_fixed` | −20.8 to −14.0 | `summary.groups[cohort=primary,language=en].gates[gate=1.05].recursive_minus_fixed_range` | response R2-1 |
| `primary_gate1.15_fixed_ci_below_zero` | 57 of 58 | `primary_totals['1.15'] (sum over zh, en of gates[gate=1.15].fixed_contrasts_with_ci_below_zero)` | paper §V Length settings, response R2-1 |
| `primary_gate1.1_fixed_ci_below_zero` | 26 of 26 | `primary_totals['1.1'] (sum over zh, en of gates[gate=1.1].fixed_contrasts_with_ci_below_zero)` | paper §V Length settings, response R2-1 |
| `primary_gate1.05_fixed_ci_below_zero` | 14 of 14 | `primary_totals['1.05'] (sum over zh, en of gates[gate=1.05].fixed_contrasts_with_ci_below_zero)` | paper §V Length settings, response R2-1 |
| `primary_gate1.15_cdc_minus_recursive_ci` | 13 of 29 above zero, 0 below | `primary_totals['1.15'].cdc_minus_recursive_ci_above_zero / _below_zero / conditions` | paper §V Length settings, response R2-1 |
| `primary_zh_gate1.15_exception` | recursive minus fixed at 352/448/400: −5.9 [−13.6, +0.8] | `summary.groups[cohort=primary,language=zh].gates[gate=1.15].triples[targets].paired` | response R2-1 |
| `primary_en_recursive_frozen_step_up` | 37.9 at 400, 46.2 at 448 | `summary.groups[cohort=primary,language=en].per_setting[method=recursive,target=400|448].mean_recompute_fraction` | paper §V Length settings |
| `diagnostic_zh_common` | 13/16 | `summary.groups[cohort=diagnostic,language=zh].sweep_common_document_ids (count)` | response R2-1 |
| `diagnostic_zh_gate1.15` | fixed highest 14/14; fixed contrasts with interval below zero 7/28 | `summary.groups[cohort=diagnostic,language=zh].gates[gate=1.15]` | response R2-1 |
| `diagnostic_en_common` | 7/7 | `summary.groups[cohort=diagnostic,language=en].sweep_common_document_ids (count)` | response R2-1 |
| `diagnostic_en_gate1.15` | fixed highest 10/10; fixed contrasts with interval below zero 7/20 | `summary.groups[cohort=diagnostic,language=en].gates[gate=1.15]` | response R2-1 |
| `overlap_zh_minus_fixed` | +1.0 [−0.5, +2.5] | `summary.overlap[cohort=primary,language=zh].paired['overlap minus fixed']` | paper §VII Limitations (mean; interval only as 'including zero'), response R1-d |
| `overlap_zh_input_ratios` | full +24%, recomputed +26% | `summary.overlap[cohort=primary,language=zh].full_new_input_ratio_overlap_vs_fixed / miss_input_ratio_overlap_vs_fixed` | response R1-d |
| `overlap_zh_recursive_minus_overlap` | −14.0 [−20.8, −7.6] | `summary.overlap[cohort=primary,language=zh].paired['recursive minus overlap']` | response R1-d |
| `overlap_zh_cdc_minus_overlap` | −15.7 [−22.4, −9.4] | `summary.overlap[cohort=primary,language=zh].paired['steadlith_projected minus overlap']` | response R1-d |
| `overlap_en_minus_fixed` | −0.4 [−2.1, +1.1] | `summary.overlap[cohort=primary,language=en].paired['overlap minus fixed']` | paper §VII Limitations (mean; interval only as 'including zero'), response R1-d |
| `overlap_en_input_ratios` | full +25%, recomputed +24% | `summary.overlap[cohort=primary,language=en].full_new_input_ratio_overlap_vs_fixed / miss_input_ratio_overlap_vs_fixed` | response R1-d |
| `overlap_en_recursive_minus_overlap` | −19.2 [−25.9, −12.5] | `summary.overlap[cohort=primary,language=en].paired['recursive minus overlap']` | response R1-d |
| `overlap_en_cdc_minus_overlap` | −14.2 [−20.3, −8.7] | `summary.overlap[cohort=primary,language=en].paired['steadlith_projected minus overlap']` | response R1-d |
| `overlap_primary_input_growth_pct` | 24–26% | `overlap[cohort=primary].*_ratio_overlap_vs_fixed (min, max)` | paper §VII Limitations |
| `overlap_primary_content_aware_gap` | 14.0–19.2 | `overlap[cohort=primary].paired['recursive|steadlith_projected minus overlap'].mean (negated, min, max)` | paper §VII Limitations, response R1-d |
| `overlap_setting` | 64-token overlap, 304-token target | `plan.overlap` | paper §VII Limitations, response intro, response R1-d |
| `cdc_failures_primary_zh` | 256: 15, 304: 6, 352: 4, 400: 4, 448: 3, 496: 2 | `failures (counted by cohort, language, target)` | response R1-c |
| `cdc_failures_primary_en` | 256: 0, 304: 0, 352: 0, 400: 0, 448: 0, 496: 0 | `failures (counted by cohort, language, target)` | response R1-c |
| `cdc_failures_diagnostic_zh` | 256: 3, 304: 0, 352: 0, 400: 0, 448: 0, 496: 0 | `failures (counted by cohort, language, target)` | response R1-c |
| `cdc_failures_diagnostic_en` | 256: 0, 304: 0, 352: 0, 400: 0, 448: 0, 496: 0 | `failures (counted by cohort, language, target)` | response R1-c |
| `failure_methods` | CDC only | `failures (counted by method)` | response R1-c |
