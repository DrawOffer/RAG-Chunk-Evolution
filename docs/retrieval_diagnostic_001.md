# 真实修订与检索开发记录 001

本轮已实际运行模型和检索，证据标签仍是代理草稿。面向读者的结果见[报告](../reports/comparison_001.md)，使用入口见[6 项核对说明](human_review_004.md)。本文件保存具体运行条件；不将可复跑误写成正式研究验收通过。

## 输入与配置

选样配置在 `configs/comparison_preparation_001.json` 与 `_002.json`，最终来源为 `runs/comparison_sources_curated_002`。26 篇比较文章与 `runs/calibration_sources_002` 中 6 篇校准文章按原文和中英主题组隔离，也不混入原 6 篇暴露文章。最终题目在 `data/interim/comparison_questions_001.json`，52 个不同问题、104 个版本标签，原文位置使用 Unicode 字符半开区间。两条旧版标签不可回答，其余 102 条有草稿依据。

D031/D032 的足球与 Bread 污染候选按来源内容替换，所有候选保留。初步 `comparison_001` 在 Bread 问题发现前已运行；未按成绩选样，且该运行退出解释。最终方法结果为 `comparison_002`。不能将事后源码冻结或来源修订称为外部预注册。

`length_calibration_001` 在每方法各 6 个配置中，仅按实际块长选择 fixed=304、recursive=400、Steadlith min/max=176/352。CDC 窗口 48 个空白分隔单元、mask bits 8/6、snap=false、原文内容上限 512，upstream SHA `74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c`。所有方法 overlap=0，输入为原文完整切片，无附加标题，无静默截断。

缓存计量限定为同篇、同方法/配置、上一版本的完整输入字节和固定模型配置。新版本相同 miss 输入只算一次，块出现次数另存。报告的“少重算”是相对同一方法对新版全部重新计算的输入量，不是实测更新时间或 API 费用。

## 模型与检索

固定 [BAAI/bge-m3 模型卡](https://huggingface.co/BAAI/bge-m3/blob/5617a9f61b028005a4858fdac845db406aefb181/README.md)对应 revision `5617a9f61b028005a4858fdac845db406aefb181`。资产和 SHA-256 在[模型 manifest](../manifests/bge_m3_runtime_001.json)。权重 2,271,145,830 字节，SHA-256 为 `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38`。

Hugging Face 下载曾发生限流、慢传输与中断，历史日志保留。最终从固定 ModelScope 镜像 revision `013d21403695fe83c62d8a12fcc84db69bfbca57` 传输权重，并以官方源已核实的文件 hash 校验完全相同后才加载。镜像只是运输路径，未更换模型。原始元数据与获取结果在 `data/raw/bge_m3_runtime_001`，不把未完成下载当作有效权重。

环境为 Apple M4 / 24 GB，MPS，模型 float32，batch=4，eager attention。torch 2.8.0、transformers 4.57.6、numpy 2.2.6、safetensors 0.6.2、tokenizers 0.22.2 均锁定。采用首位置 CLS 向量、L2 归一化、空 query instruction，不使用 sparse/multi-vector、reranker 或生成答案。完整输入含特殊 token，超过模型 8192 上限直接拒绝；fast tokenizer 的有效 token ID 与固定计数文件逐输入核对。模型加载无 missing/mismatched keys；仅允许未使用的 pooler.dense.weight/bias。

每次检索使用全部文档池，仅替换目标文档的版本，其余干扰文档保持旧版，不按题目所属文章筛选。相似度为精确点积，存储/模型向量仍为 float32，累加使用显式 float64；不进行近似索引搜索。相同分数按稳定 retrieval_id 排序。

按排名最多检查 100 个完整块，放入 2048 个完整输入 token 预算；块放不下就跳过继续，重复文字照常消耗预算。完整覆盖至少一组原文充分证据才得分。多组是替代依据，一组内多段是共同必要依据；源文档和版本必须一致，不能只靠块 ID。另报 top-5/10/20 覆盖和单块 MRR；EvidencePrecision 尚未实现。

完整 26 篇池中 CDC 有一篇无法切分，故该方法 104 条质量结果保留失败/NA，而不是悄悄移除文档。另列 25 篇共同成功池，三方法都使用同一 50 个问题；共 300 条版本/方法结果。两种池合计 612 条，不把问题或文档数加倍。原问题标签未因检索结果改写。

## 实际运行与数值核查

`dense_retrieval_001` 实际编码 1,916 个不同输入，耗时约 291.4 秒。输入包括块和问题；这是一次性生成耗时，不是文档更新基准。所有向量有限、1024 维、范数约 1。重复两条探针的最大差异为 0。

初次 numpy/Accelerate 矩阵乘法产生浮点状态警告；独立检查向量与分数均有限，与显式 float64 累加的最大差约 7.90e-8。改用带有限值检查的显式累加后，最终 `dense_retrieval_002` 复用这 1,916 个已校验向量；全部 612 条证据结果与检索条目均和初次相同。再次 `_002_replay` 的结果及运行参数相同，仅编码计时字段不同。不能称第二轮重新生成了所有向量。

向量缓存只为工程复跑提速，研究更新工作量仍按每篇上一版本单独核算。无编辑检查中，新比较集 77 条成功结果零重算；旧覆盖回归 17 条成功结果零重算，另 1 条失败保留 NA。

## 复跑

从仓库根目录执行，所有输出使用新目录。此轮源码、原文、人工草稿、tokenizer、权重等资产需与 manifest 对应。只有 Git 仓库不能复现包含本地原文和草稿的完整实验；迁移时另外复制这些受控材料，保持各自许可证和访问范围。

```bash
uv sync --locked --extra embedding
uv run --locked --extra embedding python scripts/length_calibration.py --sources runs/calibration_sources_002 --output runs/length_calibration_local_001
uv run --locked --extra embedding python scripts/comparison_run.py --sources runs/comparison_sources_curated_002 --calibration runs/length_calibration_001 --questions data/interim/comparison_questions_001.json --output runs/comparison_local_001
uv run --locked --extra embedding python scripts/dense_retrieval.py --comparison runs/comparison_local_001 --questions data/interim/comparison_questions_001.json --output runs/dense_retrieval_local_001 --device mps
uv run --locked --extra embedding python scripts/calibrated_coverage.py --original runs/revision_coverage_003 --calibration runs/length_calibration_001 --output runs/calibrated_coverage_local_001
uv run --locked --extra embedding python scripts/comparison_delivery.py --comparison runs/comparison_local_001 --retrieval runs/dense_retrieval_local_001 --coverage runs/calibrated_coverage_local_001 --output runs/comparison_delivery_local_001
```

没有 MPS 的机器可用 `--device cpu`，须保存新的硬件/运行记录，不声称耗时可直接比较。脚本拒绝覆盖原运行；输入 hash 不匹配需先检查来源，不能通过回填 hash 放行。模型获取脚本 `download_pinned_model.py` 提供官方权重分段下载；其他固定文件按模型 manifest 准备。

来源重建入口是 `comparison_sources.py --plan ... --split calibration|comparison --output ...`；运行前冻结计划，首次获取与缓存复用均留记录。按 `comparison_source_curation_002.json` 使用 `curate_comparison_sources.py` 保留式替换，再用 `comparison_questions.py` 从本地草稿规格绑定原文位置。页面构建与双材料包服务见[部署说明](../web/review/README.md)。

## 仍未完成

人工来源/证据审核、自然对齐独立审计、中文位置归因限制、较难问题与真实大改动覆盖、比较集长度偏差、KARA 可比适配。检索接近满分不能证明质量等效；目前不做正式排名、非劣检验或论文“首次”声明。
