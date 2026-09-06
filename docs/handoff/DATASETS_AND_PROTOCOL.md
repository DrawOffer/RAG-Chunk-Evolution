# Datasets and Experimental Protocol

## Data layers

### A. Real revision histories
Primary:
1. **arXivEdits** — best first corpus for full-version revision analysis.

Cross-domain:
2. **IteraTeR document-level Wikipedia/Wikinews subset** — only sufficiently long documents.

Optional:
3. **ARIES** — second scientific full-text revision corpus.
4. Wikimedia revision history — for longer sequences if needed.

### B. Controlled edits
Use held-out documents and separately report:
- paragraph insertion;
- deletion;
- local rewrite;
- heading addition/removal;
- heading-level change;
- paragraph move;
- list/table structural edit;
- prepend edit;
- near-end edit.

Never mix controlled edits with natural revisions as if they were the same evidence.

## Statistical unit
Primary unit: **document-version transition** `D_t -> D_{t+1}`.

Transitions from one document are correlated. Preserve:
- document_id;
- version IDs;
- version order/time;
- edit alignment;
- edit type;
- edit size;
- domain/source.

## Content alignment
Never compare raw absolute token positions.

Canonicalize into atomic units:
- paragraph when possible;
- sentence fallback;
- protected structural block as an atomic unit where needed.

Alignment order:
1. dataset-provided alignment;
2. exact hash;
3. normalized exact match;
4. fuzzy/semantic matching only for modified units.

Audit a random sample manually.

## Standardize chunkers
Freeze:
- tokenizer;
- target size band;
- overlap;
- semantic model;
- seeds;
- runtime dependencies;
- input cleaned text.

No method gets richer metadata unless that metadata is inherent to the method and disclosed.

## Embedding-cost regime
Primary regime: **independent chunk embedding**.

A vector is reusable only if the full embedding input plus model/configuration is identical.

Report:
- re-embedded chunks;
- re-embedded tokens;
- embedding calls;
- vector deletes/upserts;
- wall-clock time (secondary).

Late/contextual chunking must be a separate sensitivity analysis.

## Retrieval quality
Retrieval is an evaluation instrument, not the studied algorithm.

Freeze at least one dense retriever; BM25 can be a sensitivity run.
Do not use learned fusion or reranking from the other paper.

Revision datasets do not automatically give universal RAG qrels. Build a smaller quality subset whose relevance is grounded in source evidence spans / atomic units, not chunk IDs created by one tested method.

## Phases
### P0 smoke
- 20–50 documents;
- 2–3 transitions each;
- fixed, recursive, semantic, LinkRag, CDC;
- validate alignment and metrics.

### P1 pilot
- add KARA and document-aware segmentation;
- 100–300 transitions;
- check whether effects are large enough to study.

### Main
Only after P1:
- freeze methods/configs;
- process selected corpora;
- preregister primary metrics/tests;
- preserve immutable run manifests.

### Optional method phase
Only if a robust failure mode remains after strong baselines.
