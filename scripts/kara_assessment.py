"""Replay six native KARA feasibility probes; not a calibrated method comparison."""

import argparse
import importlib.util
import sys
import types
from pathlib import Path

from dataset_pilot import digest, read_json, write_json


def assess(root, output):
    if output.exists():
        raise ValueError("Use a new run directory")
    manifest_path = root / "manifests/kara_assessment_001.json"
    manifest = read_json(manifest_path)
    for asset in manifest["assets"]:
        if digest((root / asset["path"]).read_bytes()) != asset["sha256"]:
            raise ValueError(f"KARA source hash mismatch: {asset['path']}")
    folder = root / "data/raw/kara_assessment_001"
    namespace = "_frozen_kara_probe"
    package = types.ModuleType(namespace)
    package.__path__ = [str(folder)]
    sys.modules[namespace] = package
    modules = {}
    for name in ("chunkers", "core"):
        spec = importlib.util.spec_from_file_location(f"{namespace}.{name}", folder / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        modules[name] = module
    model = root / ".cache/models/bge-m3-5617a9f"
    expected = read_json(root / "manifests/bge_m3_runtime_001.json")
    for asset in expected["assets"]:
        if Path(asset["path"]).name in {"tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "config.json"}:
            if digest((root / asset["path"]).read_bytes()) != asset["sha256"]:
                raise ValueError("Tokenizer asset mismatch")
    rows = []
    texts = ["  中文段落。\n\nEnglish  words.\n", "A short sentence. Another one.", "中文没有空格" * 100]
    for text in texts:
        for kind in ("hf_token", "character"):
            row = {"kind": kind, "input_characters": len(text), "input_sha256": digest(text)}
            try:
                chunker = (modules["chunkers"].HuggingFaceTokenChunker(str(model), chunk_size=64, overlap=0)
                           if kind == "hf_token" else modules["chunkers"].CharacterChunker(chunk_size=64, overlap=0))
                updater = modules["core"].KARAUpdater(chunker)
                initial = updater.create_collection([text])
                rendered = "".join(initial.new_chunked_doc.get_chunk_contents())
                row.update(initial_chunks=initial.num_added, exact_source_roundtrip=rendered == text,
                           rendered_characters=len(rendered))
                unchanged = updater.update_collection(initial.new_chunked_doc, [text])
                row.update(no_op_added=unchanged.num_added, no_op_reused=unchanged.num_reused, status="success")
            except Exception as error:
                row.update(status="failed", error_type=type(error).__name__, error=str(error))
            rows.append(row)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "results.json", {
        "schema": "kara_feasibility_probes_v1", "rows": rows,
        "scope": "Native behavior probes, not calibrated method comparison",
        "cross_document_cache": "Upstream passes collection-wide hashes; fair adapter must use one document collection at a time",
        "cost_definition": "Upstream cost is miss indicator plus fill penalty; external exact-payload complete-token accounting is required",
        "model_calls": 0, "human_reviews_generated": 0})
    write_json(output / "manifest.json", {
        "schema": "kara_assessment_run_v1", "status": "success",
        "source_manifest_sha256": digest(manifest_path.read_bytes()),
        "code_sha256": {"scripts/kara_assessment.py": digest(Path(__file__).read_bytes())},
        "output_sha256": {"results.json": digest((output / "results.json").read_bytes())}})
    print(f"Recorded {len(rows)} native behavior probes in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assess(Path(__file__).resolve().parents[1], args.output)
