"""Fetch pinned original PDFs and produce limited, reproducible source checks."""

import argparse
import re
import subprocess
import time
import unicodedata
from pathlib import Path

from dataset_pilot import PLACEHOLDERS, digest, fetch_asset, read_json, write_json


def normalized_words(text):
    text = unicodedata.normalize("NFKC", text).replace("\xad", "")
    text = re.sub(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)", "", text)
    return re.findall(r"[^\W_]+", text.lower())


def probes(doc):
    candidates = []
    for unit in doc["sentences"]:
        text = doc["text"][unit["start"] : unit["end"]]
        # Use a long prose fragment, never silently interpret formula placeholders.
        for fragment in PLACEHOLDERS.split(text):
            words = normalized_words(fragment)
            if len(words) >= 12 and sum(len(w) >= 3 and w.isalpha() for w in words[:12]) >= 8:
                offset = text.find(fragment)
                candidates.append(
                    {
                        "sentence_id": unit["source_sentence_id"],
                        "sentence_span": [unit["start"], unit["end"]],
                        "source_fraction": (unit["start"] + offset) / len(doc["text"]),
                        "words": words[:12],
                    }
                )
    selected = []
    for target in (0.10, 0.50, 0.90):
        available = [
            c for c in candidates if c["sentence_id"] not in {s["sentence_id"] for s in selected}
        ]
        if available:
            chosen = min(
                available, key=lambda c: (abs(c["source_fraction"] - target), c["sentence_id"])
            )
            selected.append({**chosen, "target_fraction": target})
    return selected


def check_source(doc, pages, expected_id):
    page_words = [" " + " ".join(normalized_words(p)) + " " for p in pages]
    results = []
    for probe in probes(doc):
        needle = " " + " ".join(probe.pop("words")) + " "
        matches = [i + 1 for i, words in enumerate(page_words) if needle in words]
        results.append({**probe, "matched_pages": matches, "matched": bool(matches)})
    page1 = pages[0] if pages else ""
    identifiers = re.findall(r"arXiv\s*:\s*([a-zA-Z0-9./-]+v\d+)", page1)
    pdf_words = sum(len(normalized_words(p)) for p in pages)
    source_words = len(normalized_words(doc["text"]))
    ratio = source_words / pdf_words if pdf_words else None
    return {
        "document_id": doc["document_id"],
        "version_id": doc["version_id"],
        "canonical_sha256": doc["text_sha256"],
        "pdf_pages": len(pages),
        "expected_arxiv_id": expected_id,
        "first_page_arxiv_identifiers": identifiers,
        "version_marker_found": expected_id in identifiers,
        "prose_probes": results,
        "matched_probes": sum(r["matched"] for r in results),
        "probe_count": len(results),
        "canonical_words": source_words,
        "pdf_words": pdf_words,
        "text_volume_ratio_NOT_completeness": ratio,
        "volume_warning_below_025": ratio is not None and ratio < 0.25,
        "human_review": "pending",
        "qualification": "limited automatic probes only; not a full-text completeness certificate",
    }


def audit(root, pack, output, assets_path):
    import json

    output.mkdir(parents=True, exist_ok=False)
    lock = read_json(assets_path)
    docs = {
        (d["document_id"], int(d["version_id"])): d
        for d in [json.loads(line) for line in (pack / "documents.jsonl").read_text().splitlines()]
    }
    manifest = {
        "schema": "source_audit_manifest_v1",
        "status": "running",
        "assets_sha256": digest(assets_path.read_bytes()),
        "documents_sha256": digest((pack / "documents.jsonl").read_bytes()),
        "script_sha256": digest(Path(__file__).read_bytes()),
    }
    try:
        version = subprocess.run(["pdftotext", "-v"], text=True, capture_output=True, check=True)
        manifest["pdftotext_version"] = (version.stderr or version.stdout).splitlines()[0]
        rows = []
        for asset in lock["assets"]:
            pdf = root / asset["path"]
            if digest(pdf.read_bytes()) != asset["sha256"]:
                raise ValueError("Original PDF hash mismatch")
            name = asset["document_id"] + "_v" + str(asset["version"]) + ".txt"
            target = output / name
            subprocess.run(
                ["pdftotext", "-enc", "UTF-8", str(pdf), str(target)],
                check=True,
                capture_output=True,
            )
            pages = target.read_text().split("\f")
            if pages and not pages[-1].strip():
                pages.pop()
            row = check_source(
                docs[(asset["document_id"], asset["version"])], pages, asset["expected_arxiv_id"]
            )
            row.update(
                pdf_sha256=asset["sha256"],
                pdf_url=asset["url"],
                extracted_text_sha256=digest(target.read_bytes()),
            )
            rows.append(row)
        write_json(
            output / "checks.json",
            {
                "schema": "source_audit_checks_v1",
                "versions": rows,
                "prose_probe_method": "12 normalized contiguous words, three canonical-text positions",
                "volume_warning_rule": "word-volume ratio below 0.25 is a triage flag, not measured missing fraction",
                "source_scope": "PDF-derived text has independent extraction limitations",
                "human_approved": 0,
            },
        )
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            p.name: digest(p.read_bytes())
            for p in sorted(output.iterdir())
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "audit"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--assets", type=Path, default=Path("manifests/pilot_source_assets_001.json")
    )
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "fetch":
        for asset in read_json(args.assets)["assets"]:
            existed = (args.root / asset["path"]).exists()
            fetch_asset(args.root, asset)
            if not existed:
                time.sleep(3)
        print("20 pinned original PDFs verified")
    else:
        if args.pack is None or args.output is None:
            parser.error("audit requires --pack and --output")
        rows = audit(args.root, args.pack, args.output, args.assets)
        print(f"Checked {len(rows)} versions; results require interpretation and human review")


if __name__ == "__main__":
    main()
