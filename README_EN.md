<div align="center">

# RAG Chunk Evolution

Studying chunk stability, maintenance cost, and retrieval quality as documents evolve.

</div>

> **Archived (2026-10-29)**: this repository is now only the archive and reproduction entry point for the C060 paper (AIBDCC 2026, arXiv 2610.31019). Further work continues in `ottercoconut/embeddings-under-edit` (private), which carries a full copy of these docs and a read-only snapshot of `configs/`, `manifests/`, `reports/` at commit `8f7e833`. See `docs/decision_log.md` D062 and D063 in the new repository. `runs/` was never committed here; the frozen C060 runs exist only on the authors' machine.

<p align="center"><a href="./README.md">简体中文</a> · <b>English</b></p>

**Previous development run: 26 Chinese and English Wikipedia articles, three chunkers, and actual frozen-model retrieval.** The cohort has 11 Chinese and 15 English articles, separate from six calibration articles. All 52 questions remain agent-authored drafts awaiting human validation. The earlier 402 cases from six exposed articles were rerun with frozen parameters. [Results and limits](./reports/comparison_001.md)

**The previous six-item review and its records remain available.** [Study progress](http://127.0.0.1:8876/?view=study) · [Previous review](http://127.0.0.1:8876/next/) · [Instructions](./docs/human_review_004.md). Progress is shared; the previous eighteen-item packet and its records are preserved.

CDC fails on 1/26 articles. Actual median chunk lengths drift by about 17–19% across methods on the comparison cohort; draft questions also show a ceiling effect. Human evidence validation and independent natural alignment audits remain incomplete. These are exploratory results, not superiority or non-inferiority claims. Current protocol v0.9, metric v0.2; executed runs retain their v0.7 labels; no final held-out data used.

The [supplementary requirements](./docs/revision_dataset_requirements.md) now target 24 additional articles and 48 questions, covering edit size, changed/introduced/removed answers, and moved evidence. At least two-thirds of new questions must directly concern edited or relocated/reorganized evidence. The new supplement now contains 24 articles (12 per language), 48 questions and 96 version-level labels, drafted and independently reviewed with Luna. Chunking and frozen-model retrieval are now complete for this supplement. CDC failed on one Chinese article. On the common-success subset, recursive chunking had the lowest mean recomputation fraction; Chinese chunk-length mismatch and missing source-consistent large edits limit interpretation. [Experiment report](./reports/supplement_experiment_001.md) · [Reproduction](./docs/automatic_evaluation_002.md). Three quarters of questions concern edits; extreme-edit, changed-answer and verbatim-movement coverage still has gaps. [Supplement report](./reports/revision_supplement_001.md) · [Current workflow](http://127.0.0.1:8876/supplement/). Protocol v0.9 removes item-by-item human annotation as a prerequisite. Program checks and existing independent AI reviews support exploratory retrieval diagnostics, without claiming human gold labels. The frozen plan separates 18 articles with no AI source reservations from six source-uncertain diagnostic articles; chunkers cannot read evidence labels.

## About

A small edit can shift downstream chunk boundaries and force unchanged content to be embedded again. This project studies chunking methods on real document revisions and examines how edit types, boundary rules, document structure, and historical reuse affect maintenance cost.

This round is a bounded empirical comparison: how much unchanged content is reprocessed after a revision, why it happens, and how retrieval quality changes. The core methods are fixed, recursive, and one existing content-defined chunker (CDC). New algorithms, additional corpora, and broad method expansion are deferred. A frozen retriever measures quality.

The earlier paper corpus, five-document smoke run, three mechanism audits, and Simple English/bilingual review packets remain historical development records. They are not pooled with the new cohort. See the [report index](./reports/README.md) and [current overview](./docs/pilot_readiness_report.md).

## Research questions

| Question | Planned measurement |
| --- | --- |
| How much is reprocessed? | Complete input tokens and unchanged-source recomputation, alongside edit volume and actual chunk lengths |
| What explains it? | Rewrites, deletion seams, boundary changes, old chunk layouts, and source/alignment issues |
| How does retrieval change? | AI-reviewed sufficient evidence under one model, corpus pool, and token budget; exploratory only |

The primary regime uses independent chunk embeddings. Reuse requires an identical **complete embedding input and model configuration**. Natural revisions and controlled edits are reported separately; inference clusters observations by document. CDC is required in the core comparison. KARA requires an integration assessment and a supplementary comparison if compatible; its absence must constrain the claims. See [protocol v0.9](./docs/research_protocol.md).

## Initial experiments

1. **Measurement validation**: at least 12 hand-computable contract types. Formal natural alignment metrics remain NA until independently validated; that does not block exact-input workload counts or AI-label retrieval diagnostics.
2. **Core comparison**: target 20–30 Chinese and English Wikipedia articles combined, reported by language, excluding parameter-calibration documents; fixed, recursive, and one existing CDC implementation. Freeze selection, comparable actual lengths, and configurations before comparison.
3. **Quality and reporting**: 30–50 distinct questions across at least 10 articles, program-checked and AI-reviewed per version for exploratory analysis; one frozen model, workload and quality differences, causal evidence within controlled interventions, and uncertainty.

These are exploratory acceptance targets. The 26-article/52-question draft run is complete, but human review and full acceptance remain pending; counts do not guarantee statistical adequacy. All 75 original dev documents remain development data; none are relabeled final. The larger P1 / Main study is deferred. Protocol v0.7 freezes the development comparison while metric formulas remain v0.2; historical runs retain their original labels. See the [protocol](./docs/research_protocol.md) and [readiness report](./docs/pilot_readiness_report.md).

## Architecture and related projects

Planned flow: document versions → source coordinates and alignment → stateless / stateful adapters → shared reuse and cost accounting → frozen retrieval evaluation → reproducible reports.

| Repository | Role |
| --- | --- |
| [ql-link/RAG-Chunk-Evolution](https://github.com/ql-link/RAG-Chunk-Evolution) | Independent protocol, evaluation harness, and experiment records |
| [ql-link/LinkRag](https://github.com/ql-link/LinkRag) | Deferred structure-aware baseline; pin a Git SHA and use chunking capabilities only if resumed |

Fusion, reranking, and factual-conflict methods from LinkRag-Eval are outside scope. LinkRag's native derived chunks and content transformations need explicit treatment; it cannot automatically be treated as a lossless partitioner. See the [baseline plan](./docs/baseline_plan.md).

## Documentation

The detailed working documents are currently in Chinese.

| Document | Contents |
| --- | --- |
| [Current research direction](./docs/current_direction.md) | Three questions, required and deferred work, deliverables, and claim limits |
| [Dataset pilot 001](./docs/dataset_pilot_001.md) | Source checks, five-document smoke input, quarantine reasons, evidence format, and reproduction |
| [Basic chunking pilot 001](./docs/chunking_pilot_001.md) | Actual fixed/recursive rules, reuse assumptions, outputs, and reproduction |
| [Update-amplification diagnostic 001](./reports/update_amplification_pilot_001.md) | Automatic edit and recomputation estimates for five papers, limitations, and three agent-reviewed cases |
| [1309.7626 case audit](./reports/revision_case_1309_7626_001.md) | Exact unchanged-payload witnesses, PDF checks, an extraction issue, and separate controlled edits |
| [Two follow-up cases](./reports/revision_followup_002.md) | Boundary propagation limits, deletion seams, and upstream extraction tracing |
| [Run report index](./reports/README.md) | Executed data preparation, chunking, and automatic diagnostics, separate from formal evaluation |
| [Research protocol](./docs/research_protocol.md) | Phases, controls, retrieval, statistics, and go/no-go criteria |
| [Metric definitions v0.2](./docs/metric_definitions.md) | Character-gap alignment, token accounting, reuse, propagation, and edge cases |
| [Core metric contracts 001](./reports/core_metric_contracts_001.md) | 20 authored cases, 13 tokenizer checks, deletion/repetition/movement, and explicit NA handling |
| [Metric validation plan](./docs/metric_validation.md) | Completed core contracts and pending natural audits and extensions |
| [Dataset feasibility](./docs/arxivedits_feasibility.md) | arXivEdits schema inspection, limitations, and follow-up work |
| [Literature audit](./docs/literature_audit.md) | Primary sources, publication status, code, licenses, and overlap |
| [Current work overview](./docs/pilot_readiness_report.md) | Research purpose, completed work, remaining gates, and next acceptance criteria |
| [Decision log](./docs/decision_log.md) | Protocol changes and unresolved decisions |
| [Example manifest](./research_manifest.example.yaml) | Planning configuration with unresolved fields; not a frozen run |
| [References](./references.bib) | Importable BibTeX; not synchronized with Zotero in this pass |

The [original handoff](./docs/handoff/INDEX.md) is retained for provenance. Current execution follows the documents above.

## Runnable material

See the [retrieval run record](./docs/retrieval_diagnostic_001.md) for the current local workflow and [workbench instructions](./web/review/README.md) for deployment. Model execution uses `uv sync --locked --extra embedding`; ordinary sync may remove those optional dependencies. The commands below retain the historical paper workflow.

The dataset pilot fetches pinned development assets, reconstructs source coordinates, and validates a small pack. Use Python 3.12+ and uv from the repository root:

    uv sync --locked
    uv run python scripts/dataset_pilot.py fetch
    uv run python scripts/dataset_pilot.py build --output data/processed/pilot_local_001
    uv run python scripts/dataset_pilot.py validate --output data/processed/pilot_local_001
    uv run pytest -q

Open review.html in the output directory. Use a new output directory for each build. PDF retrieval and source-audit instructions are in the [dataset card](./docs/dataset_pilot_001.md). This does not run models or compare chunkers.

Run the two basic chunkers on the reconstructed pack, then open review.html in the new run directory:

    uv run python scripts/chunking_pilot.py --pack data/processed/pilot_local_001 --output runs/chunking_local_001

This uses the frozen five-paper smoke inputs and measures potential exact-payload reuse without executing a model. [Configuration and output fields](./docs/chunking_pilot_001.md)

Run the automatic update-amplification diagnostic on the same pack:

    uv run python scripts/update_amplification_pilot.py --pack data/processed/pilot_local_001 --output runs/update_amplification_local_001

Use a new output directory each time and inspect `summary.json` and `report.md`. The script reruns both basic chunkers and estimates edit and recomputation coverage using hierarchical text matching. It calls neither an embedding model nor an external LLM. Automatic alignment has not been human-audited and does not replace formal ER/UAF metrics. [Diagnostic scope and results](./reports/update_amplification_pilot_001.md)

Validate the core accounting without reading paper corpora or calling a model:

    uv run --locked python scripts/metric_contract_validation.py --output runs/core_metrics_local_001

This requires the authored fixtures and local hash-pinned tokenizer. It retains protocol snapshots and failed manifests and refuses existing output directories. [Scope and results](./reports/core_metric_contracts_001.md)

The original standard-library schema probe remains available:

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

It outputs document/version counts, word-length summaries, license fields, and structural summaries for a seeded sample, without source text. The inspected revision and SHA-256 are in the [manifest](./manifests/arxivedits_dev_probe.json). See [data/README.md](./data/README.md) for download and storage conventions.

## Licensing and contributions

A project license has not been selected. The repository is private. External papers, code, model weights, and datasets retain their own licensing records. Original tooling, configurations, source links, and aggregate metadata are tracked; corpus text, PDFs, tokenizer files, and the local review page remain in ignored directories.

Submit changes through a separate branch and pull request. Version metric changes, update the decision log, preserve failures and negative results, and never overwrite historical reports.
