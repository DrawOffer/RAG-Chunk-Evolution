"""Build a local, source-bound human review packet and audit source-token offsets."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from chunking_pilot import git_state, load_inputs
from core_metrics import SourceMass, complement, size
from dataset_pilot import digest, read_json, verified_asset, write_json
from pilot_annotations import materialize
from pilot_sources import normalized_words


def offset_audit(doc, meter):
    text = doc["text"]
    encoded = meter.encode(text)
    mass = SourceMass(text, meter, "source")
    cursor, overlap = 0, []
    valid = []
    for i, (a, b) in enumerate(encoded.offsets):
        if not 0 <= a < b <= len(text):
            continue
        if a < cursor:
            overlap.append({"token_index": i, "span": [a, b]})
        cursor = max(cursor, b)
        valid.append((a, b))
    uncovered = complement(valid, len(text))
    nonspace = [(a, b) for a, b in uncovered if any(not c.isspace() for c in text[a:b])]
    return {
        "document_id": doc["document_id"],
        "version_id": doc["version_id"],
        "canonical_sha256": doc["text_sha256"],
        "source_tokens": len(encoded.ids),
        "source_chars": len(text),
        "formal_attribution_available": mass.reason is None,
        "na_reason": mass.reason,
        "overlapping_tokens": len(overlap),
        "uncovered_nonwhitespace_ranges": nonspace,
        "uncovered_whitespace_chars": size(uncovered) if not nonspace else None,
        "overlap_examples": overlap[:10],
    }


def locate_pages(quote, pages):
    words = normalized_words(quote)
    if not words:
        return []
    needle = " ".join(words[: min(12, len(words))])
    return [i + 1 for i, text in enumerate(pages) if needle in " ".join(normalized_words(text))]


def render_pdf(root, asset, folder, max_dimension):
    source = verified_asset(root, asset)
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, folder / "source.pdf")
    subprocess.run(["pdftotext", "-layout", str(source), str(folder / "pdf-text.txt")], check=True)
    pages = (folder / "pdf-text.txt").read_text().split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    subprocess.run(
        ["pdftoppm", "-scale-to", str(max_dimension), "-png", str(source), str(folder / "page")],
        check=True,
        capture_output=True,
    )
    images = sorted(folder.glob("page-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    if len(images) != len(pages):
        raise ValueError("PDF image and page-text counts disagree")
    return pages, [p.name for p in images]


def build(root, pack, output, config_path):
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "review_workbench_build_v1",
        "status": "running",
        "human_reviewers": 0,
        "review_results_included": False,
        "protocol_version": "v0.3",
        "metric_version": "v0.2",
    }
    try:
        config = read_json(config_path)
        expected = {
            "data_manifest": (pack / "manifest.json", config["pack_manifest_sha256"]),
            "pdf_assets": (
                root / "manifests/pilot_source_assets_001.json",
                config["source_assets_sha256"],
            ),
            "source_checks": (
                root / "reports/dataset_pilot_001_source_checks.json",
                config["source_checks_sha256"],
            ),
            "questions": (
                root / "configs/pilot_questions_001.json",
                config["question_seeds_sha256"],
            ),
        }
        for path, sha in expected.values():
            if digest(path.read_bytes()) != sha:
                raise ValueError(f"Frozen input hash mismatch: {path.name}")
        pack_manifest = read_json(pack / "manifest.json")
        for name in (
            "smoke_documents.jsonl",
            "smoke_transitions.jsonl",
            "documents.jsonl",
            "curation.json",
            "questions.jsonl",
            "qrels.draft.jsonl",
        ):
            if digest((pack / name).read_bytes()) != pack_manifest["outputs"][name]:
                raise ValueError(f"Frozen packet mismatch: {name}")
        keyed, _, meter = load_inputs(
            root, read_json(root / "configs/chunking_pilot_001.json"), pack
        )
        docs = [json.loads(line) for line in (pack / "documents.jsonl").read_text().splitlines()]
        _, questions, qrels = materialize(
            docs, read_json(pack / "curation.json"), read_json(expected["questions"][0])
        )
        by_doc = {q["source_document_id"]: q for q in questions}
        evidence = {(q["source_document_id"], q["version_id"]): q for q in qrels}
        assets = {
            (a["document_id"], str(a["version"])): a
            for a in read_json(expected["pdf_assets"][0])["assets"]
        }
        source_checks = {
            (d["document_id"], d["version_id"]): d
            for d in read_json(expected["source_checks"][0])["versions"]
        }
        manifest.update(
            {
                **git_state(root),
                "config_sha256": digest(config_path.read_bytes()),
                "input_sha256": {k: sha for k, (_, sha) in expected.items()},
                "code_sha256": {
                    p: digest((root / p).read_bytes())
                    for p in (
                        "scripts/review_workbench.py",
                        "scripts/core_metrics.py",
                        "scripts/chunking_pilot.py",
                        "scripts/dataset_pilot.py",
                        "scripts/pilot_annotations.py",
                        "scripts/pilot_sources.py",
                    )
                },
                "web_sha256": {
                    p.name: digest(p.read_bytes())
                    for p in sorted((root / "scripts/review_web").glob("*"))
                    if p.is_file()
                },
            }
        )
        records, tasks, audits = [], [], []
        for did in config["document_order"]:
            if did not in by_doc or set(v for d, v in keyed if d == did) != {"1", "2"}:
                raise ValueError("Review packet must use the frozen five smoke candidates")
            display = config["display"][did]
            for version in ("1", "2"):
                doc = keyed[did, version]
                asset = assets[did, version]
                folder = output / "assets" / f"{did}_v{version}"
                pages, images = render_pdf(root, asset, folder, config["pdf_image_max_dimension"])
                qrel = evidence[did, version]
                ev = qrel["evidence_span_sets"][0][0]
                quote = doc["text"][ev["start"] : ev["end"]]
                evidence_pages = locate_pages(quote, pages)
                probes = source_checks[did, version]["prose_probes"]
                segments = [
                    {
                        "id": "head",
                        "label": "开头",
                        "start": 0,
                        "end": min(2500, len(doc["text"])),
                        "pages": [1],
                    },
                    {
                        "id": "middle",
                        "label": "中部",
                        "start": max(0, probes[1]["sentence_span"][0] - 600),
                        "end": min(len(doc["text"]), probes[1]["sentence_span"][1] + 900),
                        "pages": probes[1]["matched_pages"],
                    },
                    {
                        "id": "tail",
                        "label": "末尾",
                        "start": max(0, len(doc["text"]) - 2600),
                        "end": len(doc["text"]),
                        "pages": probes[2]["matched_pages"] or [len(pages)],
                    },
                ]
                audit = offset_audit(doc, meter)
                audits.append(audit)
                record = {
                    "id": f"{did}:v{version}",
                    "document_id": did,
                    "version_id": version,
                    "topic": display["topic"],
                    "text": doc["text"],
                    "canonical_sha256": doc["text_sha256"],
                    "source_url": doc["source_url"],
                    "pdf_url": asset["url"],
                    "pdf_sha256": asset["sha256"],
                    "pdf_file": f"assets/{did}_v{version}/source.pdf",
                    "page_images": [f"assets/{did}_v{version}/{name}" for name in images],
                    "segments": segments,
                    "query_id": by_doc[did]["query_id"],
                    "query_text": by_doc[did]["query_text"],
                    "question_zh": display["question_zh"],
                    "answer_draft": by_doc[did]["answers_by_version"][version],
                    "answer_zh": display["answers_zh"][version],
                    "evidence": ev,
                    "evidence_pages": evidence_pages,
                    "offset_audit": audit,
                }
                records.append(record)
                for kind in ("evidence", "source"):
                    tasks.append(
                        {"id": f"{did}:v{version}:{kind}", "record_id": record["id"], "kind": kind}
                    )
        packet_id = digest(
            json.dumps(
                {"config": config, "records": records, "tasks": tasks},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        packet = {
            "schema": "human_review_packet_v1",
            "packet_id": packet_id,
            "packet_name": config["packet_name"],
            "document_order": config["document_order"],
            "records": records,
            "tasks": tasks,
            "scope": "five_document_source_and_draft_evidence_review_not_G2_alignment_audit",
            "human_reviewers_at_build": 0,
            "translation_provenance": config["translation_provenance"],
        }
        write_json(output / "packet.json", packet)
        for source in (root / "scripts/review_web").glob("*"):
            if source.is_file():
                shutil.copyfile(source, output / source.name)
        summary = {
            "schema": "review_workbench_summary_v1",
            "packet_id": packet_id,
            "documents": len(config["document_order"]),
            "versions": len(records),
            "tasks": len(tasks),
            "pdf_pages": sum(len(r["page_images"]) for r in records),
            "offset_audits": audits,
            "attribution_available_versions": sum(
                a["formal_attribution_available"] for a in audits
            ),
            "human_reviews_at_build": 0,
            "evidence_page_locations": [
                {
                    "document_id": r["document_id"],
                    "version_id": r["version_id"],
                    "pages": r["evidence_pages"],
                }
                for r in records
            ],
        }
        write_json(output / "summary.json", summary)
        manifest.update(
            status="success",
            packet_id=packet_id,
            pdf_tool_version=subprocess.run(
                ["pdftoppm", "-v"], capture_output=True, text=True, check=True
            ).stderr.splitlines()[0],
        )
        return summary
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            str(p.relative_to(output)): digest(p.read_bytes())
            for p in sorted(output.rglob("*"))
            if p.is_file() and p != output / "manifest.json"
        }
        write_json(output / "manifest.json", manifest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, default=Path("data/processed/pilot_001"))
    p.add_argument("--config", type=Path, default=Path("configs/review_workbench_001.json"))
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = build(Path(__file__).resolve().parents[1], a.pack, a.output, a.config)
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "documents",
                    "versions",
                    "tasks",
                    "pdf_pages",
                    "attribution_available_versions",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
