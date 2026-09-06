# Repository Blueprint

Suggested repo:
`ql-link/RAG-Chunk-Evolution`

```text
RAG-Chunk-Evolution/
├── README.md
├── AGENTS.md
├── pyproject.toml
├── configs/
│   ├── datasets/
│   ├── chunkers/
│   ├── embeddings/
│   └── experiments/
├── data/
│   ├── README.md
│   ├── raw/          # gitignored
│   ├── interim/      # gitignored
│   └── processed/    # manifests tracked, bulk data usually ignored
├── src/chunkevo/
│   ├── datasets/
│   ├── alignment/
│   ├── chunkers/
│   │   ├── protocol.py
│   │   ├── fixed.py
│   │   ├── recursive.py
│   │   ├── semantic.py
│   │   ├── cdc.py
│   │   ├── kara_adapter.py
│   │   └── linkrag_adapter.py
│   ├── metrics/
│   ├── retrieval_eval/
│   ├── experiments/
│   └── reporting/
├── scripts/
├── tests/
├── runs/             # gitignored
├── reports/          # summarized reports tracked
├── docs/
│   ├── research_protocol.md
│   ├── literature_map.md
│   ├── dataset_card.md
│   ├── metric_definitions.md
│   └── decision_log.md
└── manifests/
```

Common adapter concept:

```python
class Chunker(Protocol):
    name: str
    def split(self, document: StructuredDocument) -> list[Chunk]: ...
```

The evaluation harness, not the chunker, owns:
- old/new alignment;
- reuse calculation;
- temporal-stability metrics;
- retrieval evaluation.

## LinkRag integration
Use a pinned adapter/dependency. Record repo URL, Git SHA, chunking configuration, tokenizer, and relevant flags.

## Reproducibility
Every run stores:
- git SHA + dirty status;
- dataset manifest/hash;
- chunker config;
- embedding config;
- package lock;
- random seeds;
- metric version;
- output hashes.

Never overwrite historical run/report directories.
