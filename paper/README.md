# 论文最终稿

2026-09-24，作者确认本次共一标注修订版为仓库最终稿。唯一入口为 [main.tex](main.tex) 和 [main.pdf](main.pdf)；正文与排版保持本次交付，源码仅清理了过时注释，PDF 字节未变。文件哈希及编译依赖见 [最终稿清单](../manifests/paper_final_20260924.json)。后续正文修改须同时更新源码与 PDF。

全文共 6 页。作者信息按提供的 AIBDCC IEEE 模板分栏，仅 Yuning Bian 姓名旁保留星号；首页左下角脚注明确 Yuning Bian、Lele Xu、Yifan Yuan 共同第一作者。

## 编译

在仓库根目录执行：

```bash
mkdir -p .cache/paper_build
tectonic paper/main.tex --outdir .cache/paper_build
```

重编译结果位于 `.cache/paper_build/main.pdf`，检查后再更新最终 PDF。`IEEEtran.cls` 为作者提供模板中的原文件（V1.8b），保留其许可证及版权声明；Tectonic 提供其他标准 LaTeX 包和 IEEEtran 参考文献样式。

本目录保留最终稿、模板类文件、参考文献、正文实际使用的 3 张图和 3 份表格、KARA 说明片段，以及绘图数值 `figures_data.json`。正文表 IV 直接写在 `main.tex` 中。

## 研究记录

正文与署名以本目录最终稿为准。[同步记录](../docs/paper_reference_sync.md)保留作者修订来源，[研究复现说明](../docs/paper_reproduction.md)说明实验与图表重建；最终稿确认不改写历史实验结果或标签来源记录。

旧散点图和未使用的表格副本已从最终稿目录删除，其原始数值及生成程序保留。需要查看研究导出时，运行 `scripts/paper_figures.py`，默认输出到 `.cache/paper_rebuild/`，不会覆盖最终稿。历史写作规划保留在 `docs/paper_plan.md` 和 `docs/paper_phases/`，不作为当前稿件规格。
