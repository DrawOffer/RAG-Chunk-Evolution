#!/usr/bin/env python3
"""Inspect a local arXivEdits sentence-alignment JSON without emitting source text."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import random
import statistics


def inspect(path, seed=17, sample_size=5, source_revision=None):
    raw = path.read_bytes()
    documents = json.loads(raw)
    if not isinstance(documents, dict) or not documents:
        raise ValueError("Expected a nonempty object keyed by document ID")
    versions = {}
    lengths = []
    licenses = collections.Counter()
    pairs = 0
    for doc_id, document in documents.items():
        if not isinstance(document, dict):
            raise ValueError(f"Invalid document object: {doc_id}")
        keys = sorted((key for key in document if key.isdigit()), key=int)
        if not keys:
            raise ValueError(f"No text versions: {doc_id}")
        for key in keys:
            sentences = document[key]
            if not isinstance(sentences, dict) or not all(isinstance(x, str) for x in sentences.values()):
                raise ValueError(f"Expected sentence ID to text mapping: {doc_id}/{key}")
            lengths.append(sum(len(text.split()) for text in sentences.values()))
        versions[doc_id] = keys
        pairs += sum(int(right) == int(left) + 1 for left, right in zip(keys, keys[1:]))
        license_map = document.get("license", {})
        if not isinstance(license_map, dict):
            raise ValueError(f"Invalid license mapping: {doc_id}")
        licenses.update(license_map.values())
    sample = []
    for doc_id in random.Random(seed).sample(sorted(documents), min(sample_size, len(documents))):
        document = documents[doc_id]
        keys = versions[doc_id]
        texts = [text for key in keys for text in document[key].values()]
        sample.append({
            "document_id": doc_id,
            "text_versions": keys,
            "license_versions": sorted(document.get("license", {}), key=int),
            "sentences": [len(document[key]) for key in keys],
            "words": [sum(len(text.split()) for text in document[key].values()) for key in keys],
            "alignment_edges": len(document.get("alignment", [])),
            "heading_sentence_count": sum(text.startswith("#") for text in texts),
            "placeholder_counts": {marker: sum(text.count(marker) for text in texts)
                                   for marker in ["[MATH]", "[EQUATION]", "[REF]", "[CITATION]"]},
        })
    return {
        "schema_version": "arxivedits-probe-v1",
        "source_repository": "https://github.com/chaojiang06/arXivEdits",
        "source_revision": source_revision,
        "source_filename": path.name,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw),
        "documents": len(documents),
        "text_versions": sum(map(len, versions.values())),
        "numerically_consecutive_version_pairs": pairs,
        "text_version_count_histogram": dict(sorted(collections.Counter(map(len, versions.values())).items())),
        "license_version_count_histogram": dict(sorted(collections.Counter(len(d.get("license", {})) for d in documents.values()).items())),
        "license_url_counts": dict(sorted(licenses.items())),
        "length_unit": "whitespace-separated words; not embedding tokens",
        "version_length_summary": {"min": min(lengths), "median": statistics.median(lengths), "max": max(lengths)},
        "sample_seed": seed,
        "sample": sample,
        "full_text_completeness_audited": False,
        "alignment_accuracy_audited": False,
        "pair_usability_audited": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--sample-size", type=int, default=5)
    parser.add_argument("--source-revision")
    args = parser.parse_args()
    if args.sample_size < 0:
        parser.error("--sample-size must be nonnegative")
    result = inspect(args.input, args.seed, args.sample_size, args.source_revision)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        # Historical output must be assigned a new path instead of overwritten.
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
        print(f"Wrote {args.output}: {result['documents']} documents, {result['text_versions']} versions")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
