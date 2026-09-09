# 本地文档核对台

当前新材料入口是 [`/supplement/`](http://127.0.0.1:8876/supplement/)，显示本批已运行的实验结果，默认只看结论，数字可展开。程序校验和已有 AI 复核标签用于探索性实验；逐题人工填写不再是开跑条件。原表单、草稿和已保存记录保留为可选抽查，点击“已有记录与可选抽查”即可进入。[当前口径](../../docs/automatic_evaluation_002.md)。

所有人共用进度。中文显示为简体；使用固定版本 OpenCC 在浏览器中转换，先按原文坐标截取引文再转字，不修改原始文章、冻结标签和旧记录。英文原文保留英文。原 18 项与上一批 6 项仍使用旧核对台。[旧版说明](../../docs/human_review_004.md)。

这是项目内的 React + Vite 前端；保存由 `scripts/review_server.py` 完成，使用原来的追加式 JSON 记录。材料由运行目录的 `packet.json` 提供，不打进前端源码或 JavaScript。无需 Sites、Cloudflare、平台账号、远端数据库或模型接口。

## 直接使用

在仓库根目录运行（当前已经生成 `runs/review_comparison_005`）：

```bash
python3 scripts/review_server.py \
  --packet runs/review_comparison_005 \
  --next-packet runs/review_comparison_next_003 \
  --collection runs/review_supplement_results_001 \
  --state data/interim/review_workbench_001 \
  --port 8876
```

打开 [补充实验结果](http://127.0.0.1:8876/supplement/)、[研究进度](http://127.0.0.1:8876/?view=study) 或 [上一批 6 项记录](http://127.0.0.1:8876/next/)。`/?view=review` 保留原 18 项，`/?view=coverage` 查看原 6 篇的改动检查。自动载入共享进度，不需要填写称呼。新语料使用独立 `packet_id`，所有人共用本批已保存结果；旧论文记录仍保留在原状态目录，不混入新材料。每次保存都需明确选择结果，不预填通过。新版页面需要同时更新 `scripts/review_server.py` 并重启服务。

只运行已生成页面时，服务端需要 Python 3.12+ 和本仓库的两个脚本 `review_server.py`、`dataset_pilot.py`；不需要 Node、模型或 PDF 转换工具。Python 服务始终绑定本机回环地址。

## 组装当前两份材料包

先编译前端，再执行：

```bash
python3 scripts/review_frontend.py --packet runs/wikipedia_bilingual_materials_002 --frontend web/review/dist --coverage runs/calibrated_coverage_001 --coverage-notes configs/revision_coverage_notes_001.json --study runs/comparison_delivery_001 --output runs/review_comparison_local_001
python3 scripts/review_frontend.py --packet runs/comparison_review_packet_001 --frontend web/review/dist --output runs/review_comparison_next_local_001
```

启动时 `--packet` 指向第一份，`--next-packet` 指向第二份，`--state` 继续使用原状态目录。`/next/` 的材料、API 和原文从第二份读取；旧包和新包用不同 packet_id，互不覆盖，但每一批内部仍是所有人共用一份进度。首页读取已保存数量，不自动填入人工判断。

## 查看改动覆盖测试

当前包额外附带 402 个经校准参数重跑的开发案例，打开 `/?view=coverage` 按语言、大小、类型、位置筛选。此页只读结果，不增加核对任务；原 18 项共享进度仍按同一 packet_id 保存。原始材料、受控文本和结果留在忽略的运行目录，部署时须一并复制当前完整包。

编译前端后，生成附带测试结果和来源注记的新包：

```bash
python3 scripts/review_frontend.py \
  --packet runs/wikipedia_bilingual_materials_002 \
  --frontend web/review/dist \
  --coverage runs/calibrated_coverage_001 \
  --coverage-notes configs/revision_coverage_notes_001.json \
  --output runs/review_wikipedia_coverage_new
```

## 修改界面与生成新版本

补充材料只换界面时，编译完成后运行：

```bash
python3 scripts/review_frontend.py \
  --collection runs/review_supplement_guided_001 \
  --workflow configs/research_workflow_002.json \
  --frontend web/review/dist \
  --output runs/review_supplement_form_local_001
```

启动服务时让 `--collection` 指向新输出目录。当前流程读取集合根目录的 `workflow.json`；通过 `--workflow configs/research_workflow_002.json` 附加。省略时保留历史表单行为，不能把旧集合误认为已取消必填。工具先验证旧集合，再逐字节保留目录信息、每组原文和 `packet.json`，保留所有 `packet_id`，不重新生成研究标签。已保存进度仍从同一个 `--state` 读取。不要覆盖已有运行目录。

编译需要 Node.js ≥22.13、npm。仅在首次安装或锁文件变化后执行 `npm ci`。

```bash
cd web/review
npm ci
npm run build
cd ../..
python3 scripts/review_frontend.py \
  --packet runs/wikipedia_bilingual_materials_002 \
  --frontend web/review/dist \
  --output runs/review_wikipedia_local_002
```

新工具先验证旧材料包 hash，再将原文（或旧包的 PDF、页面图）和 `packet.json` 与新前端组装到**新目录**，不重新抽取文章、不覆盖旧运行。后续启动服务时把 `--packet` 换成新目录。`web/review/dist`、`node_modules`、原文、PDF 和审核记录均不提交。

开发时先启动上述 Python 服务，再在 `web/review` 执行 `npm run dev`，访问打印出的 8878 地址。Vite 只负责开发，代理同一个本地服务；不同端口的浏览器草稿互不共享，已保存的记录仍由同一个后端提供。部署时使用 build 产物，不运行 Vite 开发服务。

## 以后部署到自己的服务器

可先在本机编译，向服务器复制：本仓库代码、主材料包、上一批材料包、完整 `runs/review_supplement_results_001` 目录，以及要保留的 `data/interim/review_workbench_001`。只有 Git 代码没有文章材料；这些数据需单独传输和备份。启动命令与本地相同，`--state` 也可以指向独立数据盘的绝对路径。

最少配置的远程使用方式是 SSH 转发：在自己电脑执行 `ssh -L 8876:127.0.0.1:8876 user@your-server`，再访问本机 8876 地址；不需要把审核端口暴露到公网。将 `user@your-server` 替换为你的实际登录信息。

需要通过 HTTPS 域名访问时，在 Python 服务前配置反向代理与访问认证。网页共用进度且不提供身份登录；原文和记录页面的访问范围由代理控制。使用示例 `deploy/review.nginx.conf.example`，同时显式指定对应域名：

```bash
python3 scripts/review_server.py \
  --packet /opt/RAG-Chunk-Evolution/runs/review_comparison_005 \
  --next-packet /opt/RAG-Chunk-Evolution/runs/review_comparison_next_003 \
  --collection /opt/RAG-Chunk-Evolution/runs/review_supplement_results_001 \
  --state /var/lib/chunk-evolution-review \
  --port 8876 \
  --public-origin https://review.example.com
```

`--public-origin` 只接受一个完整 http(s) 来源地址，不接受路径或通配符。它使保存请求能够经过 HTTPS 代理，服务本身仍只监听 `127.0.0.1`。先替换示例域名、证书、认证文件与目录，配置好访问控制后再开放。没有实现多机同时写同一记录目录；当前是一台服务、多浏览器使用。

## 保存与备份

新版单选记录为 `local_review_event_v3`，明确标记 `review_format=answer_check_v1`、`review_scope=overall_answer_grounding_review`，只保存 `decisions.answer_verdict`。不生成或推断 `source_match/sufficiency/answer_accuracy`。旧三项记录仍按原格式读写，追加记录不会覆盖旧文件；旧草稿保留独立浏览器备份，新选择不默认继承旧结论。共享导出 v2 容器可包含不同版本的记录，导入时按各自格式校验。AI 的三项审核仍保留原合同，没有随人工界面改变。

新记录追加保存在 `--state` 下的 `human/<packet_id>/shared/`。旧称呼目录原样保留，共享视图合并同批、同模式历史，每项采用最后一次保存。导出为共享备份 v2，也接受旧 v1 备份；导入冲突保留现有意见。备份整个状态目录可以保留全部历史。

各浏览器每 3 秒及窗口重新获得焦点时读取共享记录，不自动跳转别人当前阅读的位置。未保存草稿留在当前浏览器。保存携带本项已读取的记录版本；若别人在此后保存过，服务端返回 409，页面保留草稿并提供载入最新记录的入口。这个检查与写入在同一锁内完成，仅支持一个服务进程管理状态目录。

共用结果不能用于证明有两位独立审阅者；本页仍只是材料试审，不改变正式双人对齐审核的要求。旧历史材料如需使用，先用当前前端重新组装到新目录，避免把旧称呼界面与新共享服务配用。

自动检查使用单独的 `ui_test` 模式；该模式的记录标为 `agent_ui_test`，不能导入人工模式。网页不会自动改写正式证据标签或计入自然版本对的双人审核。

## 补充材料的冻结与重建

`configs/revision_supplement_curation_001.json` 记录来源选择，`configs/revision_supplement_delivery_001.json` 逐篇列出问题草稿、独立 AI 审核输入与输出。原文和 AI 原始文件仍在本地忽略目录。重建时把输出目录改为新路径，再分别运行 `scripts/supplement_delivery.py --curate --plan 新来源配置` 和 `scripts/supplement_delivery.py --plan 新交付配置`，不可覆盖历史目录。只部署已生成页面不需要这些构建依赖。

`--collection` 校验整包 hash；各小批使用独立 packet_id，共用同一个状态目录。无答案项导出 `evidence=null`、`evidence_sets=[]`；选择“充分性=是”前必须展开全文。多段依据的同组片段共同必要，不同组可以互相替代。AI 意见只读，不写入人工记录。
