# Steadlith 接入评估 001

后续状态（2026-09-08）：本文保留最初静态评估。来源投影适配已初跑，结果与超限失败见[覆盖测试报告](../reports/revision_coverage_001.md)，不能再把“尚未运行”当作当前状态。

2026-09-08。结论：**可继续做适配验证，但不能原样接入后就与现有两种方法比较。** 本次是固定源码的静态评估，没有安装软件、执行分块或复现作者基准，也没有获得 CDC 的成本或质量结果。

核查版本为 [`74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c`](https://github.com/satwiksps/steadlith/tree/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c)，包声明版本 1.0.1、Apache-2.0 许可。已保存 14 份一手源码/文档/许可的 URL 和 SHA-256，见[来源清单](../manifests/steadlith_assessment_001.json)。这是评估版本，尚不是通过测试的实验依赖锁；第三方内容只存本地忽略目录。

## 已确认的接口与差异

`chunk_text(text, params, token_counter, tokenizer_id)` 可接受当前文本，输出块内容及原文字符位置，不需要对齐标签或问题答案。分块函数本身按词序列上的滚动指纹选择切点，支持最小/最大长度和强制切点，默认关闭贴近句段边界的选项。[分块实现](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/src/steadlith/chunk/cdc.py) · [参数](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/src/steadlith/chunk/params.py)

需要处理三处差异：

1. **输出会改变原文形式。** 它把空白合成单空格或段落标记，并逐词做 NFC 字符规范化。返回的原文位置从首词到末词，不包含块间和文首尾的全部空白。直接拼接原生块无法满足现有“原文一字不漏”的规则。[词流与来源位置](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/src/steadlith/chunk/stream.py)
2. **默认文字量不是模型实际处理量。** 默认一词计一个 token；即便传入模型计数函数，也是逐词计算后相加，不是把完整原文块送入 tokenizer 重新计算。因此 `max_tokens=512` 不能直接证明完整输入符合我们的 512-token 内容预算。单词本身超上限时，源码明确报错。[计数与超长词处理](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/src/steadlith/chunk/stream.py)
3. **内部块身份不能代替统一缓存。** 其 hash 包含规范化后的块文本、分块器/参数/规范化版本；本项目要求完整模型输入与模型配置相同，并限定同文档上一版本缓存。内部统计不能直接当作我们的复用结果。[块身份调用](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/src/steadlith/chunk/cdc.py) · [本项目计量规则](metric_definitions.md)

依赖声明为 Python ≥3.10、rich，以及 Python <3.11 时的 tomli；OpenAI 和 sentence-transformers 为可选依赖。本项目 Python 3.12 满足声明条件，但本次未安装或验证实际导入链。后续只调用分块接口，不运行其索引、模型和生产缓存流程。[依赖声明](https://github.com/satwiksps/steadlith/blob/74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c/pyproject.toml)

## 下一步的适配方案与验收

由代码侧实现和验证，不需要用户决定这些细节：

- 保留上游选出的词边界，使用其原文位置回切未经改写的正文。候选规则为把块间空白归到左块，文首/文尾空白归首/尾块；拼接后必须逐字符等于共同输入。命名为“Steadlith 切点 + 原文输出适配”，不称为完整复现上游原生流程。
- 传入固定 tokenizer 身份供上游计算切点，再用固定 BGE-M3 tokenizer 对每个**完整原文输出块**重新计数。超出统一内容预算的配置显式失败并保留失败记录，不截断、不静默增加自造切点。参数只能在独立校准文档上调整；比较样本仍先冻结再看方法结果。
- 缓存与实际输入量由同一个评测程序计算。空输入、纯空白、重复段落、无编辑、单处插入/删除、组合字符、超长词、完整覆盖及实际块长均需通过；原生输出变化另留记录。
- 若这些约束无法同时满足，保留阻碍和失败，再按协议考虑另一已有实现。不能因成本不占优就换方法。

以上是待实现的适配方案；尚未冻结实验参数，不能报告 CDC 优劣。KARA 的运行接入、长度约束和依赖验证仍待完成，已有接口审计见[基线计划](baseline_plan.md#3-kara-接入注意点)。本次没有用 Steadlith 的静态评估替代 KARA 评估或实测。
