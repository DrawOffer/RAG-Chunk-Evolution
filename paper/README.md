# 论文修订稿

2026-10-20，AIBDCC 2026-C060 的审稿修订稿（审稿结论 Accept (need revision)）。唯一入口为 [main.tex](main.tex)；[main.pdf](main.pdf) 是无标色的定稿，[main_marked.pdf](main_marked.pdf) 用蓝色标出相对投稿版新增或改写的文字，删除的内容不标色，在回复信中说明。两份 PDF 由同一份源码生成，文本层逐字节一致，均为 6 页。文件哈希见 [修订稿清单](../manifests/paper_revision_20261020.json)。

- 投稿版：标签 `c060-submitted-2026-09-24`（作者本地提交 `ba73fc3` 的论文文件快照，投稿 PDF sha256 `b89657f3…`，清单见 [最终稿清单](../manifests/paper_final_20260924.json)）。修订稿的首页（作者栏、共同第一作者脚注、关键词）与投稿版相同。
- 修订版：标签 `c060-revised-2026-10-20`；GitHub Release 附纯净版、标色版和邮件回复信。
- 回复信：[response_to_reviewers_email.txt](response_to_reviewers_email.txt)（邮件正文）与 [response_to_reviewers.md](response_to_reviewers.md)（同一内容）。
- 决策与过程：`docs/decision_log.md` D054–D060，[修订记录](../docs/review_revision_record.md)。

全文共 6 页。作者信息按提供的 AIBDCC IEEE 模板分栏，仅 Yuning Bian 姓名旁保留星号；首页左下角脚注说明 Yuning Bian、Lele Xu、Yifan Yuan 共同第一作者。

## 编译

在 `paper/` 目录执行（TinyTeX XeLaTeX；在本机验证过，投稿源码用同一命令编译的文本排版与投稿 PDF 逐行一致）：

```bash
latexmk -xelatex -outdir=/tmp/rce_build -interaction=nonstopmode -halt-on-error main.tex
latexmk -xelatex -outdir=/tmp/rce_build_marked -interaction=nonstopmode -halt-on-error \
  -usepretex='\def\revmarked{1}' main.tex
```

第一条生成干净版，第二条生成标色版。投稿版当时用 `tectonic paper/main.tex --outdir .cache/paper_build` 编译。`IEEEtran.cls` 为作者提供模板中的原文件（V1.8b），保留其许可证及版权声明。后续正文修改须同时更新源码、两份 PDF 与修订稿清单。

图和表 1、表 2 由 `scripts/paper_figures.py` 生成，详见 [研究复现说明](../docs/paper_reproduction.md)。
