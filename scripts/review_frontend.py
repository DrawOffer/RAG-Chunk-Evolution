"""Attach a built frontend to a verified review packet without changing its research inputs."""

import argparse
import shutil
from pathlib import Path

from dataset_pilot import digest, read_json, write_json


def build(packet, frontend, output, source_root=None, coverage=None, coverage_notes=None, study=None):
    packet, frontend, output = Path(packet), Path(frontend), Path(output)
    if not (frontend / "index.html").is_file():
        raise ValueError("Build web/review first: npm ci && npm run build")
    original = read_json(packet / "manifest.json")
    if original["status"] != "success":
        raise ValueError("Cannot use an incomplete review packet")
    for name, sha in original["output_sha256"].items():
        path = (packet / name).resolve()
        if not path.is_relative_to(packet.resolve()) or digest(path.read_bytes()) != sha:
            raise ValueError(f"Packet hash mismatch: {name}")
    frozen = read_json(packet / "packet.json")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "review_workbench_build_v1",
        "operation": "frontend_refresh_only",
        "status": "running",
        "packet_id": frozen["packet_id"],
        "source_manifest_sha256": digest((packet / "manifest.json").read_bytes()),
        "source_packet_sha256": digest((packet / "packet.json").read_bytes()),
        "research_inputs_changed": False,
        "human_reviews_generated": 0,
    }
    try:
        files = ["packet.json", "summary.json"]
        for record in frozen["records"]:
            if record.get("source_type") == "text":
                files.append(record["source_file"])
            else:
                files.extend([record["pdf_file"], *record["page_images"]])
        for name in files:
            source = (packet / name).resolve()
            if not source.is_relative_to(packet.resolve()) or name not in original["output_sha256"]:
                raise ValueError("Unverified source material path")
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        manifest["frontend_sha256"] = {}
        if study:
            study = Path(study)
            from revision_coverage import verify_run
            study_manifest = verify_run(study)
            for name in study_manifest["output_sha256"]:
                source = study / name
                target = output / "study" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            shutil.copyfile(study / "manifest.json", output / "study" / "manifest.json")
            manifest["study_manifest_sha256"] = digest((study / "manifest.json").read_bytes())
        if coverage:
            coverage = Path(coverage)
            coverage_manifest = read_json(coverage / "manifest.json")
            if coverage_manifest.get("status") != "success":
                raise ValueError("Cannot attach incomplete coverage results")
            for name, sha in coverage_manifest["output_sha256"].items():
                source = (coverage / name).resolve()
                if not source.is_relative_to(coverage.resolve()) or digest(source.read_bytes()) != sha:
                    raise ValueError("Coverage result hash mismatch")
                target = output / "coverage" / name
                if target.exists():
                    raise ValueError("Coverage asset collision")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            shutil.copyfile(coverage / "manifest.json", output / "coverage" / "manifest.json")
            manifest["coverage_manifest_sha256"] = digest((coverage / "manifest.json").read_bytes())
            if coverage_notes:
                notes = read_json(Path(coverage_notes))
                for case_id, note in notes["cases"].items():
                    case_path = (coverage / "cases" / f"{case_id}.json").resolve()
                    if not case_path.is_relative_to(coverage.resolve()):
                        raise ValueError("Invalid coverage note identity")
                    detail = read_json(case_path)
                    if detail["source_sha256"] != note["source_sha256"]:
                        raise ValueError("Coverage note source hash mismatch")
                shutil.copyfile(coverage_notes, output / "coverage" / "notes.json")
                manifest["coverage_notes_sha256"] = digest(Path(coverage_notes).read_bytes())
        for source in sorted(frontend.rglob("*")):
            if not source.is_file():
                continue
            name = source.relative_to(frontend).as_posix()
            if source.is_symlink() or any(
                part.startswith(".") for part in source.relative_to(frontend).parts
            ):
                raise ValueError("Unexpected hidden or linked frontend asset")
            target = output / name
            if target.exists():
                raise ValueError(f"Frontend collides with a frozen input: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            manifest["frontend_sha256"][name] = digest(source.read_bytes())
        if source_root:
            source_root = Path(source_root)
            files = [p for p in (source_root / "web/review/src").rglob("*") if p.is_file()]
            files += [
                source_root / p
                for p in (
                    "web/review/package.json",
                    "web/review/package-lock.json",
                    "web/review/vite.config.ts",
                    "web/review/tsconfig.json",
                    "web/review/index.html",
                    "scripts/review_server.py",
                    "scripts/review_frontend.py",
                )
            ]
            manifest["code_sha256"] = {
                str(p.relative_to(source_root)): digest(p.read_bytes()) for p in sorted(files)
            }
        manifest["status"] = "success"
        return manifest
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


def build_collection(collection, frontend, output, source_root=None, workflow=None):
    """Refresh collection and batch pages; preserve every frozen packet and identity."""
    collection, frontend, output = Path(collection), Path(frontend), Path(output)
    original = read_json(collection / "manifest.json")
    if original.get("status") != "success":
        raise ValueError("Cannot refresh an incomplete collection")
    for name, sha in original["output_sha256"].items():
        path = (collection / name).resolve()
        if not path.is_relative_to(collection.resolve()) or digest(path.read_bytes()) != sha:
            raise ValueError(f"Collection hash mismatch: {name}")
    if "collection.json" not in original["output_sha256"]:
        raise ValueError("Unverified collection directory")
    batches = read_json(collection / "collection.json")["batches"]
    if workflow:
        workflow = Path(workflow)
        plan = read_json(workflow)
        if plan.get("schema") != "research_workflow_v1" or type(plan.get("manual_annotation_required")) is not bool:
            raise ValueError("Invalid research workflow")
    names = set()
    for batch in batches:
        name = batch["directory"]
        if not name.startswith("batch-") or not name[6:].isdigit() or name in names:
            raise ValueError("Invalid or duplicate batch directory")
        names.add(name)
        packet_name = f"{name}/packet.json"
        if packet_name not in original["output_sha256"]:
            raise ValueError("Unverified batch packet")
        packet = read_json(collection / packet_name)
        if packet["packet_id"] != batch["packet_id"] or len(packet["tasks"]) != batch["tasks"]:
            raise ValueError("Collection batch identity mismatch")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "review_collection_frontend_build_v1",
        "operation": "frontend_refresh_only",
        "status": "running",
        "source_manifest_sha256": digest((collection / "manifest.json").read_bytes()),
        "research_inputs_changed": False,
        "human_reviews_generated": 0,
        "display_conversion": "opencc-js@1.4.2:t-to-cn; original offsets sliced before conversion",
    }
    try:
        shutil.copyfile(collection / "collection.json", output / "collection.json")
        if workflow:
            shutil.copyfile(workflow, output / "workflow.json")
            manifest["workflow_sha256"] = digest(workflow.read_bytes())
        for batch in batches:
            name = batch["directory"]
            build(collection / name, frontend, output / name, source_root)
        if not (frontend / "index.html").is_file():
            raise ValueError("Build web/review first")
        for source in sorted(frontend.rglob("*")):
            if not source.is_file():
                continue
            relative = source.relative_to(frontend)
            if source.is_symlink() or any(part.startswith(".") for part in relative.parts):
                raise ValueError("Unexpected frontend asset")
            target = output / relative
            if target.exists():
                raise ValueError("Frontend collides with collection data")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        manifest["status"] = "success"
        return manifest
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
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--packet", type=Path)
    source.add_argument("--collection", type=Path, help="Refresh the small-batch collection UI")
    parser.add_argument("--frontend", type=Path, default=Path("web/review/dist"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--coverage", type=Path)
    parser.add_argument("--coverage-notes", type=Path)
    parser.add_argument("--study", type=Path)
    parser.add_argument("--workflow", type=Path, help="Optional current workflow for a review collection")
    args = parser.parse_args()
    if args.collection:
        if args.coverage or args.coverage_notes or args.study:
            parser.error("Collection refresh cannot change study attachments")
        build_collection(args.collection, args.frontend, args.output, Path(__file__).resolve().parents[1],
                         workflow=args.workflow)
        print(f"Review collection ready: {args.output}; frozen research inputs retained")
        return
    if args.workflow:
        parser.error("--workflow requires --collection")
    result = build(args.packet, args.frontend, args.output, Path(__file__).resolve().parents[1],
                   coverage=args.coverage, coverage_notes=args.coverage_notes, study=args.study)
    print(f"Review frontend ready: {args.output}; packet_id={result['packet_id']}")


if __name__ == "__main__":
    main()
