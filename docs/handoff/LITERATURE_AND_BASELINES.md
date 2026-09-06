# Literature and Baseline Map

Codex must verify exact citation metadata, publication status, code, and licenses before freezing the protocol.

## Static RAG chunking
1. **Is Semantic Chunking Worth the Computational Cost?** — Findings of NAACL 2025.
   - Empirical-study precedent: chunking benefit vs cost.

2. **Document Segmentation Matters for Retrieval-Augmented Generation** — Findings of ACL 2025.
   - PIC; document-aware segmentation.
   - Useful as a global/document-conditioned baseline.

3. **Adaptive Chunking: Optimizing Chunking-Method Selection for RAG** — LREC 2026.
   - Useful intrinsic chunk-quality dimensions and adaptive behavior.

4. **HiChunk: Evaluating and Enhancing Retrieval Augmented Generation with Hierarchical Chunking** — ACL 2026.
   - Useful benchmark/evidence-density ideas.

5. **Late Chunking: Contextual Chunk Embeddings Using Long-Context Embedding Models**.
   - Boundary case: unchanged chunk text can still get a changed vector because representation depends on surrounding context.

## Version reuse / content-defined chunking
6. **A Low-Bandwidth Network File System** — SOSP 2001.
   - Classic local-resynchronization/version-reuse motivation.

7. **FastCDC: A Fast and Efficient Content-Defined Chunking Approach for Data Deduplication** — USENIX ATC 2016.
   - Strong update-locality baseline/inspiration.
   - Optimizes reuse, not semantic quality.

8. **KARA — Knowledge-Aware Reembedding Algorithm** — open-source implementation; verify peer-reviewed status.
   - Direct prior work.
   - Public design: candidate chunk DAG, reuse-aware edge cost, shortest-path optimization.
   - Must be baseline/audited prior art.

## Dynamic vector index maintenance
9. **FreshDiskANN**
10. **SPFresh**
- These start after vectors change. Our study asks which vectors need to change.

## Revision datasets / papers
11. **arXivEdits: Understanding the Human Revision Process in Scientific Writing** — EMNLP 2022.
12. **Understanding Iterative Revision from Human-Written Text (IteraTeR)** — ACL 2022.
13. **ARIES: A Corpus of Scientific Paper Edits Made in Response to Peer Reviews** — ACL 2024.

## Minimum baseline families
- fixed-size token window;
- recursive/paragraph/separator-based;
- local semantic chunking;
- document-aware/global semantic segmentation;
- structure-aware chunking (LinkRag pinned version);
- token/word CDC adaptation;
- KARA.

Optional:
- Adaptive Chunking;
- hierarchical chunking;
- Late Chunking as a separate representation-stability sensitivity study.

## LinkRag's role
LinkRag is a real-system structure-aware case study, not the source of generality.
Freeze its exact Git SHA, tokenizer, chunking config, stage-two setting, and protected-element behavior.
