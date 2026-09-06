# Codex — Start Here

## Research question
> Static-document chunking methods can perform well under ordinary retrieval evaluation. When the same documents undergo real iterative revision, do these methods still provide a reasonable combination of retrieval quality and maintenance cost? What mechanisms explain their different temporal stability?

## Hard boundaries
1. This is an ingestion/index-time study.
2. Do not use/develop fusion, reranker, factual-conflict, or robust-fusion methods from LinkRag-Eval.
3. LinkRag is one structure-aware baseline, not the research target.
4. Do not claim a new algorithm yet.
5. KARA is direct prior work. Audit it before proposing any DAG/shortest-path reuse method.
6. Retrieval is only a frozen evaluation instrument.

## First deliverable
Create a research repository, preferably `ql-link/RAG-Chunk-Evolution`, and produce a **Pilot Readiness Report**.

### 1. Literature audit
Verify exact citation/status/code/license for:
- Is Semantic Chunking Worth the Computational Cost?
- PIC / Document Segmentation Matters for RAG.
- Adaptive Chunking.
- HiChunk.
- Late Chunking.
- LBFS.
- FastCDC.
- KARA.
- FreshDiskANN / SPFresh.
- arXivEdits / IteraTeR / ARIES.

For each, record exact overlap with our RQ and whether it must be a baseline.

### 2. Dataset feasibility
Start with arXivEdits.
Check actual version-pair format, length distribution, alignment quality, licenses, and the share of local edits vs near-total rewrites.
Manually inspect a small random sample.

### 3. Metric prototype
Implement and test:
- atomic-unit alignment;
- URBC;
- RER;
- UAF;
- propagation radius.

Validate first on synthetic tiny documents with known edits.

### 4. Minimal baseline pilot
Implement/adapt:
- fixed-size;
- recursive/paragraph;
- one semantic chunker;
- LinkRag pinned structure-aware chunker;
- one CDC baseline.

Do not add every method immediately.

Run 20–50 documents / small transition count.

### 5. Go/no-go report
Answer:
1. Are stability differences larger than alignment/measurement noise?
2. Do they occur across multiple chunking families?
3. Do they persist after controlling for edit size?
4. Is there update amplification outside edited regions?
5. Does low churn simply come from weak chunk quality?
6. Does KARA/CDC already solve most of the practical problem?

Only then freeze the main study.

## Research discipline
- preserve negative results;
- keep real revisions separate from controlled edits;
- cluster statistics by document;
- no tuning on final held-out corpus;
- relevance labels map to source evidence, not method-specific chunk IDs;
- immutable run manifests/reports;
- maintain `docs/decision_log.md`.

## First outputs
- `docs/pilot_readiness_report.md`
- `docs/literature_audit.md`
- `docs/arxivedits_feasibility.md`
- `docs/metric_validation.md`
- `reports/pilot_001.md`
