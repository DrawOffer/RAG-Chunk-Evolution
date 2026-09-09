# 补充数据自动实验 001：运行与复现

2026-09-09。24 篇 / 48 题已经完成三种分片与固定模型检索。用户无需继续逐题标注。[结果报告](../reports/supplement_experiment_001.md) · [结果页面](http://127.0.0.1:8876/supplement/)。

在主比较的共同成功文章上，按段落切分的平均重算输入最少，所测 CDC 没有优于它；这只是当前样本观察。中文主组缺少大改动、块长差异约 23%，CDC 还在 1 篇中文文章上失败。来源疑点组与完整池失败均保留。AI 标签只用于探索性证据找回，不称人工金标准或问答质量保证。

## 实际运行

参数来自 `runs/length_calibration_001`，没有重新校准。fixed=304、recursive=400、CDC 内部 min/max=176/352；完整原文投影、overlap=0、内容上限 512。固定 BGE-M3、MPS float32、batch=4、2048 输入预算、最多 100 个候选。分片器只能看到原文与固定参数。

执行计划在 [supplement_experiment_001.json](../configs/supplement_experiment_001.json)，原分组计划 [research_workflow_001.json](../configs/research_workflow_001.json) 不修改。当前页面状态另存 [research_workflow_002.json](../configs/research_workflow_002.json)。这两组是来源可信性分组，不是训练/测试划分；两组分别使用固定多文档池，不能直接比较跨池分数。

输入准备验证了全部来源交付 hash、原文、相邻版本关系、长度门槛、先前暴露与校准文章/主题隔离，以及独立 AI 审核对应的精确问题版本。标签原对象保留；AI 复核依据另附 manifest，不把旧 draft 字段直接改成人工或 AI 通过。运行源码和协议快照在本地输入包中。

| 内容 | 本地目录 |
| --- | --- |
| 固定输入、配置、协议与代码快照 | `runs/supplement_experiment_inputs_001` |
| 主组分片 | `runs/supplement_comparison_001_primary_ai_consistent` |
| 疑点组分片 | `runs/supplement_comparison_001_source_uncertain_diagnostic` |
| 主组检索 | `runs/supplement_retrieval_001_primary_ai_consistent` |
| 疑点组检索 | `runs/supplement_retrieval_001_source_uncertain_diagnostic` |
| 分组与逐篇汇总、漏检诊断 | `runs/supplement_experiment_results_001` |

每份方法目录包含 cases、逐篇 chunks、summary 与 manifest。检索目录包含 runtime、重复推理探针、原问题和逐条 results。完整池、共同成功池分别保存，不能把重复池计作新样本。原始中文没有转简体后参与实验；简体转换仅供页面阅读。

更新成本按同篇、同方法、上一版本精确输入缓存计算；工程向量缓存不参与研究节省量。主组实际编码 1098 个不同输入，疑点组 330 个；包含问题和块，另有模型探针。输入计数不是实测更新时间。各组 `_replay` 目录为原配置重放，复用已生成向量，不称再次生成全部向量。

## 复跑到新目录

先准备本地原文与锁定模型资产。可运行 `uv sync --locked --extra embedding` 安装锁定环境。以下从仓库根目录执行，不访问新语料、不调用外部生成模型。

复制实验计划，**只换输入与输出目录**，不要覆盖已有结果：

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
p = json.loads(Path('configs/supplement_experiment_001.json').read_text())
p['input_output'] = 'runs/supplement_inputs_local_001'
p['comparison_output_prefix'] = 'runs/supplement_comparison_local_001'
p['retrieval_output_prefix'] = 'runs/supplement_retrieval_local_001'
p['report_output'] = 'runs/supplement_results_local_001'
output = Path('data/interim/supplement_plan_local_001.json')
with output.open('x', encoding='utf-8') as f:
    json.dump(p, f, ensure_ascii=False, indent=2)
PY
.venv/bin/python scripts/supplement_experiment.py --plan data/interim/supplement_plan_local_001.json
```

分片可以分别运行；两个向量进程依次运行，避免争用本机内存：

```bash
for cohort in primary_ai_consistent source_uncertain_diagnostic; do
  .venv/bin/python scripts/comparison_run.py \
    --sources "runs/supplement_inputs_local_001/$cohort" \
    --questions "runs/supplement_inputs_local_001/$cohort/questions.json" \
    --calibration runs/length_calibration_001 \
    --output "runs/supplement_comparison_local_001_$cohort"
  .venv/bin/python scripts/dense_retrieval.py \
    --comparison "runs/supplement_comparison_local_001_$cohort" \
    --questions "runs/supplement_inputs_local_001/$cohort/questions.json" \
    --output "runs/supplement_retrieval_local_001_$cohort" --device mps
done
.venv/bin/python scripts/supplement_results.py \
  --plan data/interim/supplement_plan_local_001.json \
  --output runs/supplement_results_local_001
```

运行器拒绝输入 hash 改动和目录覆盖。不同运行设备或参数应另立条件并记录，不能改写原运行。仅复制 Git 仓库不能重现本地原文与模型，部署页面则不需要模型；启动方式见 [前端说明](../web/review/README.md)。

下一步处理中文大改动来源和实际块长偏差。正式自然编辑量与更新放大率仍为 NA，不恢复用户逐题填写作为前置条件。
