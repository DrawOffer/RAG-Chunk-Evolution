# 审稿意见复核分析 001

只读冻结的 `paper_summary_002`、标签抽查报告，以及与 `basic_experiments_001` 记录 hash 一致的块长网格；不调用模型、不重跑分块或检索、不修改标签。插补值是敏感性情景，不是测量结果。

## 1. CDC 成功率与失败插补（审稿人 1c、2-2）

- primary / zh：fixed 62/62, recursive 62/62, steadlith_projected 58/62
- primary / en：fixed 58/58, recursive 58/58, steadlith_projected 58/58
- diagnostic / zh：fixed 16/16, recursive 16/16, steadlith_projected 16/16
- diagnostic / en：fixed 7/7, recursive 7/7, steadlith_projected 7/7

失败的 4 篇中文文章在 fixed / recursive 下平均重算 48.32% / 46.83%，其余 58 篇为 68.4% / 55.73%；两基线在这 4 篇上的找回率均为 1。

| 规则 | 篇数 | CDC 均值 | CDC−fixed [95% CI] | CDC−recursive [95% CI] |
| --- | ---: | ---: | ---: | ---: |
| exclude_failures | 58 | 54.04 | -14.36 [-21.47, -7.94] | -1.69 [-6.81, 3.72] |
| full_recomputation | 62 | 57.01 | -10.1 [-17.93, -2.72] | 1.85 [-4.06, 8.07] |
| mean_of_successful_chinese_cdc | 62 | 54.04 | -13.06 [-19.76, -6.76] | -1.11 [-6.59, 4.18] |
| size_band_mean_of_successful_chinese_cdc | 62 | 54.33 | -12.78 [-19.41, -6.59] | -0.83 [-6.08, 4.41] |
| same_article_recursive | 62 | 53.58 | -13.53 [-19.85, -7.42] | -1.58 [-6.68, 3.47] |
| same_article_fixed | 62 | 53.67 | -13.43 [-19.82, -7.29] | -1.48 [-6.65, 3.65] |
| same_article_max_of_baselines | 62 | 53.81 | -13.29 [-19.62, -7.22] | -1.35 [-6.51, 3.78] |

## 2. 更严格的块长匹配（审稿人 2-1）

**网格 primary_ai_consistent / en（12 篇）**：各方法在 6 档参数上的重算范围 fixed 67.44–75.11%，recursive 34.09–61.93%，steadlith_projected 46.41–56.46%
- 新旧版块长比 ≤1.15：10 组；CDC−fixed -24.61 至 -10.97，recursive−fixed -29.21 至 -9.99 个百分点；fixed 最高 10 组，高于 recursive 10 组
- 新旧版块长比 ≤1.1：5 组；CDC−fixed -24.61 至 -10.97，recursive−fixed -29.21 至 -13.59 个百分点；fixed 最高 5 组，高于 recursive 5 组
- 新旧版块长比 ≤1.05：2 组；CDC−fixed -24.61 至 -22.72，recursive−fixed -29.21 至 -28.14 个百分点；fixed 最高 2 组，高于 recursive 2 组

**网格 primary_ai_consistent / zh（5 篇）**：各方法在 6 档参数上的重算范围 fixed 47.68–56.83%，recursive 32.84–43.73%，steadlith_projected 27.77–50.65%
- 新旧版块长比 ≤1.15：18 组；CDC−fixed -12.32 至 2.97，recursive−fixed -13.08 至 -3.95 个百分点；fixed 最高 14 组，高于 recursive 18 组
- 新旧版块长比 ≤1.1：7 组；CDC−fixed -12.32 至 2.97，recursive−fixed -13.08 至 -3.95 个百分点；fixed 最高 3 组，高于 recursive 7 组
- 新旧版块长比 ≤1.05：1 组；CDC−fixed -3.91 至 -3.91，recursive−fixed -13.08 至 -13.08 个百分点；fixed 最高 1 组，高于 recursive 1 组

**网格 source_uncertain_diagnostic / zh（4 篇）**：各方法在 6 档参数上的重算范围 fixed 53.29–61.26%，recursive 39.84–61.89%，steadlith_projected 40.29–60.21%
- 新旧版块长比 ≤1.15：13 组；CDC−fixed -13.0 至 3.11，recursive−fixed -14.38 至 6.51 个百分点；fixed 最高 9 组，高于 recursive 10 组
- 新旧版块长比 ≤1.1：6 组；CDC−fixed -13.0 至 -1.04，recursive−fixed -14.38 至 6.51 个百分点；fixed 最高 5 组，高于 recursive 5 组
- 新旧版块长比 ≤1.05：2 组；CDC−fixed -1.42 至 -1.04，recursive−fixed -6.1 至 6.51 个百分点；fixed 最高 1 组，高于 recursive 1 组

**主组逐篇 zh（事后按逐篇新版中位块长筛选）**：最长方法 {'recursive': 51, 'steadlith_projected': 7}；最短方法 {'fixed': 37, 'steadlith_projected': 19, 'recursive': 2}
- 比值 ≤不限：58 篇；CDC−fixed -14.36 [-21.47, -7.94]，recursive−fixed -12.67 [-19.7, -6.19]
- 比值 ≤1.15：22 篇；CDC−fixed -20.33 [-33.42, -7.32]，recursive−fixed -17.41 [-31.02, -5.08]
- 比值 ≤1.1：10 篇；CDC−fixed -9.82 [-29.07, 3.91]，recursive−fixed -7.76 [-28.04, 7.44]
- 比值 ≤1.05：1 篇，不足 3 篇不给区间

**主组逐篇 en（事后按逐篇新版中位块长筛选）**：最长方法 {'recursive': 50, 'fixed': 3, 'steadlith_projected': 5}；最短方法 {'steadlith_projected': 39, 'fixed': 17, 'recursive': 2}
- 比值 ≤不限：58 篇；CDC−fixed -14.65 [-20.52, -9.2]，recursive−fixed -19.57 [-26.17, -13.23]
- 比值 ≤1.15：23 篇；CDC−fixed -10.78 [-17.76, -4.64]，recursive−fixed -17.32 [-26.49, -8.7]
- 比值 ≤1.1：12 篇；CDC−fixed -5.11 [-12.43, 1.15]，recursive−fixed -10.53 [-19.43, -2.77]
- 比值 ≤1.05：4 篇；CDC−fixed -11.28 [-22.52, -0.04]，recursive−fixed -13.87 [-27.6, -0.13]

## 3. 递归切分规则的实际触发（审稿人 1b）

- zh：24 个版本、1473 个块，其中 4 个超过 400；块内句末标点 1316 个，后接空白 144 个；202 个递归块中 198 个在块边界结束；单换行 0 处；与冻结 hash 一致的版本 22/24
- en：24 个版本、1834 个块，其中 6 个超过 400；块内句末标点 2722 个，后接空白 2399 个；364 个递归块中 357 个在块边界结束；单换行 0 处；与冻结 hash 一致的版本 24/24

## 4. 标签误差的影响范围（审稿人 2-3）

- zh：58 篇共同成功文章中 54 篇三法全部找回；三法找回率不同的文章 3 篇；三法相同但未全找回 1 篇；单个标签占语言均值 0.43–1.72 个百分点
- en：58 篇共同成功文章中 51 篇三法全部找回；三法找回率不同的文章 5 篇；三法相同但未全找回 2 篇；单个标签占语言均值 0.43–1.72 个百分点
- 抽查合计 60 项：同意 57、不同意 3、不确定 0；不同意项中 3 项是不可回答标签。

单标注者标签没有标注者间一致性；抽查只报告一致率，不改标签、不重跑检索。
