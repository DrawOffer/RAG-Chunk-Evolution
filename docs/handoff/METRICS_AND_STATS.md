# Metrics and Statistical Plan

## Edit Ratio
\[
ER = \frac{\text{changed tokens}}{\text{document tokens}}
\]

## Unchanged-Region Boundary Churn (URBC)
For aligned unchanged adjacent atomic units comparable across both versions, record whether a chunk boundary exists between them.

\[
URBC =
\frac{\#\text{unchanged comparable adjacencies whose boundary state changed}}
{\#\text{unchanged comparable adjacencies}}
\]

This asks whether segmentation changed where content did not.

## Re-Embedding Ratio (RER)
\[
RER =
\frac{\text{tokens requiring embedding again}}
{\text{tokens in the new document}}
\]

Also report re-embedded chunk count and embedding-call count.

## Update Amplification Factor (UAF)
\[
UAF =
\frac{\text{unchanged tokens invalidated by the update}}
{\text{tokens actually changed}}
\]

Handle near-zero denominators explicitly.

## Propagation Radius (PR)
Distance from true edit region to the farthest changed boundary / affected unchanged unit.

Report:
- atomic-unit distance;
- token distance;
- fraction of document length.

## Index Write Amplification
Count and normalize:
- vector deletes;
- vector upserts;
- metadata/index writes.

## Retrieval quality
On a frozen evidence-grounded subset:
- Recall@K;
- MRR@K;
- nDCG@K when graded relevance exists.

## Cumulative maintenance cost
For a version sequence:
\[
CMC_T = \sum_{t=1}^{T} C(D_{t-1}\rightarrow D_t)
\]

Report cumulative re-embedded tokens, calls, index writes, and optionally wall time.

## Pareto analysis
Plot:
- retrieval quality vs RER;
- quality vs cumulative embedding cost;
- URBC vs quality;
- UAF vs edit size.

## Statistics
Use document-aware inference:
- paired bootstrap clustered by document;
- cluster-robust confidence intervals;
- mixed-effects regression for mechanisms.

Example:
\[
\log(1+UAF) \sim
Chunker + EditType + EditSize + DocumentLength +
StructureDensity + Chunker:EditType + (1|Document)
\]

## Mechanism probes
Controlled experiments should isolate:
- position shift;
- separator changes;
- heading hierarchy changes;
- local semantic perturbation;
- global summary/statistic perturbation;
- contextual-embedding perturbation.

This mechanism layer is what turns a benchmark into a scientific study.
