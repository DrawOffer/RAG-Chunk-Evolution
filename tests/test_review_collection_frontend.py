import pytest
from dataset_pilot import digest, read_json, write_json
from review_frontend import build_collection


def collection_fixture(tmp_path):
    source = tmp_path / "source"
    batch = source / "batch-001"
    (batch / "sources").mkdir(parents=True)
    (batch / "sources/doc.txt").write_text("繁體原文😀", encoding="utf-8")
    write_json(batch / "packet.json", {
        "packet_id": "fixed-id", "tasks": [{"id": "q:v1:evidence"}],
        "records": [{"source_type": "text", "source_file": "sources/doc.txt"}],
    })
    write_json(batch / "summary.json", {"frozen": True})
    (batch / "index.html").write_text("old batch interface")
    write_json(batch / "manifest.json", {"status": "success", "output_sha256": {
        str(p.relative_to(batch)): digest(p.read_bytes())
        for p in batch.rglob("*") if p.is_file()
    }})
    write_json(source / "collection.json", {"batches": [{
        "directory": "batch-001", "packet_id": "fixed-id", "tasks": 1,
    }]})
    (source / "index.html").write_text("old collection interface")
    write_json(source / "manifest.json", {"status": "success", "output_sha256": {
        str(p.relative_to(source)): digest(p.read_bytes())
        for p in source.rglob("*") if p.is_file()
    }})
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("new form")
    return source, frontend


def test_collection_refresh_preserves_sources_ids_and_previous_ui(tmp_path):
    source, frontend = collection_fixture(tmp_path)
    original = {str(p.relative_to(source)): p.read_bytes() for p in source.rglob("*") if p.is_file()}
    output = tmp_path / "output"
    result = build_collection(source, frontend, output)
    assert result["status"] == "success"
    assert result["research_inputs_changed"] is False
    assert result["human_reviews_generated"] == 0
    for path in ("collection.json", "batch-001/packet.json", "batch-001/sources/doc.txt", "batch-001/summary.json"):
        assert (output / path).read_bytes() == original[path]
    assert (output / "index.html").read_text() == "new form"
    assert (output / "batch-001/index.html").read_text() == "new form"
    assert {str(p.relative_to(source)): p.read_bytes() for p in source.rglob("*") if p.is_file()} == original
    for path, sha in read_json(output / "manifest.json")["output_sha256"].items():
        assert digest((output / path).read_bytes()) == sha
    with pytest.raises(FileExistsError):
        build_collection(source, frontend, output)


def test_collection_refresh_rejects_changed_research_input(tmp_path):
    source, frontend = collection_fixture(tmp_path)
    (source / "batch-001/sources/doc.txt").write_text("篡改的原文")
    with pytest.raises(ValueError, match="hash mismatch"):
        build_collection(source, frontend, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_optional_workflow_is_attached_without_changing_material_identity(tmp_path):
    source, frontend = collection_fixture(tmp_path)
    workflow = tmp_path / "workflow.json"
    write_json(workflow, {"schema": "research_workflow_v1", "manual_annotation_required": False,
                          "human_gold": False, "new_method_runs": 0})
    output = tmp_path / "output"
    result = build_collection(source, frontend, output, workflow=workflow)
    assert (output / "workflow.json").read_bytes() == workflow.read_bytes()
    assert (output / "batch-001/packet.json").read_bytes() == (source / "batch-001/packet.json").read_bytes()
    assert result["workflow_sha256"] == digest(workflow.read_bytes())
    assert result["human_reviews_generated"] == 0


def test_invalid_workflow_does_not_create_an_output(tmp_path):
    source, frontend = collection_fixture(tmp_path)
    workflow = tmp_path / "workflow.json"
    write_json(workflow, {"schema": "research_workflow_v1", "manual_annotation_required": "false"})
    with pytest.raises(ValueError, match="Invalid research workflow"):
        build_collection(source, frontend, tmp_path / "output", workflow=workflow)
    assert not (tmp_path / "output").exists()
