# KARA 接入探查 001

固定 KARA `99a568de361ba5c35f1d52fae0edf2f11947264e`，作者 Mahdi Zakizadeh，源码许可证 CC BY 4.0。先逐文件校验 hash，再加载纯核心模块；来源见[manifest](../manifests/kara_assessment_001.json)和[固定 core.py](https://github.com/mzakizadeh/kara/blob/99a568de361ba5c35f1d52fae0edf2f11947264e/src/kara/core.py)。本次为 6 项原生行为探查，没有生成向量，也不是长度校准后的方法比较。

在 3 段自写文本上分别调用原生 HuggingFaceTokenChunker 和 CharacterChunker，chunk_size=64、overlap=0，执行初始化与完全相同输入更新。BGE-M3 tokenizer 沿用研究固定文件。

- 带前导空格、双空格与换行的 25 字符文本，HF token 解码后为 21 字符，不能逐字还原共同原文；字符分块原样保留。其余两段 HF 输出在这几个例子中可还原，不代表任意 Unicode 文本都可还原。
- 600 字符无空格中文段落，字符分块初始化得到一个超长块，随后无编辑更新因 `Split length 600 exceeds max chunk size 64` 失败。
- 其余 5 条成功更新均新增 0 块、复用全部旧块。这证明这些探针下的基本行为，不证明自然修订上的成本或质量。

源码另有两项接入差异：候选可见集合范围内的旧 hash，而共同实验只允许同篇上一版本缓存；内部路径代价含 miss 标记和填充惩罚，不能替代完整模型输入计量。要比较，需逐文档初始化、保留旧布局、统一原文切片/上限和外部精确缓存，并单独校准。token 解码失真不能通过丢空格或宽松匹配伪装成原文无损。

因此本轮只完成可行性与阻碍记录，**未完成 KARA 可比适配或质量比较**。不能把缺席记成性能失败，也不能宣称三种核心方法覆盖了全部增量方法。

原探查 `runs/kara_assessment_001` 保留；脚本重放 `runs/kara_assessment_002` 的 JSON 内容相同，文件格式不同。复跑：

```bash
uv run --locked --extra embedding python scripts/kara_assessment.py --output runs/kara_assessment_local_001
```

需本地固定源码和 tokenizer 文件；如文件缺失，按 manifest 的固定 URL 获取并校验，不跟随主分支。第三方源码不提交公开仓库。
