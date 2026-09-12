"""Frozen local BGE-M3 retrieval with source-bound draft evidence and a token budget."""

import argparse
import hashlib
import importlib.metadata
import json
import time
from pathlib import Path

from dataset_pilot import digest, read_json, write_json
from length_calibration import METHODS
from revision_coverage import verify_run


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_model(root, manifest):
    for asset in manifest["assets"]:
        path = (root / asset["path"]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Model asset outside project")
        if path.stat().st_size != asset["size"] or file_hash(path) != asset["sha256"]:
            raise ValueError(f"Model asset hash/size mismatch: {asset['path']}")
    if (manifest["pooling"], manifest["normalize"], manifest["query_instruction"]) != ("CLS", True, ""):
        raise ValueError("Unexpected model embedding policy")
    return (root / manifest["assets"][0]["path"]).parent


def pack_ranked(ranked, budget=2048, candidate_cap=100):
    selected, used = [], 0
    for chunk in ranked[:candidate_cap]:
        cost = chunk["input_tokens_with_special"]
        if type(cost) is not int or cost <= 0:
            raise ValueError("Invalid complete-input length")
        if used + cost <= budget:
            selected.append(chunk)
            used += cost
    return selected, used


def evidence_found(selected, label, document_id, version_id):
    if label["answerable"] is not True:
        return None
    intervals = sorted(span for c in selected if c["document_id"] == document_id
                       and c["version_id"] == version_id for span in c["source_spans"])

    def covered(start, end):
        cursor = start
        for a, b in intervals:
            if b <= cursor:
                continue
            if a > cursor:
                return False
            cursor = max(cursor, b)
            if cursor >= end:
                return True
        return False

    return any(all(covered(a, b) for a, b in alternative) for alternative in label["evidence_sets"])


def rank_diagnostics(ranked, label, document_id, version_id):
    result = {}
    for k in (5, 10, 20):
        found = evidence_found(ranked[:k], label, document_id, version_id)
        first = next((i for i, c in enumerate(ranked[:k], 1)
                      if evidence_found([c], label, document_id, version_id)), None)
        result[str(k)] = {"evidence_recall": int(found) if found is not None else None,
                          "single_chunk_mrr": (1/first if first else 0) if label["answerable"] else None}
    return result


def similarity_scores(matrix, query):
    import numpy as np

    if matrix.ndim != 2 or query.shape != (matrix.shape[1],):
        raise ValueError("Embedding shape mismatch")
    if not np.isfinite(matrix).all() or not np.isfinite(query).all():
        raise ValueError("Non-finite retrieval input")
    # Explicit float64 accumulation avoids Accelerate matmul floating-status warnings.
    # Stored/model vectors remain float32; no approximate search or learned reranking.
    scores = np.einsum("ij,j->i", matrix.astype(np.float64), query.astype(np.float64), optimize=False)
    if not np.isfinite(scores).all() or np.max(np.abs(scores), initial=0) > 1.00002:
        raise ValueError("Invalid cosine similarity output")
    return scores


def validate_questions(questions, cases):
    by_id = {c["id"]: c for c in cases}
    seen = set()
    for question in questions:
        if question["id"] in seen or not question["query_text"].strip():
            raise ValueError("Duplicate/empty question")
        seen.add(question["id"])
        case = by_id[question["case_id"]]
        if question["document_id"] != case["document_id"] or question["source_sha256"] != case["source_sha256"]:
            raise ValueError("Question source identity mismatch")
        for side in ("old", "new"):
            label = question["labels"][side]
            text = case[f"{side}_text"]
            if type(label["answerable"]) is not bool:
                raise ValueError("Answerability must be explicitly true or false")
            if label["answerable"] != bool(label["evidence_sets"]):
                raise ValueError("Answerability/evidence mismatch")
            for alternative in label["evidence_sets"]:
                if not alternative:
                    raise ValueError("Empty sufficient evidence alternative")
                end = 0
                for a, b in alternative:
                    if not (type(a) is int and type(b) is int and end <= a < b <= len(text)):
                        raise ValueError("Invalid source-bound evidence")
                    end = b
        if question["annotation_provenance"] != "agent_draft_not_human_gold":
            raise ValueError("This runner is for draft-label diagnostics only")


class Encoder:
    def __init__(self, root, device, batch_size=4):
        import numpy as np
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoModel, AutoTokenizer

        self.np, self.torch = np, torch
        self.manifest = read_json(root / "manifests/bge_m3_runtime_001.json")
        folder = verify_model(root, self.manifest)
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True, use_fast=True,
                                                       trust_remote_code=False)
        self.native = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.native.no_truncation()
        self.native.no_padding()
        self.device, self.batch_size = device, batch_size
        self.input_tokens = self.padded_tokens = 0
        if device == "mps" and not torch.backends.mps.is_available():
            raise ValueError("MPS was requested but is unavailable")
        torch.manual_seed(0)
        self.model, info = AutoModel.from_pretrained(
            folder, local_files_only=True, trust_remote_code=False, use_safetensors=False,
            torch_dtype=torch.float32, attn_implementation="eager", add_pooling_layer=False,
            output_loading_info=True,
        )
        if info["missing_keys"] or info["mismatched_keys"] or info["error_msgs"] or any(
            "pooler." not in k for k in info["unexpected_keys"]
        ):
            raise ValueError(f"Unexpected model loading diagnostics: {info}")
        self.model.eval().to(device)
        self.runtime = {"model": self.manifest["model"], "revision": self.manifest["revision"],
                        "manifest_sha256": digest((root / "manifests/bge_m3_runtime_001.json").read_bytes()),
                        "device": device, "precision": "float32", "batch_size": batch_size,
                        "pooling": "CLS", "normalize": True, "query_instruction": "",
                        "attention": "eager", "truncation": "reject", "model_load_info": info,
                        "versions": {p: importlib.metadata.version(p) for p in (
                            "torch", "transformers", "numpy", "tokenizers", "safetensors")}}

    def encode(self, texts):
        expected = [self.native.encode(t, add_special_tokens=True).ids for t in texts]
        if any(len(ids) > 8192 for ids in expected):
            raise ValueError("Input exceeds model length; truncation is forbidden")
        encoded = self.tokenizer(texts, padding=True, truncation=False, return_tensors="pt")
        actual = [ids[mask.bool()].tolist() for ids, mask in zip(encoded["input_ids"], encoded["attention_mask"])]
        if actual != expected:
            raise ValueError("Model input differs from frozen token accounting")
        self.input_tokens += sum(len(ids) for ids in expected)
        self.padded_tokens += int(encoded["input_ids"].numel())
        with self.torch.inference_mode():
            out = self.model(**{k: v.to(self.device) for k, v in encoded.items()}).last_hidden_state[:, 0]
            vectors = self.torch.nn.functional.normalize(out, p=2, dim=1).cpu().numpy()
        if vectors.shape != (len(texts), 1024) or not self.np.isfinite(vectors).all():
            raise ValueError("Invalid dense vectors")
        if not self.np.allclose(self.np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
            raise ValueError("Vectors are not normalized")
        return vectors

    def cached(self, registry, cache):
        cache.mkdir(parents=True, exist_ok=True)
        identity = digest(json.dumps(self.runtime, sort_keys=True))
        folder = cache / identity
        folder.mkdir(exist_ok=True)
        write_json(folder / "runtime.json", self.runtime)
        vectors, missing = {}, []
        for key, text in registry.items():
            if digest(text) != key:
                raise ValueError("Input registry collision")
            data, meta = folder / f"{key}.npy", folder / f"{key}.json"
            if data.exists() and meta.exists():
                info = read_json(meta)
                if info != {"input_sha256": key, "vector_sha256": file_hash(data), "runtime": identity}:
                    raise ValueError("Cached vector identity mismatch")
                vector = self.np.load(data, allow_pickle=False)
                if vector.shape != (1024,) or not self.np.isfinite(vector).all():
                    raise ValueError("Invalid cached vector")
                vectors[key] = vector
            else:
                missing.append(key)
        missing.sort(key=lambda key: (len(self.native.encode(registry[key]).ids), key))
        start = time.monotonic()
        input_before, padded_before = self.input_tokens, self.padded_tokens
        for at in range(0, len(missing), self.batch_size):
            keys = missing[at:at+self.batch_size]
            batch = self.encode([registry[k] for k in keys])
            for key, vector in zip(keys, batch):
                data = folder / f"{key}.npy"
                self.np.save(data, vector, allow_pickle=False)
                write_json(folder / f"{key}.json", {"input_sha256": key, "vector_sha256": file_hash(data),
                                                   "runtime": identity})
                vectors[key] = vector
            if at % 100 == 0:
                print(f"Embedded {min(at+self.batch_size, len(missing))}/{len(missing)} unique inputs", flush=True)
        return vectors, {"registry_unique_inputs": len(registry), "cache_hits": len(registry)-len(missing),
                         "encoded_unique_inputs": len(missing), "encoding_wall_seconds": time.monotonic()-start,
                         "encoded_nonpadding_input_tokens": self.input_tokens-input_before,
                         "encoded_padded_input_slots": self.padded_tokens-padded_before,
                         "cache_scope": "engineering only; update accounting remains per previous document version"}


def run(root, comparison, question_path, output, device, methods=METHODS):
    methods = tuple(methods)
    comparison_manifest = verify_run(comparison)
    cases = read_json(comparison / "cases.json")
    questions = read_json(question_path)["questions"]
    validate_questions(questions, cases)
    provenance = comparison_manifest.get("label_provenance", "agent_draft_not_human_gold")
    if comparison_manifest.get("question_source_binding_sha256") not in (None, digest(question_path.read_bytes())):
        raise ValueError("Retrieval questions differ from the frozen comparison input")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "dense_retrieval_run_v1", "status": "running", "human_gold": False,
                "comparison_manifest_sha256": digest((comparison / "manifest.json").read_bytes()),
                "question_file_sha256": digest(question_path.read_bytes()),
                "code_sha256": {"scripts/dense_retrieval.py": digest(Path(__file__).read_bytes())},
                "budget_tokens": 2048, "candidate_cap": 100, "final_held_out_used": False,
                "methods": list(methods)}
    manifest["label_provenance"] = provenance
    manifest["scoring"] = "Float32 normalized embeddings, explicit float64 dot-product accumulation"
    try:
        registry, chunks = {}, {}
        by_case = {c["id"]: c for c in cases}
        for case in cases:
            for method in methods:
                data = read_json(comparison / "chunks" / f"{case['id']}--{method}.json")
                if data["row"]["status"] != "success":
                    continue
                for side, values in data["chunks"].items():
                    for c in values:
                        registry[c["payload_sha256"]] = c["payload"]
                        c.update(document_id=case["document_id"], version_id=str(case[f"{side}_revision"]),
                                 retrieval_id=f"{case['id']}:{side}:{method}:{c['index']}")
                    chunks[(case["id"], method, side)] = values
        for q in questions:
            registry[digest(q["query_text"])] = q["query_text"]
        encoder = Encoder(root, device)
        probes = ["图书馆为什么向公众开放？", "How does a pencil leave a mark on paper?"]
        a, b = encoder.encode(probes), encoder.encode(probes)
        difference = float(encoder.np.max(encoder.np.abs(a-b)))
        if difference > 1e-6:
            raise ValueError("Repeated inference exceeded predeclared 1e-6 tolerance")
        write_json(output / "runtime.json", encoder.runtime)
        write_json(output / "smoke.json", {"dimensions": list(a.shape), "finite": True,
                                          "unit_norm": True, "repeat_max_absolute_difference": difference})
        vectors, encoding = encoder.cached(registry, root / ".cache/embeddings/comparison_001")
        common_cases = [c for c in cases if all((c["id"], m, side) in chunks
                        for m in methods for side in ("old", "new"))]
        pools = {"full": cases, "common_success": common_cases}
        rows = []
        for pool_name, pool_cases in pools.items():
            pool_ids = {c["id"] for c in pool_cases}
            for q in questions:
                if q["case_id"] not in pool_ids:
                    continue
                case = by_case[q["case_id"]]
                for side in ("old", "new"):
                    for method in methods:
                        row = {"pool": pool_name, "question_id": q["id"], "document_id": q["document_id"],
                               "language": case["language"], "topic_group": case["topic_group"],
                               "side": side, "method": method, "answerable": q["labels"][side]["answerable"]}
                        missing = [c["id"] for c in pool_cases if (c["id"], method, side if c["id"] == case["id"] else "old") not in chunks]
                        if missing:
                            row.update(status="failed", evidence_recall=None, error="incomplete_corpus_due_to_chunk_failure",
                                       missing_case_ids=missing)
                        else:
                            pool = [chunk for c in pool_cases for chunk in chunks[(c["id"], method, side if c["id"] == case["id"] else "old")]]
                            matrix = encoder.np.stack([vectors[c["payload_sha256"]] for c in pool])
                            scores = similarity_scores(matrix, vectors[digest(q["query_text"])])
                            order = sorted(range(len(pool)), key=lambda i: (-float(scores[i]), pool[i]["retrieval_id"]))
                            ranked = [pool[i] for i in order]
                            selected, used = pack_ranked(ranked)
                            found = evidence_found(selected, q["labels"][side], q["document_id"], str(case[f"{side}_revision"]))
                            row.update(status="success", evidence_recall=int(found) if found is not None else None,
                                       na_reason=None if found is not None else "draft_unanswerable",
                                       tokens_used=used, pool_chunks=len(pool), pool_documents=len(pool_cases),
                                       candidates_examined=min(100, len(pool)), skipped_for_budget=min(100, len(pool))-len(selected),
                                       candidate_cap_reached=len(pool) > 100, budget_unused=2048-used,
                                       auxiliary_top_k=rank_diagnostics(ranked, q["labels"][side], q["document_id"], str(case[f"{side}_revision"])),
                                       retrieved=[{k: c[k] for k in ("retrieval_id", "document_id", "version_id",
                                                  "source_spans", "input_tokens_with_special")} for c in selected])
                        rows.append(row)
        summaries = []
        for pool_name in pools:
            for language in ("zh", "en"):
                for side in ("old", "new"):
                    for method in methods:
                        group = [r for r in rows if (r["pool"], r["language"], r["side"], r["method"]) == (pool_name, language, side, method)]
                        values = [r["evidence_recall"] for r in group if r["evidence_recall"] is not None]
                        summaries.append({"pool": pool_name, "language": language, "side": side, "method": method,
                                          "questions": len(group), "answerable_scored": len(values),
                                          "found": sum(values), "draft_evidence_recall": sum(values)/len(values) if values else None,
                                          "failed": sum(r["status"] == "failed" for r in group),
                                          "unanswerable": sum(not r["answerable"] for r in group)})
        write_json(output / "questions.json", read_json(question_path))
        write_json(output / "results.json", {"schema": "draft_retrieval_results_v1", "rows": rows,
                   "summaries": summaries, "encoding": encoding, "human_gold": False,
                   "label_provenance": provenance,
                   "independent_documents": len(cases), "questions": len(questions),
                   "pool_document_ids": {name: [c["document_id"] for c in rows] for name, rows in pools.items()},
                   "common_pool_note": "Supplementary successful-subset diagnostic; not representative of failures in full corpus",
                   "limitations": ["Source-bound agent drafts, not formal quality results",
                                   "No claims about generated answers: this tests finding evidence only",
                                   "All questions are local article questions; no multi-document synthesis benchmark",
                                   "No statistical significance claims or final held-out evaluation"]})
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in sorted(output.glob("*.json"))
                                     if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    parser.add_argument("--methods", default=",".join(METHODS),
                        help="Comma-separated chunker names whose chunks/<case>--<method>.json files are scored")
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], args.comparison, args.questions, args.output, args.device,
        [m for m in args.methods.split(",") if m])
