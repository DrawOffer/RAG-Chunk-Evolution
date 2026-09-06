# Research Brief

## Scientific question
Most RAG chunking research evaluates one static snapshot. Real knowledge bases evolve. A local edit may change boundaries outside the actual edit region, invalidate unchanged chunk embeddings, and trigger unnecessary index writes.

We study:
> When documents evolve, do chunking methods that are strong on static documents remain good choices once temporal stability, re-embedding cost, and retrieval quality are considered jointly? What mechanisms explain the differences?

## Scope
Included:
- real document-version pairs/sequences;
- chunk boundary generation;
- chunk reuse;
- independent chunk embedding invalidation;
- vector/index update workload;
- frozen downstream retrieval evaluation;
- mechanism analysis.

Excluded from the core method:
- Dense/Sparse/BM25 fusion optimization;
- reranking;
- factual-conflict handling;
- generation-method design.

## RQs
**RQ1 Temporal stability:** How much boundary churn and re-embedding amplification does the same local edit cause under different chunking paradigms?

**RQ2 Static vs dynamic ranking:** Are methods strongest on static retrieval still strongest after maintenance cost and repeated revisions are counted?

**RQ3 Mechanisms:** Which factors explain instability: position dependence, separator/hierarchy changes, local semantic thresholds, global document context/statistics, chunk-size constraints, edit type, and edit position?

**RQ4 Trade-off:** What Pareto frontier exists among retrieval quality, boundary stability, re-embedding volume, index writes, and update latency/cost?

## Hypotheses to test, not assume
- H1: fixed windows are especially sensitive to insertions/deletions.
- H2: structure-aware methods are locally stable for ordinary text edits but can be sensitive to heading/list/table structure edits.
- H3: globally conditioned segmentation can exhibit non-local changes after local edits.
- H4: CDC/KARA-style methods reduce recomputation but may trade off semantic/structural quality.
- H5: the best static method is not necessarily the best dynamic method.

## Scientific value without a new algorithm
The paper can stand as an empirical study if it contributes:
1. a reliable content-aligned temporal-stability evaluation construct;
2. mechanistic evidence explaining differences;
3. decision-relevant quality/maintenance trade-offs.

A leaderboard alone is insufficient.

## Important novelty boundary
Do not pre-commit to a DAG/shortest-path incremental chunking algorithm. KARA already publicly uses a candidate-chunk DAG and shortest-path optimization to maximize chunk reuse.
