# 文献与代码审计

基础核查：2026-09-06；2026-09-08 补充方向相关来源和当前接入优先级（第 5 节）。来源优先为正式 proceedings、作者/机构页面、论文原文与作者代码仓库。下表区分“出处已核实”“源码局部已查”“尚未复现”，不把搜索不到当作不存在。

## 1. 核查结果与研究重叠

| 工作与正式来源 | 发表 / 工件状态 | 代码、许可核查 | 对实验的影响 |
| --- | --- | --- | --- |
| Qu, Tu, Bao：[Is Semantic Chunking Worth the Computational Cost?](https://aclanthology.org/2025.findings-naacl.114/) | Findings of NAACL 2025，2155–2177；DOI 10.18653/v1/2025.findings-naacl.114 | 本次未核实作者代码入口和代码许可；不得引用第三方同名实现为官方复现 | 静态质量/成本的实证先例。其结论不自动外推到文档动态稳定性；保留简单分块和完整成本计量 |
| Wang et al.：[Document Segmentation Matters for Retrieval-Augmented Generation](https://aclanthology.org/2025.findings-acl.422/) | Findings of ACL 2025，8063–8075；DOI 10.18653/v1/2025.findings-acl.422 | 官方可执行仓库与代码许可本次未定位；PIC 方法出处已核实 | 使用文档摘要引导分块，适合探查全局上下文变化。协议 v0.3 暂缓 document-aware 接入，保留为扩展候选 |
| de Moura Júnior, Lelong, Blangero：[Adaptive Chunking](https://aclanthology.org/2026.lrec-1.903/) | LREC 2026，11535–11551；DOI 10.63317/3n8eu2phsvmc | [作者仓库](https://github.com/ekimetrics/adaptive-chunking)，LICENSE 为 MIT；未运行 | 文档级方法选择和内在质量维度；可借鉴结构/大小诊断，但不能用这些代理指标替代独立检索质量 |
| Lu et al.：[HiChunk](https://aclanthology.org/2026.acl-long.1372/) | ACL 2026 Volume 1，29738–29753；DOI 10.18653/v1/2026.acl-long.1372 | [作者仓库](https://github.com/TencentCloudADP/hichunk)，许可证为 MIT 主体及第三方条款；其中 Contriever 标为 CC BY-NC 4.0；未运行 | 层次分块与证据密集评估有关。原生 Auto-Merge 检索改变检索流程，若接入须分离为辅助条件 |
| Günther et al.：[Late Chunking](https://arxiv.org/abs/2409.04701) | arXiv 2409.04701；初稿 2024，当前页面 v3 为 2025-07-07；本次未确认正式 venue | [jina-ai/late-chunking](https://github.com/jina-ai/late-chunking)，代码 Apache-2.0；具体模型权重条款另查 | 上下文编码后再 pooling，文本不变不能保证表示可复用。只做独立的表示稳定性敏感性 |
| Muthitacharoen, Chen, Mazières：[A Low-bandwidth Network File System](https://pdos.csail.mit.edu/publications/)；[论文](https://pdos.csail.mit.edu/papers/lbfs%3Asosp01/lbfs.pdf) | SOSP 2001，174–187；MIT 作者页面有书目信息 | [历史项目](https://pdos.csail.mit.edu/archive/lbfs/)保留源码分发入口；本次未下载/核实分发许可证 | 内容定义切分与复用的历史先行工作；不必运行完整文件系统 |
| Xia et al.：[FastCDC](https://www.usenix.org/conference/atc16/technical-sessions/presentation/xia) | USENIX ATC 2016，101–114 | 原论文已核实；本次未选定并锁定可执行 CDC 工件，不能把文本适配标成官方实现 | 强复用/局部重新同步参照。本轮选一个已有文本 CDC 实现；自建 token-unit Gear 与多种 CDC 敏感性暂缓 |
| [KARA — Knowledge-Aware Reembedding Algorithm](https://github.com/mzakizadeh/kara) | 公开软件工件；本次未确认匹配的同行评审论文 | [core.py 固定版本](https://github.com/mzakizadeh/kara/blob/99a568de361ba5c35f1d52fae0edf2f11947264e/src/kara/core.py)局部检查；LICENSE 明确 CC BY 4.0，GitHub 自动识别为 NOASSERTION；已做 6 项原生探查，未做可比质量比较 | 直接重叠：旧 chunks、候选边和复用成本路径优化。本轮必须评估接入，可行时补充比较；缺席须限制结论，不把路径复用作为新颖点 |
| Singh et al.：[FreshDiskANN](https://arxiv.org/abs/2105.09613) | arXiv 2105.09613v1，2021；本次未确认该标题的正式 venue | [Microsoft DiskANN](https://github.com/microsoft/DiskANN)代码 MIT；当前 main 快照不等于 2021 论文原始工件，若实际复现需另锁历史版本 | 对已改变向量做动态索引维护；不解决本研究的“哪些 embedding 输入需要重算” |
| Xu et al.：[SPFresh](https://www.microsoft.com/en-us/research/publication/spfresh-incremental-in-place-update-for-billion-scale-vector-search/) | SOSP 2023；机构页面核实，不能因 arXiv 上传在 2024 就改写为 2024 会议工作 | [SPFresh/SPFresh](https://github.com/SPFresh/SPFresh)，LICENSE 为 MIT；未运行 | 同属向量更新之后的工作。P0/P1 先报统一逻辑操作，不直接把数量等同物理 I/O |
| Jiang, Xu, Stevens：[arXivEdits](https://aclanthology.org/2022.emnlp-main.641/) | EMNLP 2022，DOI 10.18653/v1/2022.emnlp-main.641 | [作者数据仓库](https://github.com/chaojiang06/arXivEdits)无根项目 LICENSE；按文档版本保存原论文 license；开发集 JSON 已读。抽取代码另在 samuelstevens/arxiv-edits；2026-09-08 已复现一处引用清理遗漏，未复现完整发布流水线 | 首个候选真实语料。检查还原、结构丢失、many-to-many 标签与连续版本；数据集标签不等于本研究的对齐真值 |
| Du et al.：[Understanding Iterative Revision from Human-Written Text](https://aclanthology.org/2022.acl-long.250/) | ACL 2022，3573–3590；DOI 10.18653/v1/2022.acl-long.250 | [IteraTeR 仓库](https://github.com/vipulraheja/IteraTeR)代码 Apache-2.0；dataset README 有 Newsela 相关分发限制说明，不能由代码 LICENSE 推断全部文本许可 | 选原始 document-level Wikipedia/Wikinews，核实长度与来源；不混用 sentence-level/v2/Plus 数据 |
| D'Arcy et al.：[ARIES](https://aclanthology.org/2024.acl-long.377/) | ACL 2024，6985–7001；DOI 10.18653/v1/2024.acl-long.377 | [allenai/aries](https://github.com/allenai/aries)声明数据 ODC-BY 1.0、代码 Apache-2.0；README 描述 S2ORC 全文及源/目标段落 ID，未下载全文包 | 同科学域的备用版本数据；评论—编辑标注不是 chunk 检索 qrels，也不是任意句子精确对齐 |

完整书目优先使用出版方导出的 [references.bib](../references.bib)。论文发布许可、代码许可、数据许可、模型许可是不同对象；上表只报告实际查到的文本/声明，未完成兼容性法律判断。

## 2. 对原规划的修订

- Adaptive Chunking 的 LREC 2026 和 HiChunk 的 ACL 2026 条目已经有正式出处；保留正式 proceedings 引用，不只列预印本。
- KARA 按软件先行工作处理，记录精确 SHA；README 性能数字属于作者宣称，本研究未复现，不放入本仓库的实验结果。
- “语义分块”并不必然局部：每文档 percentile 阈值也依赖全局统计，须拆开固定阈值和全局阈值。
- arXivEdits 的结构化字段足以启动重建检查，但占位符与句子抽取会限制可观察的修订机制。实验结论以当前可观察文本为范围。
- 动态 ANN 的论文指标不能拿来替代本研究的索引写入测量。主检索使用 exact search，避免 ANN 误差干扰分块比较。

## 3. 代码核查范围与下一步

已读取 KARA core/chunkers、LinkRag 的 splitter 文档及两个入口文件、各候选仓库 README/根许可证和目录快照。未安装这些工程、未跑作者 benchmark、未执行模型。代码快照位于 [manifest](../manifests/upstream_sources.json)，协议冻结时仍需真正的环境锁和适配验证。

尚待解决：PIC 与 Qu et al. 官方代码入口；CDC 可执行工件；LinkRag 根 LICENSE 与来源投影；各数据版本的使用/发布依据；embedding 运行库和硬件。未定位的入口不妨碍编写原创规格，但不能写成“全部文献与工件已完成审计”。

## 4. Zotero 状态

本轮按 Zotero 插件先执行本地 API status：`127.0.0.1:23119` 拒绝连接，profile/prefs 未检测到，标准安装位置和 bundle 查询未发现 Zotero Desktop。因而没有检索到本地条目、没有可引用的 Zotero item key，也未向文库写入。

继续使用官方来源，生成可导入的 BibTeX；这不是 Zotero 导出，也不代表已同步文库。后续本地 Zotero 可用时，可按 DOI/title 去重核对。文库导入作为单独明确操作处理。

## 5. 2026-09-08 收紧方向所依据的新增来源

| 工作与一手出处 | 本次核实内容 | 本项目的区别与限制 |
| --- | --- | --- |
| Caspari et al., [When Is Complex Chunking Worth It?](https://arxiv.org/abs/2608.16586)；[实验原文](https://arxiv.org/html/2608.16586v1) | 2026-08-17 arXiv 预印本；8 种分块、2 个语料、3 个向量模型，比较检索和系统成本 | 其核心实验是语料规模变化下的建库/检索。本轮检验真实版本变化后的重算；这一区别不证明整个方向无人研究 |
| Shaukat et al., [A Systematic Investigation of Document Chunking Strategies and Embedding Sensitivity](https://arxiv.org/abs/2603.06976)；[实验原文](https://arxiv.org/html/2603.06976v1) | 2026-03-07 arXiv 预印本；36 种方法、6 个领域、5 个向量模型，侧重检索及模型敏感性 | 本轮不重复全面静态排名，也不以单语料、单模型的结果宣称跨领域普适 |
| [Steadlith](https://github.com/satwiksps/steadlith)；[作者基准](https://steadlith.readthedocs.io/en/stable/benchmarks/) | 文档列出 5 类自带语料 × 9 种确定性编辑、8 个证据问题；使用词项/哈希表示。已读报告，未安装或复跑 | 已有量化基准，不能写成只有工程断言。本轮补充真实论文修订、来源审计和固定向量模型的质量检查 |

Steadlith 表中，Rabin CDC 的未复用块比例低于 recursive，但需计算 token 数为 2960 对 2898；块比例和输入量并非同一口径。这是作者数据，不是本项目结果，不预设 CDC 必胜。[作者基准](https://steadlith.readthedocs.io/en/stable/benchmarks/)

其 [算法说明](https://steadlith.readthedocs.io/en/stable/algorithm/)采用词单位的 Rabin 指纹并标准化空白；当前实现的严格局部性仍有限制。适配时必须核查来源映射和实际块长，不把原生规范化收益归为切点收益。现已固定 `74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c` 并运行来源投影适配；结果和限制见[本轮报告](../reports/comparison_001.md)。

KARA 已有旧块复用的路径优化，相关[固定源码](https://github.com/mzakizadeh/kara/blob/99a568de361ba5c35f1d52fae0edf2f11947264e/src/kara/core.py)已检查；该目标含复用和块填充的代理代价，不等于本研究实际输入 token 成本的理论最优。它不能直接充当 oracle 下界。

以上足以支持收紧比较范围，尚不足以确认“首次系统研究”、工程界广泛采用或会议接收概率。新增条目目前以一手链接记录，尚未补入 references.bib 或 Zotero；历史 upstream manifest 不回填为新快照。来源/测量/质量未完成前，不将计划中的贡献写成已证实发现。
