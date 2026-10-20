# 审稿修订重叠检索报告 002

计划 `configs/review_sensitivity_002.json`（sha256 `ac4f4f2db537…`）。本报告只读 M4 上的检索汇总（`runs/review_sensitivity_retrieval_002_summary.json`，sha256 `9601821e1814…`）、开发机准备的分块目录（index sha256 `06abb7966b57…`）和冻结的 `paper_summary_002`：不调用模型、不重新分块、不改标签。fixed 304 token 窗口与前一窗口共享 32 或 64 token；recursive、CDC 为冻结设置。与非重叠 fixed 的比较在同一批文章上配对（bootstrap 2000 次，seed 20260911，按原始文章重抽）。预算 2048 输入 token，重叠文本每次打包都计入。

## 1. 环境检查

- `fixed_overlap_32`：recursive 与 CDC 的 236 行检索结果与冻结逐标签找回率不一致 0 处；分块失败 4 行（zhwiki-24386/CDC, zhwiki-43886/CDC, zhwiki-631739/CDC, zhwiki-97710/CDC）。
- `fixed_overlap_64`：recursive 与 CDC 的 236 行检索结果与冻结逐标签找回率不一致 0 处；分块失败 4 行（zhwiki-24386/CDC, zhwiki-43886/CDC, zhwiki-631739/CDC, zhwiki-97710/CDC）。

## 2. 重叠 fixed 对非重叠 fixed（共同成功池，配对）

| 条件 | 语言 | 篇数 | 找回率 重叠 / 非重叠 (%) | 找回率差 [95% CI] | 找回率下降/上升的文章 | 重算 重叠 / 非重叠 (%) | 重算差 [95% CI] | 完整输入倍率 | 重算输入倍率 |
| --- | --- | ---: | --- | --- | --- | --- | --- | ---: | ---: |
| fixed_overlap_32 | 中文 | 58 | 96.6 / 97.4 | -0.9 [-4.3, +1.7] | 2 / 1 | 68.4 / 68.4 | +0.0 [-1.4, +1.4] | 1.106 | 1.104 |
| fixed_overlap_32 | 英文 | 58 | 93.7 / 96.7 | -3.0 [-7.8, +0.7] | 5 / 1 | 57.3 / 57.4 | -0.2 [-1.3, +0.9] | 1.112 | 1.107 |
| fixed_overlap_64 | 中文 | 58 | 97.4 / 97.4 | +0.0 [-2.6, +2.6] | 1 / 1 | 69.7 / 68.4 | +1.3 [-0.4, +2.9] | 1.242 | 1.256 |
| fixed_overlap_64 | 英文 | 58 | 92.8 / 96.7 | -3.9 [-7.2, -1.1] | 6 / 0 | 57.0 / 57.4 | -0.4 [-2.1, +1.1] | 1.255 | 1.238 |

倍率在该语言 fixed 成功的全部主组文章上按 token 总和计算（中文 62、英文 58）。

## 3. 同一条件内三法的配对差（百分点）

| 条件 | 语言 | 对比 | Δ重算 [95% CI] | Δ找回率 [95% CI] |
| --- | --- | --- | --- | --- |
| fixed_overlap_32 | 中文 | recursive minus fixed+overlap | -12.7 [-19.7, -6.4] | +1.7 [-1.7, +5.2] |
| fixed_overlap_32 | 中文 | CDC minus fixed+overlap | -14.4 [-21.4, -7.8] | +1.7 [-1.7, +5.2] |
| fixed_overlap_32 | 中文 | CDC minus recursive | -1.7 [-6.8, +3.7] | +0.0 [-2.6, +2.6] |
| fixed_overlap_32 | 英文 | recursive minus fixed+overlap | -19.4 [-26.2, -13.0] | +3.2 [+0.0, +7.8] |
| fixed_overlap_32 | 英文 | CDC minus fixed+overlap | -14.5 [-20.5, -9.0] | +1.3 [-2.4, +6.2] |
| fixed_overlap_32 | 英文 | CDC minus recursive | +4.9 [+0.9, +9.4] | -1.9 [-4.5, +0.0] |
| fixed_overlap_64 | 中文 | recursive minus fixed+overlap | -14.0 [-20.8, -7.6] | +0.9 [-1.7, +4.3] |
| fixed_overlap_64 | 中文 | CDC minus fixed+overlap | -15.7 [-22.4, -9.4] | +0.9 [-1.7, +4.3] |
| fixed_overlap_64 | 中文 | CDC minus recursive | -1.7 [-6.8, +3.7] | +0.0 [-2.6, +2.6] |
| fixed_overlap_64 | 英文 | recursive minus fixed+overlap | -19.2 [-25.9, -12.5] | +4.0 [+0.9, +8.0] |
| fixed_overlap_64 | 英文 | CDC minus fixed+overlap | -14.2 [-20.3, -8.7] | +2.2 [-0.6, +5.3] |
| fixed_overlap_64 | 英文 | CDC minus recursive | +4.9 [+0.9, +9.4] | -1.9 [-4.5, +0.0] |

## 4. 各法均值（共同成功池 58/58 篇）

| 条件 | 语言 | 方法 | 重算 (%) | 找回率 (%) | 新版中位块长 |
| --- | --- | --- | ---: | ---: | ---: |
| fixed_overlap_32 | 中文 | fixed | 68.4 | 96.6 | 304 |
| fixed_overlap_32 | 中文 | recursive | 55.7 | 98.3 | 356 |
| fixed_overlap_32 | 中文 | CDC | 54.0 | 98.3 | 314 |
| fixed_overlap_32 | 英文 | fixed | 57.3 | 93.7 | 304 |
| fixed_overlap_32 | 英文 | recursive | 37.9 | 96.8 | 342 |
| fixed_overlap_32 | 英文 | CDC | 42.8 | 95.0 | 291 |
| fixed_overlap_64 | 中文 | fixed | 69.7 | 97.4 | 304 |
| fixed_overlap_64 | 中文 | recursive | 55.7 | 98.3 | 356 |
| fixed_overlap_64 | 中文 | CDC | 54.0 | 98.3 | 314 |
| fixed_overlap_64 | 英文 | fixed | 57.0 | 92.8 | 304 |
| fixed_overlap_64 | 英文 | recursive | 37.9 | 96.8 | 342 |
| fixed_overlap_64 | 英文 | CDC | 42.8 | 95.0 | 291 |

## 5. 解释限制

- 只改 fixed 的重叠；recursive 与 CDC 的行是冻结结果的重放，用作环境检查。
- 预算按打包进上下文的输入 token 计，重叠文本重复计入；没有采用去重 token 预算这一替代口径。
- 区间是开发样本上的敏感性区间，各条件共享文章，不是显著性检验；不据此选择重叠值。
