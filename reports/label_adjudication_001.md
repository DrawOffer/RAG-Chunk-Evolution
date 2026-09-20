# 三条人工异议裁决与重评分 001

2026-09-20。三条已记录的人工异议现已闭合到新版评分输入；历史标签、检索运行和 `paper_summary_002` 均未覆盖。

| 标签 | 最终裁决 | 依据与处理 | 共同成功池评分 |
| --- | --- | --- | --- |
| `enwiki-81036:supplement-q1:v1` | 改为可回答 | 旧版同时包含美国 24 英寸标准尺寸，以及塑料/不锈钢内腔和不锈钢的具体优势；绑定两段原文坐标 | fixed / recursive / CDC 均为 1 |
| `zhwiki-2107:supplement-q1:v1` | 仍为不可回答 | 旧版已有植物园和动物园，但没有钱币与集邮，不能充分回答同时询问四类的组合问题；原“这些类别均不存在”的理由已纠正 | 三法均为 NA，理由改为 `adjudicated_unanswerable` |
| `zhwiki-132000:supplement-q1:v1` | 改为可回答 | 旧版关于医疗事故、医生工作时间过长和病床有限的内容足以回答医院管理常见问题；绑定一组连续原文坐标 | fixed / recursive / CDC 均为 1 |

裁决计划为 `configs/label_adjudication_001.json`。其中包含原文版本 hash、字符坐标及每段证据文本的 SHA-256；执行脚本会拒绝来源、旧标签或证据文本发生漂移。新版问题和评分结果分别保存在：

- `runs/supplement_retrieval_001_primary_adjudicated_001`；
- `runs/supplement_retrieval_005_primary_adjudicated_001`。

脚本只使用冻结检索结果中已经保存的完整 packed chunk 及其原文坐标重新判断 evidence coverage。查询、向量、排序、2048-token 预算和装包结果均未改变，因此没有重新编码，也没有把新证据用于检索。两条新增可评分标签在三个方法下都完整命中。

共同成功池仍为 464 个潜在版本标签，可评分分母由 330 增至 332：中文由 153 增至 154，英文由 177 增至 178。由于两个新增标签在三个方法下均为 1，受影响文章重算后的文档均值仍为 1，语言宏平均 recall、配对差值和 bootstrap 区间与 `paper_summary_002` 数值一致。新版可追溯汇总为 `reports/paper_summary_003.json`；它新增输入 manifest 绑定，不能仅因数值相同继续引用旧汇总。

本次只裁决三条已记录异议，不把其余标签升级为人工金标准。当前整体 provenance 仍为 `AI-reviewed, not human gold`，其中三条标记为人工异议已裁决。
