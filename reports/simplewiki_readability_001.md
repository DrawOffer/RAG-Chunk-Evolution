# 日常百科换语料与试审准备 001

日期：2026-09-08。用户要求更换难以人工核对的论文语料。本次把当前核对入口改为 Simple English Wikipedia 的日常主题，采用协议 v0.4；指标公式仍为 v0.2。交付是材料与界面准备，不是三方法实验结果。

## 实际材料

| 主题 | 旧版本 → 新版本 | 固定 tokenizer 的正文长度 | 修改上下文组数 |
| --- | --- | --- | --- |
| 自行车 | 10715014 → 10744584 | 1753 → 1759 | 2 |
| 巧克力 | 10840760 → 10907553 | 1539 → 1541 | 2 |
| 咖啡 | 10838005 → 10838007 | 2610 → 2610 | 1 |

每个新版的 parentid 与所选旧版一致。共 6 版、11,812 个来源 token，坐标检查未出现重叠或非空白遗漏。原始维基文本、API 元信息、HTML 快照和正文均保存在忽略目录，并分别记录 hash。准确的历史页面链接在 [配置](../configs/simplewiki_pilot_001.json)对应的版本号和页面中；来源站为 [Simple English Wikipedia](https://simple.wikipedia.org/)，读取方法见 [MediaWiki revisions API](https://www.mediawiki.org/wiki/API:Revisions)。

3 篇均为人工选择的开发示例，不构成代表性抽样。主题与可读性先于方法结果选择，本次未运行 chunker。改动包括措辞、语法、人物信息和国家名替换；不把修改默认视为改进，尤其咖啡中的国家名变动不代表已验证的种植事实。最终文档比较仍需冻结排除与抽样规则，并覆盖不同改动规模和来源问题。

当前准备 3 个不同问题、6 条答案证据草稿，均在两版有可寻找的依据；答案改变/不可回答场景仍须另外补齐。页面共 9 项：3 项显示和可读性反馈、6 项逐版本答案核对。它们不是 9 个自然版本对，也不抵扣协议的 20 对正式对齐审计或双人要求。交付检查时人工事件为 0；所有浏览器测试记录使用 ui_test / agent_ui_test，不能导入 human 模式。

## 为什么没有直接使用 IteraTeR

先获取并检查作者发布的 IteraTeR_full_doc dev 分片，revision `792d5310cc82446cccfd3cd8953893b831538976`，856 条，9,387,961 bytes，SHA-256 `2e65a24a802a9277b2489e2c10116ea6005eeed7b95924c7b8ae1ee47b556fe7`。没有读取其 train/test 内容。实际分片缺少说明中提到的 domain 字段，也未提供原站 revid/时间戳；部分试读新闻有链接词大面积消失，部分百科有残留格式。不能只因主题日常就直接当作更可靠的文章修改。

该候选未进入核对台，原分片留在 `data/raw/iterater_dev_001`。此观察只适用于本次读取的分片和示例，不判断整个数据集质量。替代材料直接通过维基官方 API 取得明确的相邻历史版本，避开上述版本定位困难。[作者数据入口](https://huggingface.co/datasets/wanyu/IteraTeR_full_doc/tree/792d5310cc82446cccfd3cd8953893b831538976)

## 正文口径与来源限制

`simplewiki_visible_prose_v1` 保留段落、标题和列表的顺序与可见链接文字，将行内空白折叠为单空格，段落间用两个换行。图片/说明、表格、上标脚注、导航和文末引用等不纳入。原始源码与渲染快照都保留，当前文本不是整个网站页面的逐字副本。

API 对固定 oldid 的 HTML 是本次获取时的渲染，嵌入模板可能使用获取时版本。正文 diff 不能自动证明每个差别均来自作者修改；本次代理已对照原始维基源码差异，但未做正式来源/对齐人工审计。重复获取 HTML 可能改变原始响应 hash，因此重放使用冻结快照；重新下载必须另建身份并重新核验，不覆盖本次输入。

来源标注为 Simple English Wikipedia 贡献者，沿原文本 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 条款保存，列出版本链接并说明正文抽取修改。研究仓库只保存工具、配置、来源标识、hash 与汇总；第三方全文、HTML、原始 API 数据与人工意见不提交 Git。

## 验证与界面

- 本地全套 134 项测试通过；定向 Ruff 和前端类型检查、生产构建通过。
- `simplewiki_materials_001` 与 `_replay` 的 10 个非 manifest 文件逐字节一致。每次 build 使用新目录，拒绝复用输出或不匹配的输入 hash。
- 最终界面为 `review_simplewiki_004`。文字双栏、修改导航、全文展开、逐版本证据、9 项目录和末项边界均经浏览器检查。
- 浏览器检查验证无预选、明确确认、保存并下一项、刷新恢复草稿和已保存疑点、导出/导入、两版来源 hash、6 份正文链接及 390px 布局及手机保存栏不遮挡选项；无页面脚本错误。
- 首次浏览器检查在备份导入后未能读取状态提示：提示处在仍打开的目录弹层后。已修复为成功导入后关闭目录；修复后的 `simplewiki_browser_qa_002` 通过；随后从手机截图发现保存栏遮挡选项，改为在选项后显示，新增位置检查的 `simplewiki_browser_qa_003` 也通过。早期页面与失败记录保留，未覆盖。

源码差异是显示辅助，不是正式精确对齐真值；前端不能作人工判断或把试审升级为正式标签。旧论文运行、材料和审核状态保留，本批身份为 `e6d823ab42ef7c533b8ef995253641a058ec8bc7208a2bb4b114d975435cb05b`。

## 复现与下一步

保留 `data/raw/simplewiki_pilot_001` 与固定 tokenizer 缓存后，在仓库根目录执行，使用新的输出目录名：

```bash
uv run --locked python scripts/simplewiki_pilot.py --output runs/simplewiki_materials_local_001
cd web/review
npm ci
npm run build
cd ../..
uv run --locked python scripts/review_frontend.py \
  --packet runs/simplewiki_materials_local_001 --output runs/review_simplewiki_local_001
uv run --locked python scripts/review_server.py \
  --packet runs/review_simplewiki_local_001 --state data/interim/review_local --port 8876
```

配置中固定全部输入 hash；本脚本只读冻结快照，不暗中联网取新内容。迁移服务器时，原始快照/材料和审核状态需单独复制，Git 不包含它们。汇总与构建清单见 [JSON](simplewiki_readability_001.json) 和 [manifest](../manifests/simplewiki_readability_001.json)。

用户先完成自行车的 3 项，使用方式见[人工说明](../docs/human_review_002.md)。代码侧随后处理反馈、扩充并冻结百科选样、准备独立自然对齐审计、验证 CDC，再进入可比长度的方法和检索实验。新语料没有任何方法排名或模型质量结果。
