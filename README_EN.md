<div align="center">

# RAG Chunk Evolution

Studying chunk stability, maintenance cost, and retrieval quality as documents evolve.

</div>

<p align="center"><a href="./README.md">简体中文</a> · <b>English</b></p>

## About

A small edit can shift downstream chunk boundaries and force unchanged content to be embedded again. This project studies chunking methods on real document revisions and examines how edit types, boundary rules, document structure, and historical reuse affect maintenance cost.

The study concerns ingestion and indexing. A frozen retriever measures downstream quality. The first phase is empirical; a new algorithm will be considered only if a reproducible failure remains after strong existing baselines.

**Status as of 2026-09-06: the minimal diagnostic harness runs end to end.** Reconstruction, exact character alignment, fixed/recursive chunking, caching, and core metrics are implemented. All 55 tests pass, including the pinned tokenizer integration test; a five-document, two-method workload diagnostic is available. Human alignment auditing, retrieval evaluation, and the protocol's P0/P1 remain incomplete. These results do not establish method superiority. [Diagnostic report](./reports/diagnostic_001.md)

## Research questions

| Question | Planned measurement |
| --- | --- |
| How far does a local edit propagate? | Content-aligned boundary changes, propagation distance, and recomputation of unchanged content |
| Does static quality ranking persist? | Evidence retrieval on initial and subsequent versions, plus cumulative maintenance cost |
| What explains differences? | Edit position, heading changes, global thresholds, size constraints, and cache scope |
| Which configurations are useful? | Cost at comparable quality, context budget, and edit size; Pareto analysis |

The primary regime uses independent chunk embeddings. Reuse requires an identical **complete embedding input and model configuration**. Natural revisions and controlled edits are reported separately; inference clusters observations by document. KARA and CDC are essential prior work. See the [protocol](./docs/research_protocol.md).

## Initial experiments

1. **Readiness and measurement validation**: establish reconstructable data and verify hand-computable boundary, reuse, and edit cases.
2. **P0 smoke**: 20–50 documents with at least one valid version pair each; fixed, recursive, semantic, LinkRag, and CDC. Report genuine sequences separately.
3. **P1 pilot**: 100–300 transitions; add KARA and document-aware segmentation, with a 60–100-question evidence-grounded quality subset.
4. **Main study freeze**: freeze splits, models, configurations, and primary tests after readiness and feasibility checks.

These are planned protocol sample sizes; the current five-document diagnostic does not satisfy P0. Acceptance criteria are in the [protocol](./docs/research_protocol.md) and [readiness report](./docs/pilot_readiness_report.md).

## Architecture and related projects

Planned flow: document versions → source coordinates and alignment → stateless / stateful adapters → shared reuse and cost accounting → frozen retrieval evaluation → reproducible reports.

| Repository | Role |
| --- | --- |
| [ql-link/RAG-Chunk-Evolution](https://github.com/ql-link/RAG-Chunk-Evolution) | Independent protocol, evaluation harness, and experiment records |
| [ql-link/LinkRag](https://github.com/ql-link/LinkRag) | Structure-aware baseline pinned to a Git SHA; chunking capabilities only |

Fusion, reranking, and factual-conflict methods from LinkRag-Eval are outside scope. LinkRag's native derived chunks and content transformations need explicit treatment; it cannot automatically be treated as a lossless partitioner. See the [baseline plan](./docs/baseline_plan.md).

## Documentation

The detailed working documents are currently in Chinese.

| Document | Contents |
| --- | --- |
| [Implemented harness](./docs/diagnostic_harness.md) | Reproduction commands, frozen inputs, traces, implementation details, and limitations |
| [First diagnostic report](./reports/diagnostic_001.md) | Five-document descriptive results, uncertainty, chunk sizes, and provenance |
| [Research protocol](./docs/research_protocol.md) | Phases, controls, retrieval, statistics, and go/no-go criteria |
| [Metric definitions v0.3](./docs/metric_definitions.md) | Character-gap alignment, token accounting, reuse, propagation, and edge cases |
| [Metric validation plan](./docs/metric_validation.md) | Hand-computable acceptance cases |
| [Dataset feasibility](./docs/arxivedits_feasibility.md) | arXivEdits schema inspection, limitations, and follow-up work |
| [Literature audit](./docs/literature_audit.md) | Primary sources, publication status, code, licenses, and overlap |
| [Readiness report](./docs/pilot_readiness_report.md) | Completed preparation and remaining gates |
| [Decision log](./docs/decision_log.md) | Protocol changes and unresolved decisions |
| [Example manifest](./research_manifest.example.yaml) | Planning configuration with unresolved fields; not a frozen run |
| [References](./references.bib) | Importable BibTeX; not synchronized with Zotero in this pass |

The [original handoff](./docs/handoff/INDEX.md) is retained for provenance. Current execution follows the documents above.

## Runnable material

Use Python 3.12+ and the locked dependencies. From the repository root:

```bash
uv sync --locked
uv run chunkevo fetch-assets --config configs/diagnostic_001.json
uv run pytest -q
uv run chunkevo diagnose --config configs/diagnostic_001.json
```

This verifies pinned data and tokenizer assets. **It does not download embedding weights or call a model.** Each unique `runs/<id>/` contains summaries, alignment and cache traces, and a local `diagnostic.html`. The real tokenizer test explicitly skips when its asset is absent, so fetch assets before testing a diagnostic run. See the [implementation guide](./docs/diagnostic_harness.md).

The original standard-library schema probe also remains available:

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

It outputs document/version counts, word-length summaries, license fields, and structural summaries for a seeded sample, without source text. The inspected revision and SHA-256 are in the [manifest](./manifests/arxivedits_dev_probe.json). See [data/README.md](./data/README.md) for download and storage conventions.

## Licensing and contributions

A project license has not been selected; the repository is currently private. External papers, code, model weights, and datasets retain their own licensing records. The repository contains original implementation, plans, source links, and aggregate results. Corpus text, tokenizer assets, and complete text traces stay in ignored local directories.

Submit changes through a separate branch and pull request. Version metric changes, update the decision log, preserve failures and negative results, and never overwrite historical reports.
