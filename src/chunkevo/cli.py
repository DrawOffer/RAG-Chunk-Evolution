"""Reproducible local runs with verified assets and non-overwriting output paths."""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .alignment import ALIGNMENT_VERSION, align
from .chunking import chunk_document
from .dataset import RECONSTRUCTION, load_release, transition
from .metrics import METRIC_VERSION, canonical_json, evaluate
from .reporting import (
    aggregate_results,
    sanitized,
    summary_markdown,
    write_json,
    write_local_html,
)
from .tokenization import HuggingFaceTokenizer


def sha256(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_path(root: Path, asset: dict):
    path = root / asset["path"]
    if sha256(path) != asset["sha256"]:
        raise ValueError(f"Asset hash mismatch: {asset['path']}")
    return path


def fetch_asset(root: Path, asset: dict):
    path = root / asset["path"]
    if path.exists():
        verified_path(root, asset)
        return "verified_existing"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            with urllib.request.urlopen(asset["url"], timeout=60) as response:
                while block := response.read(1024 * 1024):
                    output.write(block)
        if sha256(temporary) != asset["sha256"]:
            raise ValueError(f"Downloaded asset hash mismatch: {asset['path']}")
        # Refuse races/overwrites, including previously downloaded valid data.
        path.hardlink_to(temporary)
        return "downloaded_verified"
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_config(path: Path):
    config = json.loads(path.read_text(encoding="utf-8"))
    if config["schema"] != "diagnostic_config_v1":
        raise ValueError("Unsupported diagnostic config schema")
    if config["measurement"] != "estimated_workload":
        raise ValueError("This runner cannot execute embedding inference")
    if config["cache_scope"] != "same_document_previous_version":
        raise ValueError("Only previous-version cache is implemented")
    if config["embedding_identity"]["tokenizer_revision"] != config["tokenizer"]["revision"]:
        raise ValueError("Cache identity must match the loaded tokenizer revision")
    if config["embedding_identity"]["truncation"] != "forbidden":
        raise ValueError("Diagnostic forbids truncation")
    if (
        config["alignment"]["version"] != ALIGNMENT_VERSION
        or not config["alignment"]["released_hints"]
        or not config["alignment"]["no_hints_sensitivity"]
    ):
        raise ValueError("Diagnostic requires primary hints and no-hints sensitivity")
    methods = config["chunking"]["methods"]
    if not methods or len(methods) != len(set(methods)) or set(methods) - {"fixed", "recursive"}:
        raise ValueError("Expected distinct supported methods")
    ids = [row["document_id"] for row in config["selection"]["transitions"]]
    if len(ids) != len(set(ids)) or not ids:
        raise ValueError("Diagnostic requires one transition per distinct document")
    for asset in [config["dataset"], config["tokenizer"]]:
        if not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]):
            raise ValueError("Expected full SHA-256 asset digest")
    return config


def provenance(root: Path):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()

    files = []
    for directory in ["src", "tests", "configs", "scripts"]:
        files += [
            p
            for p in (root / directory).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
        ]
    files += [root / name for name in ["pyproject.toml", "uv.lock", ".python-version"]]
    hashes = {str(p.relative_to(root)): sha256(p) for p in sorted(files) if p.exists()}
    try:
        state = {
            "sha": git("rev-parse", "HEAD"),
            "branch": git("branch", "--show-current"),
            "dirty": bool(git("status", "--porcelain")),
            "tracked_diff_sha256": hashlib.sha256(
                subprocess.check_output(["git", "-C", str(root), "diff", "--binary", "HEAD"])
            ).hexdigest(),
        }
    except (subprocess.CalledProcessError, FileNotFoundError):
        state = {
            "sha": None,
            "branch": None,
            "dirty": None,
            "na_reason": "git_metadata_unavailable",
        }
    return {
        "git": state,
        "implementation_files": hashes,
        "implementation_sha256": hashlib.sha256(canonical_json(hashes)).hexdigest(),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "tokenizers": importlib.metadata.version("tokenizers"),
        },
    }


def diagnose(root: Path, config_path: Path, run_id=None):
    config = load_config(config_path)
    source_path, tokenizer_path = [verified_path(root, config[k]) for k in ["dataset", "tokenizer"]]
    release = load_release(source_path)
    selection = config["selection"]
    expected = random.Random(selection["seed"]).sample(
        sorted(release), len(selection["transitions"])
    )
    if [r["document_id"] for r in selection["transitions"]] != expected:
        raise ValueError("Configured document selection does not match frozen seeded sample")
    tokenizer = HuggingFaceTokenizer(tokenizer_path)
    started = datetime.now(timezone.utc)
    run_id = run_id or started.strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", run_id):
        raise ValueError("Run ID must be a single safe directory name")
    run = root / "runs" / run_id
    run.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "diagnostic_run_v1",
        "run_id": run_id,
        "status": "running",
        "started_at": started.isoformat(),
        "metric_version": METRIC_VERSION,
        "alignment_version": ALIGNMENT_VERSION,
        "reconstruction_version": RECONSTRUCTION,
        "config": config,
        "config_sha256": sha256(config_path),
        "selection_sha256": hashlib.sha256(canonical_json(selection)).hexdigest(),
        **provenance(root),
    }
    write_json(run / "manifest.json", manifest)
    rows, pairs, failures = [], [], []
    methods = config["chunking"]["methods"]
    target, overlap = config["chunking"]["target"], config["chunking"]["overlap"]
    clock_start = time.perf_counter()
    try:
        for selected in selection["transitions"]:
            doc_id = selected["document_id"]
            directory = run / f"{doc_id}-v{selected['old_version']}-v{selected['new_version']}"
            directory.mkdir()
            try:
                old, new, hints = transition(
                    release, doc_id, selected["old_version"], selected["new_version"]
                )
                alignment = align(old, new, hints)
                alternate = align(old, new)
                for doc, name in [(old, "old"), (new, "new")]:
                    write_json(directory / f"{name}_source.json", asdict(doc))
                write_json(directory / "alignment.json", alignment.trace())
                write_json(directory / "alignment_no_hints.json", alternate.trace())
            except Exception as exc:
                error = {
                    **selected,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "stage": "reconstruction_or_alignment",
                }
                failures.append(error)
                rows.extend({**error, "method": m, "status": "failed"} for m in methods)
                print(f"FAILED {doc_id}: {type(exc).__name__}: {exc}", flush=True)
                continue
            pair_rows = []
            for method in methods:
                try:
                    left = chunk_document(old, tokenizer, method, target, overlap)
                    right = chunk_document(new, tokenizer, method, target, overlap)
                    result = evaluate(
                        old,
                        new,
                        left,
                        right,
                        alignment,
                        tokenizer,
                        config["embedding_identity"],
                        target=target,
                    )
                    sensitivity = evaluate(
                        old,
                        new,
                        left,
                        right,
                        alternate,
                        tokenizer,
                        config["embedding_identity"],
                        target=target,
                    )
                    result.update(
                        {
                            "method": method,
                            "status": "success",
                            "sensitivity_no_hints": sensitivity["metrics"],
                            "sensitivity_alignment_quality": sensitivity["alignment_quality"],
                            "source_metadata": {"old": old.metadata, "new": new.metadata},
                            "source_sha256": {
                                "old": hashlib.sha256(old.text.encode()).hexdigest(),
                                "new": hashlib.sha256(new.text.encode()).hexdigest(),
                            },
                        }
                    )
                    write_json(directory / f"{method}.json", result)
                    write_json(directory / f"{method}_no_hints.json", sensitivity)
                    rows.append(sanitized(result))
                    pair_rows.append(result)
                    print(
                        f"OK {doc_id} {method}: chunks {len(left)} -> {len(right)}, "
                        f"vector misses {result['counts']['unique_vector_misses']}",
                        flush=True,
                    )
                except Exception as exc:
                    error = {
                        **selected,
                        "method": method,
                        "status": "failed",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "stage": "chunking_or_metrics",
                    }
                    failures.append(error)
                    rows.append(error)
                    print(f"FAILED {doc_id} {method}: {type(exc).__name__}: {exc}", flush=True)
            pairs.append((old, new, alignment, pair_rows))
        summary = {
            "schema": "diagnostic_summary_v1",
            "results": rows,
            "aggregates": aggregate_results(rows, methods),
            "failures": failures,
            "measurement": "estimated_workload",
            "human_alignment_audit": False,
        }
        write_json(run / "summary.json", summary)
        write_local_html(run / "diagnostic.html", pairs)
        manifest["status"] = "failed" if failures else "success"
        (run / "summary.md").write_text(summary_markdown(summary, manifest), encoding="utf-8")
    except BaseException as exc:
        manifest["status"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
        manifest["fatal_error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        manifest["elapsed_seconds"] = time.perf_counter() - clock_start
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        manifest["failures"] = failures
        manifest["output_sha256"] = {
            str(p.relative_to(run)): sha256(p)
            for p in sorted(run.rglob("*"))
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(run / "manifest.json", manifest)
    return run, manifest["status"]


def export_summary(root: Path, run: Path, name: str):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("Export name must be a safe filename stem")
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["status"] not in {"success", "failed"}:
        raise ValueError("Cannot export an unfinished run")
    for relative, digest in manifest["output_sha256"].items():
        if sha256(run / relative) != digest:
            raise ValueError(f"Run output changed after completion: {relative}")
    destinations = [
        (root / "reports" / f"{name}.md", run / "summary.md"),
        (root / "reports" / f"{name}.json", run / "summary.json"),
        (root / "manifests" / f"{name}.json", run / "manifest.json"),
    ]
    if any(dest.exists() for dest, _ in destinations):
        raise FileExistsError("Historical report/manifest already exists; choose a new export name")
    for dest, source in destinations:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            output.write(source.read_bytes())
    return [str(dest) for dest, _ in destinations]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ["fetch-assets", "diagnose"]:
        sub = commands.add_parser(command)
        sub.add_argument("--config", type=Path, default=Path("configs/diagnostic_001.json"))
        if command == "diagnose":
            sub.add_argument("--run-id")
    export = commands.add_parser("export-summary")
    export.add_argument("--run", type=Path, required=True)
    export.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "fetch-assets":
            config = load_config(root / args.config)
            for key in ["dataset", "tokenizer"]:
                print(key, fetch_asset(root, config[key]))
        elif args.command == "diagnose":
            run, status = diagnose(root, root / args.config, args.run_id)
            print(f"{status}: {run}")
            return 0 if status == "success" else 1
        else:
            print("\n".join(export_summary(root, root / args.run, args.name)))
    except (ValueError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
