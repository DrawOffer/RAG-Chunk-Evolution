"""Source-projected adapter of a pinned upstream CDC, without changing its cuts."""

import importlib.util
import sys
import types
from pathlib import Path

from chunking_pilot import validate_chunks
from dataset_pilot import digest, read_json


def load_core(root):
    manifest = read_json(root / "manifests/steadlith_runtime_001.json")
    files = {asset["module"]: root / asset["path"] for asset in manifest["assets"]}
    for asset in manifest["assets"]:
        if digest((root / asset["path"]).read_bytes()) != asset["sha256"]:
            raise ValueError("Pinned Steadlith source hash mismatch")
    if "steadlith" in sys.modules:
        if getattr(sys.modules["steadlith"], "_coverage_revision", None) != manifest["revision"]:
            raise ValueError("Another Steadlith runtime is already loaded")
        return sys.modules["steadlith.chunk.cdc"], sys.modules["steadlith.chunk.params"]
    created = []
    try:
        # The public package initializer imports Cache. This runner needs only the
        # seven verified pure modules, so unverified automatic imports are disabled.
        for name in ("steadlith", "steadlith.chunk", "steadlith.content"):
            module = types.ModuleType(name)
            module.__path__ = []
            sys.modules[name] = module
            created.append(name)
        for name in (
            "steadlith._legacy_wire", "steadlith.models", "steadlith.content.hashing",
            "steadlith.chunk.stream", "steadlith.chunk.params", "steadlith.chunk.snap",
            "steadlith.chunk.cdc",
        ):
            spec = importlib.util.spec_from_file_location(name, files[name])
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            created.append(name)
            spec.loader.exec_module(module)
        sys.modules["steadlith"]._coverage_revision = manifest["revision"]
    except BaseException:
        for name in reversed(created):
            sys.modules.pop(name, None)
        raise
    return sys.modules["steadlith.chunk.cdc"], sys.modules["steadlith.chunk.params"]


def project_spans(text, native):
    if not native:
        if text.strip():
            raise ValueError("Upstream omitted non-whitespace content")
        return [(0, len(text))] if text else []
    previous = 0
    for chunk in native:
        if not previous <= chunk.start_offset < chunk.end_offset <= len(text):
            raise ValueError("Invalid upstream source offsets")
        if text[previous:chunk.start_offset].strip():
            raise ValueError("Upstream left non-whitespace source gaps")
        previous = chunk.end_offset
    if text[previous:].strip():
        raise ValueError("Upstream omitted trailing content")
    cuts = [0] + [c.start_offset for c in native[1:]] + [len(text)]
    return list(zip(cuts, cuts[1:]))


def chunk_projected(text, meter, config, root=None):
    root = root or Path(__file__).resolve().parents[1]
    cdc, parameters = load_core(root)
    tokenizer_id = "bge-m3:5617a9f61b028005a4858fdac845db406aefb181:no-special"
    source_limit = config.get("source_content_limit", config["max_tokens"])
    if type(source_limit) is not int or source_limit < config["max_tokens"]:
        raise ValueError("Projected source limit must cover the upstream internal limit")
    settings = parameters.CDCParams(**{k: v for k, v in config.items()
                                      if k not in {"revision", "source_content_limit"}},
                                    tokenizer_id=tokenizer_id)
    native = cdc.chunk_text(text, settings, token_counter=meter.count,
                           tokenizer_id=tokenizer_id)
    spans = project_spans(text, native.chunks)
    chunks = []
    for index, (start, end) in enumerate(spans):
        payload = text[start:end]
        chunks.append({
            "index": index, "source_spans": [[start, end]], "core_spans": [[start, end]],
            "role": "source", "payload": payload, "payload_sha256": digest(payload),
            "content_tokens": meter.count(payload),
            "input_tokens_with_special": meter.count(payload, special=True),
            "upstream_metadata": native.chunks[index].metadata if native.chunks else None,
        })
    # No fallback, extra cuts or silent truncation if projection exceeds the limit.
    oversized = next((c for c in chunks if c["content_tokens"] > source_limit), None)
    if oversized:
        native_count = (oversized["upstream_metadata"] or {}).get("token_count")
        raise ValueError(
            f"projected_chunk_exceeds_limit: chunk={oversized['index']}, "
            f"actual_tokens={oversized['content_tokens']}, limit={source_limit}, "
            f"upstream_word_sum={native_count}; no fallback or truncation"
        )
    validate_chunks(text, chunks, meter, source_limit)
    return chunks
