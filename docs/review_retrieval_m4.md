# 审稿修订检索：在 Apple M4 上运行（review_sensitivity_002）

> **已执行（2026-10-20，D058）。** 两个重叠条件已在 M4 上完成并回传核验（结果见 `reports/review_overlap_002.md`）；本文件保留为运行记录。只跑两个重叠条件 `fixed_overlap_32`、`fixed_overlap_64`。计划 001 的 `step_down`、`step_up` 检索条件已取消（D057），不运行；审稿人 1a 按澄清写法处理。

目的：按 [`configs/review_sensitivity_002.json`](../configs/review_sensitivity_002.json) 的 `retrieval_conditions`，对 fixed 304 token 加 32 或 64 token 重叠的两个条件做冻结 BGE-M3 检索，然后把结果发回。recursive（400）与 CDC（176/352）用冻结设置。只跑主组三批（batch3_primary、comparison、supplement_primary），问题和标签沿用冻结版本，预算 2048（重叠文本每次打包都计入），候选上限 100。

分块已在开发机上准备完毕（`runs/review_sensitivity_chunks_002`，不入库）：`fixed_overlap_64` 的分块与计划 001 的准备逐字节一致，fixed 行与成本网格的重叠行一致，recursive 与 CDC 行与 `paper_summary_002` 完全相同。M4 会重新分块一次，`retrieve` 先用参考索引 [`configs/review_sensitivity_002_expected_chunks_index.json`](../configs/review_sensitivity_002_expected_chunks_index.json) 逐目录比对 manifest hash，不一致就停止。该文件只含 hash、文章 ID 和失败列表。

## 1. 前提

- 仓库切到 `paper/reviewer-revision-20261019`，拉到协调者告知的提交，`git status` 干净。
- 安装环境时必须带 `--extra embedding`。只运行 `uv sync --locked` 会移除 torch 等模型依赖。
- 下列文件不在 Git 中，须已在 M4 上。脚本会核对 hash，缺失或不符时停止：
  - 模型：`.cache/models/bge-m3-5617a9f/` 下 7 个文件（BAAI/bge-m3 revision `5617a9f61b028005a4858fdac845db406aefb181`，清单见 `manifests/bge_m3_runtime_001.json`）。代码只用 `local_files_only=True` 从这个目录加载，不会自动下载。
  - 分词器：`.cache/tokenizers/bge-m3.json`。
  - Steadlith 源码：`data/raw/steadlith_assessment_001/src/steadlith/`、`data/raw/steadlith_runtime_001/_legacy_wire.py`。
  - 冻结运行：`runs/paper_summary_002/`；主组分块 `runs/comparison_002`、`runs/supplement_comparison_001_primary_ai_consistent`、`runs/supplement_comparison_005_primary_ai_consistent`；以及问题来源 `runs/dense_retrieval_002`、`runs/supplement_retrieval_001_primary_ai_consistent`、`runs/supplement_retrieval_005_primary_ai_consistent`（只读其中的 `questions.json`）。诊断组目录不需要。
- 运行时保持接通电源，关闭其他占内存的大程序。

## 2. 命令（在仓库根目录，zsh）

```zsh
git fetch origin
git switch paper/reviewer-revision-20261019
git pull --ff-only
uv sync --locked --extra embedding
```

预检。几十秒内核对全部冻结输入、问题绑定、模型文件 hash 和 MPS；最后应输出 `torch 2.8.0 mps True` 和 `preflight ok`：

```zsh
.venv/bin/python - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
import review_sensitivity as rs
from dataset_pilot import digest, read_json
from dense_retrieval import verify_model
from steadlith_adapter import load_core
root = rs.ROOT
plan, _ = rs.load_plan(root / "configs/review_sensitivity_002.json")
rs.load_meter(plan)
load_core(root)
for b in plan["batches"]:
    if b["role"] == "primary":
        folder, _ = rs.frozen_batch(b)
        q = root / b["retrieval"] / "questions.json"
        if digest(q.read_bytes()) != read_json(folder / "manifest.json")["question_source_binding_sha256"]:
            raise ValueError(f"questions changed: {q}")
verify_model(root, read_json(root / "manifests/bge_m3_runtime_001.json"))
import torch
print("torch", torch.__version__, "mps", torch.backends.mps.is_available())
print("preflight ok")
PY
```

分块。输出到新目录，不要用开发机的目录名：

```zsh
caffeinate -i .venv/bin/python scripts/review_sensitivity.py prepare \
  --plan configs/review_sensitivity_002.json \
  --output runs/review_sensitivity_chunks_m4_002
```

检索前先把已有向量缓存移开，让两个条件中 recursive 和 CDC 的对照真正重新推理，而不是读取冻结运行的缓存向量。原缓存保留为备份；目录不存在时 `mv` 会报错，可以忽略：

```zsh
mv .cache/embeddings/comparison_001 .cache/embeddings/comparison_001.before_review_002
caffeinate -i .venv/bin/python scripts/review_sensitivity.py retrieve \
  --plan configs/review_sensitivity_002.json \
  --chunks runs/review_sensitivity_chunks_m4_002 \
  --output runs/review_sensitivity_retrieval_002 \
  --device mps \
  --expected-index configs/review_sensitivity_002_expected_chunks_index.json \
  2>&1 | tee runs/review_sensitivity_retrieval_002.log
```

汇总（可选，开发机也能用发回的结果自行运行）：

```zsh
.venv/bin/python scripts/review_sensitivity.py summarize \
  --plan configs/review_sensitivity_002.json \
  --chunks runs/review_sensitivity_chunks_m4_002 \
  --retrieval runs/review_sensitivity_retrieval_002 \
  --output runs/review_sensitivity_retrieval_002_summary.json
```

## 3. 预计耗时

以下是估算，均未在 M4 上实测。

- **分块**：开发机（2 vCPU）准备两个重叠条件约 31 分钟；M4 应明显更快，预计 10–20 分钟。
- **检索**：两个条件共 6 个目录。缓存移开后每个条件都要编码三法全部块（约占冻结 9 个目录编码量 469 万 token 的三分之一多一点），按冻结 M4 运行的吞吐量 1,612–1,868 token/秒（`supplement_retrieval_005`：855,192 token / 531 秒；`_001`：316,571 token / 169 秒）估算每个条件约 15–20 分钟，加 6 次模型加载，合计约 35–50 分钟。

## 4. 发回什么

只发检索输出目录和日志：

```zsh
COPYFILE_DISABLE=1 tar -czf review_sensitivity_retrieval_002.tgz \
  runs/review_sensitivity_retrieval_002 runs/review_sensitivity_retrieval_002.log
shasum -a 256 review_sensitivity_retrieval_002.tgz
```

目录内容：`fixed_overlap_32/<批次>/` 与 `fixed_overlap_64/<批次>/` 共 6 个子目录，每个含 `manifest.json`、`runtime.json`、`smoke.json`、`questions.json`、`results.json`，外加顶层的 `chunks_index.json`。解压前约 16–20 MB，压缩后约 2 MB（按冻结检索目录估算）。

- `results.json` 只有 ID、原文位置和 token 数，不含块文本。
- `questions.json` 含问题和答案草稿，属于受控材料。`runs/` 本已被 Git 忽略，不要提交，也不要放到公开位置。
- 不要发回 `runs/review_sensitivity_chunks_m4_002`。它包含文章全文，而且已由参考索引证明与开发机的分块逐字节一致。
- 同时把 `shasum` 的输出和实际使用的目录名一并告知。

## 5. 常见故障

- **`Prepared chunks differ from the reference preparation`**：M4 的分块与参考不一致。不要修改参考文件或 hash。先确认提交号和 `git status`，并确认环境由 `uv sync --locked --extra embedding` 安装；然后把 `runs/review_sensitivity_chunks_m4_002/index.json` 发回比对，该文件只含 hash。
- **冻结输入不一致**：报错为 `paper_summary_002 manifest changed`、`Frozen chunk run changed`、`Source run hash mismatch`、`Tokenizer hash mismatch`、`Pinned Steadlith source hash mismatch`、`questions changed` 或 `FileNotFoundError: runs/...`，说明冻结输入缺失或被改动。从原备份恢复对应目录，不要回填 hash。
- **模型缺失**：报错为 `FileNotFoundError: .cache/models/...` 或 `Model asset hash/size mismatch`。权重可用 `.venv/bin/python scripts/download_pinned_model.py` 下载，下载时分段校验；其余小文件按 `manifests/bge_m3_runtime_001.json` 中的 URL 放到对应路径，hash 不符的文件不得使用。
- **`MPS was requested but is unavailable`**：运行 `.venv/bin/python -c "import platform, torch; print(platform.machine(), torch.__version__, torch.backends.mps.is_available())"`，应输出 `arm64 2.8.0 True`。不要擅自改用 `--device cpu`，CPU 属于另一个运行条件，须先和协调者确认。
- **`FileExistsError`**：输出目录已存在，脚本不会覆盖。`retrieve` 中断后，请用新目录名重跑（例如 `runs/review_sensitivity_retrieval_003`，日志名一起改）。已算出的向量留在缓存里，重跑更快。`prepare` 只接受不存在的目录或空目录。
- **`Repeated inference exceeded predeclared 1e-6 tolerance`**：MPS 重复推理结果不一致。保留日志发回，不要绕过。
