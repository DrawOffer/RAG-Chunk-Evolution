# RAG Chunk Evolution — Research Handoff

## Working topic
**静态文档上表现较好的 RAG 分块方法，在真实文档持续修订时，是否仍能保持合理的检索质量与维护成本？差异由什么机制决定？**

Working title:
**Chunking Under Document Evolution: A Systematic Study of Temporal Stability, Update Amplification, and Retrieval Quality in RAG**

## Execution
Primary environment: **Codex**.
Use Work as a supplement for literature search, dataset/license checks, and research-note synthesis.

Suggested repo: `ql-link/RAG-Chunk-Evolution`.

Keep this repo independent from `LinkRag-Eval`. LinkRag should appear only as a pinned structure-aware baseline adapter.

## Principle
Phase 1 is empirical:
1. establish whether temporal instability is real and method-dependent;
2. quantify update amplification;
3. explain mechanisms;
4. study retrieval-quality vs maintenance-cost trade-offs.

Only after this should a new algorithm be considered.

## Files
- `RESEARCH_BRIEF.md`
- `LITERATURE_AND_BASELINES.md`
- `DATASETS_AND_PROTOCOL.md`
- `METRICS_AND_STATS.md`
- `REPO_BLUEPRINT.md`
- `CODEX_START_HERE.md`
- `research_manifest.example.yaml`
