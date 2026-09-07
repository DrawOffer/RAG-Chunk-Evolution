<div align="center">

# RAG Chunk Evolution

Studying chunk stability, maintenance cost, and retrieval quality as documents evolve.

</div>

<p align="center"><a href="./README.md">简体中文</a> · <b>English</b></p>

## About

A small edit can shift downstream chunk boundaries and force unchanged content to be embedded again. This project studies chunking methods on real document revisions and examines how edit types, boundary rules, document structure, and historical reuse affect maintenance cost.

The study concerns ingestion and indexing. A frozen retriever measures downstream quality. The first phase is empirical; a new algorithm will be considered only if a reproducible failure remains after strong existing baselines.

**Status as of 2026-09-07, including merged PR #5: small-scale data preparation, basic chunking, and an automatic update-amplification diagnostic are runnable. Measurement validation remains incomplete; formal P0 has not started.** A ten-document, twenty-version development pack has been reconstructed, with preliminary checks against original PDFs. Three documents are quarantined for extraction-scope problems; five are prose smoke candidates, with one stress sample and one identical-text control. Five draft questions have ten version-specific evidence records; human review and formal evaluation remain incomplete. [Dataset card](./docs/dataset_pilot_001.md) · [Data findings](./reports/dataset_pilot_001.md)

Both versions of those five papers have been split with fixed and recursive baselines. The new versions contain 77 and 95 chunks respectively, with 0 and 28 exact old-payload matches. All supplied source characters are preserved. [Chunking specification](./docs/chunking_pilot_001.md) · [Run report](./reports/chunking_pilot_001.md)

The latest automatic diagnostic estimates edit fractions of 0.69% and 4.54% for two papers. All new-version characters fall in cache-miss chunks under fixed chunking, versus 65.50% and 26.61% under recursive chunking. These are character-based diagnostic estimates without human alignment review, not measured costs or formal metrics. Actual chunk lengths remain unmatched, and embeddings and retrieval have not been run; the results do not establish method superiority. [Update-amplification diagnostic](./reports/update_amplification_pilot_001.md)

Next, review sources and evidence for the five papers, prioritizing auditable edit and boundary cases for `1309.7626`, `hep-lat-0108006`, and `hep-ph-9812485`. Continue measurement validation and expand to 20–30 development documents after source checks pass. See the [current research direction](./docs/current_direction.md) for research decisions and the [current work overview](./docs/pilot_readiness_report.md) for progress and acceptance criteria.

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

These are planned sample sizes, not completed runs. Acceptance criteria are in the [protocol](./docs/research_protocol.md) and [readiness report](./docs/pilot_readiness_report.md).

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
| [Current research direction](./docs/current_direction.md) | Core questions, sequence of work, and criteria for considering a new algorithm |
| [Dataset pilot 001](./docs/dataset_pilot_001.md) | Source checks, five-document smoke input, quarantine reasons, evidence format, and reproduction |
| [Basic chunking pilot 001](./docs/chunking_pilot_001.md) | Actual fixed/recursive rules, reuse assumptions, outputs, and reproduction |
| [Update-amplification diagnostic 001](./reports/update_amplification_pilot_001.md) | Automatic edit and recomputation estimates for five papers, limitations, and three cases awaiting review |
| [Run report index](./reports/README.md) | Executed data preparation, chunking, and automatic diagnostics, separate from formal evaluation |
| [Research protocol](./docs/research_protocol.md) | Phases, controls, retrieval, statistics, and go/no-go criteria |
| [Metric definitions v0.2](./docs/metric_definitions.md) | Character-gap alignment, token accounting, reuse, propagation, and edge cases |
| [Metric validation plan](./docs/metric_validation.md) | Hand-computable acceptance cases |
| [Dataset feasibility](./docs/arxivedits_feasibility.md) | arXivEdits schema inspection, limitations, and follow-up work |
| [Literature audit](./docs/literature_audit.md) | Primary sources, publication status, code, licenses, and overlap |
| [Current work overview](./docs/pilot_readiness_report.md) | Research purpose, completed work, remaining gates, and next acceptance criteria |
| [Decision log](./docs/decision_log.md) | Protocol changes and unresolved decisions |
| [Example manifest](./research_manifest.example.yaml) | Planning configuration with unresolved fields; not a frozen run |
| [References](./references.bib) | Importable BibTeX; not synchronized with Zotero in this pass |

The [original handoff](./docs/handoff/INDEX.md) is retained for provenance. Current execution follows the documents above.

## Runnable material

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

The original standard-library schema probe remains available:

```bash
python3 scripts/inspect_arxivedits.py /path/to/sentence_alignment/dev.json --output /path/to/probe.json
```

It outputs document/version counts, word-length summaries, license fields, and structural summaries for a seeded sample, without source text. The inspected revision and SHA-256 are in the [manifest](./manifests/arxivedits_dev_probe.json). See [data/README.md](./data/README.md) for download and storage conventions.

## Licensing and contributions

A project license has not been selected. The repository is private. External papers, code, model weights, and datasets retain their own licensing records. Original tooling, configurations, source links, and aggregate metadata are tracked; corpus text, PDFs, tokenizer files, and the local review page remain in ignored directories.

Submit changes through a separate branch and pull request. Version metric changes, update the decision log, preserve failures and negative results, and never overwrite historical reports.
