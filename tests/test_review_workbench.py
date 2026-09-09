"""Review integrity tests: human provenance, append-only records and packet isolation."""

import json
import threading
from copy import deepcopy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from review_server import ReviewConflict, ReviewStore, SharedReviewStore, handler
from review_workbench import locate_pages, offset_audit


@pytest.fixture
def packet():
    return {
        "packet_id": "pinned-packet",
        "tasks": [{"id": "d:v1:evidence", "record_id": "d:v1", "kind": "evidence"}],
        "records": [
            {
                "id": "d:v1",
                "document_id": "d",
                "version_id": "1",
                "canonical_sha256": "text-sha",
                "pdf_sha256": "pdf-sha",
                "query_id": "q",
                "evidence": {"start": 1, "end": 3},
                "page_images": ["page1.png", "page2.png"],
            }
        ],
    }


def body(mode="ui_test"):
    return {
        "packet_id": "pinned-packet",
        "mode": mode,
        "reviewer": "test-reviewer",
        "task_id": "d:v1:evidence",
        "decisions": {"source_match": "yes", "sufficiency": "unsure", "answer_accuracy": "issue"},
        "confirmed": True,
        "note": "待核实 <script> never HTML",
        "inspected_pages": [2, 1, 2],
        "inspected_text_sections": ["evidence"],
    }


def test_records_survive_restart_without_overwriting_history(packet, tmp_path):
    store = ReviewStore(packet, tmp_path, "ui_test")
    first = store.save(body())
    payload = body()
    payload["note"] = "second opinion"
    second = store.save(payload)
    assert first["record_id"] != second["record_id"]
    assert len(list(store.folder("test-reviewer").glob("*.json"))) == 2
    restored = ReviewStore(packet, tmp_path, "ui_test").latest("test-reviewer")
    assert restored["d:v1:evidence"] == second
    assert first["actor_type"] == "agent_ui_test"
    assert first["inspected_pages"] == [1, 2]
    assert first["inspected_text_sections"] == ["evidence"]
    assert first["status"] == "needs_followup"
    assert not first["eligible_for_final_evaluation"] and not first["G2_alignment_audit"]
    assert store.latest("different-reviewer") == {}
    assert ReviewStore(packet, tmp_path, "human").latest("test-reviewer") == {}


def shared_body(**extra):
    payload = body()
    del payload["reviewer"]
    return {**payload, "base_record_id": None, **extra}


def test_shared_progress_ignores_names_and_survives_restart(packet, tmp_path):
    store = SharedReviewStore(packet, tmp_path, "ui_test")
    row = store.save(shared_body())
    assert row["progress_scope"] == "shared" and row["reviewer"] == "shared"
    assert store.latest("someone") == store.latest("another") == {row["task_id"]: row}
    assert SharedReviewStore(packet, tmp_path, "ui_test").latest() == store.latest()
    assert SharedReviewStore(packet, tmp_path, "human").latest() == {}
    assert not row["G2_alignment_audit"] and not row["eligible_for_final_evaluation"]


def test_shared_view_preserves_named_history_and_uses_latest_saved_opinion(packet, tmp_path):
    old = ReviewStore(packet, tmp_path, "ui_test")
    first = old.save(body())
    second = old.save({**body(), "reviewer": "another", "note": "most recent"})
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.json")}
    shared = SharedReviewStore(packet, tmp_path, "ui_test")
    assert shared.latest()[first["task_id"]] == second
    shared.save(shared_body(base_record_id=second["record_id"]))
    assert all(p.read_bytes() == contents for p, contents in before.items())
    assert len(list(tmp_path.rglob("*.json"))) == 3
    assert old.latest("test-reviewer")[first["task_id"]] == first


def test_two_simultaneous_clients_cannot_silently_replace_each_other(packet, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = SharedReviewStore(packet, tmp_path, "ui_test")
    barrier = threading.Barrier(2)

    def attempt(note):
        barrier.wait()
        try:
            return store.save(shared_body(note=note))
        except ReviewConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(attempt, ["one", "two"]))
    assert sum(row is not None for row in outcomes) == 1
    current = store.latest()[body()["task_id"]]
    with pytest.raises(ReviewConflict):
        store.save(shared_body(note="stale"))
    updated = store.save(shared_body(note="after reload", base_record_id=current["record_id"]))
    assert store.latest()[current["task_id"]] == updated
    assert len(list(tmp_path.rglob("*.json"))) == 2


def test_shared_backup_accepts_legacy_and_shared_exports_without_overwriting(packet, tmp_path):
    old = ReviewStore(packet, tmp_path / "old", "ui_test")
    old.save(body())
    shared = SharedReviewStore(packet, tmp_path / "shared", "ui_test")
    assert shared.import_reviews(old.export("test-reviewer"))["added"] == 1
    bundle = shared.export()
    assert bundle["schema"] == "local_review_export_v2" and "reviewer" not in bundle
    destination = SharedReviewStore(packet, tmp_path / "restored", "ui_test")
    assert destination.import_reviews(bundle)["added"] == 1
    assert destination.import_reviews(bundle)["unchanged"] == 1
    latest = destination.latest()[body()["task_id"]]
    destination.save(shared_body(note="newer", base_record_id=latest["record_id"]))
    assert destination.import_reviews(bundle)["conflicts"] == [body()["task_id"]]
    assert destination.latest()[body()["task_id"]]["note"] == "newer"
    human = SharedReviewStore(packet, tmp_path / "restored", "human")
    with pytest.raises(ValueError):
        human.import_reviews(bundle)
    forged = deepcopy(bundle)
    forged["mode"] = "human"
    forged["reviews"][0]["mode"] = "human"
    with pytest.raises(ValueError):
        human.import_reviews(forged)
    assert human.latest() == {}


def test_shared_import_rejects_changed_source_binding(packet, tmp_path):
    source = SharedReviewStore(packet, tmp_path / "a", "ui_test")
    source.save(shared_body())
    bundle = source.export()
    bundle["reviews"][0]["canonical_sha256"] = "wrong-version"
    dest = SharedReviewStore(packet, tmp_path / "b", "ui_test")
    with pytest.raises(ValueError):
        dest.import_reviews(bundle)
    assert dest.latest() == {}


def test_shared_http_needs_no_name_and_reports_stale_writes(packet, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    store = SharedReviewStore(packet, tmp_path / "state", "ui_test")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(web, store, "token"))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    conn = HTTPConnection("127.0.0.1", server.server_port)
    try:
        conn.request("GET", "/api/session")
        response = conn.getresponse()
        assert json.loads(response.read())["progress_scope"] == "shared"
        conn.request("GET", "/api/reviews")
        response = conn.getresponse()
        assert response.status == 200 and json.loads(response.read())["reviews"] == []
        headers = {"Content-Type": "application/json", "X-Review-Token": "token"}
        for expected in (201, 409):
            conn.request("POST", "/api/reviews", json.dumps(shared_body()), headers)
            response = conn.getresponse()
            response.read()
            assert response.status == expected
        conn.request("GET", "/api/export?reviewer=ignored")
        response = conn.getresponse()
        assert len(json.loads(response.read())["reviews"]) == 1
    finally:
        conn.close()
        server.shutdown()
        worker.join()
        server.server_close()


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "human"},
        {"packet_id": "other"},
        {"confirmed": False},
        {"decisions": {}},
        {"decisions": None},
        {"reviewer": " "},
        {"inspected_pages": [3]},
        {"inspected_pages": [True]},
        {"inspected_text_sections": ["imaginary"]},
        {"task_id": "unknown"},
    ],
)
def test_incomplete_or_mismatched_reviews_do_not_write(packet, tmp_path, change):
    store = ReviewStore(packet, tmp_path, "ui_test")
    with pytest.raises(ValueError):
        store.save({**body(), **change})
    assert not list(tmp_path.rglob("*.json"))


def test_backup_restores_missing_but_preserves_conflicting_records(packet, tmp_path):
    first = ReviewStore(packet, tmp_path / "first", "ui_test")
    first.save(body())
    bundle = first.export("test-reviewer")
    second = ReviewStore(packet, tmp_path / "second", "ui_test")
    assert second.import_reviews(bundle)["added"] == 1
    assert second.import_reviews(bundle)["unchanged"] == 1
    revised = body()
    revised["note"] = "newer finding"
    second.save(revised)
    assert second.import_reviews(bundle)["conflicts"] == ["d:v1:evidence"]
    assert second.latest("test-reviewer")["d:v1:evidence"]["note"] == "newer finding"
    assert len(list(second.folder("test-reviewer").glob("*.json"))) == 2
    human = ReviewStore(packet, tmp_path / "second", "human")
    with pytest.raises(ValueError):
        human.import_reviews(bundle)
    disguised = deepcopy(bundle)
    disguised["mode"] = "human"
    with pytest.raises(ValueError):
        human.import_reviews(disguised)
    assert human.latest("test-reviewer") == {}


def test_import_validates_all_before_writing(packet, tmp_path):
    packet["tasks"].append({"id": "d:v1:source", "record_id": "d:v1", "kind": "source"})
    store = ReviewStore(packet, tmp_path / "first", "ui_test")
    store.save(body())
    bundle = store.export("test-reviewer")
    invalid = deepcopy(bundle["reviews"][0])
    invalid.update(task_id="d:v1:source", confirmed=False)
    bundle["reviews"].append(invalid)
    destination = ReviewStore(packet, tmp_path / "second", "ui_test")
    with pytest.raises(ValueError):
        destination.import_reviews(bundle)
    assert destination.latest("test-reviewer") == {}


def test_http_origin_validation_and_directory_escape(packet, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("ready")
    store = ReviewStore(packet, tmp_path / "state", "ui_test")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(web, store, "session-token"))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    conn = HTTPConnection("127.0.0.1", server.server_port)

    def request(method, path, payload=None, headers=None):
        conn.request(method, path, payload, headers or {})
        response = conn.getresponse()
        content = response.read()
        return response.status, content

    try:
        assert request("GET", "/")[0] == 200
        assert request("GET", "/%2e%2e/secret.json")[0] == 403
        assert request("GET", "/", headers={"Host": "attacker.invalid"})[0] == 403
        headers = {"Content-Type": "application/json", "X-Review-Token": "session-token"}
        assert (
            request(
                "POST",
                "/api/reviews",
                json.dumps(body()),
                {**headers, "Origin": "https://other.example"},
            )[0]
            == 403
        )
        assert (
            request(
                "POST", "/api/reviews", json.dumps(body()), {"Content-Type": "application/json"}
            )[0]
            == 403
        )
        assert request("POST", "/api/reviews", "[]", headers)[0] == 400
        assert request("POST", "/api/import", "[]", headers)[0] == 400
        assert request("POST", "/api/reviews", json.dumps(body()), headers)[0] == 201
        status, data = request("GET", "/api/export?reviewer=test-reviewer")
        assert status == 200 and len(json.loads(data)["reviews"]) == 1
    finally:
        conn.close()
        server.shutdown()
        worker.join()
        server.server_close()


def test_page_hints_are_not_evidence_labels():
    assert locate_pages(
        "first\nsecond third", ["First second third", "No match", "first second third"]
    ) == [1, 3]
    assert locate_pages("unavailable quote", ["not available"]) == []


def test_small_batch_route_keeps_existing_progress_separate(packet, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "index.html").write_text("old batch")
    (second / "index.html").write_text("new batch")
    next_packet = {**deepcopy(packet), "packet_id": "next-packet"}
    original = SharedReviewStore(packet, tmp_path / "state", "ui_test")
    next_store = SharedReviewStore(next_packet, tmp_path / "state", "ui_test")
    original.save(shared_body())
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(first, original, "token",
                                 next_packet=second, next_store=next_store))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    conn = HTTPConnection("127.0.0.1", server.server_port)

    def request(method, path, value=None):
        conn.request(method, path, json.dumps(value) if value else None,
                     {"Content-Type": "application/json", "X-Review-Token": "token"})
        response = conn.getresponse()
        return response.status, response.read()

    try:
        assert request("GET", "/next/")[1] == b"new batch"
        assert request("GET", "/")[1] == b"old batch"
        assert json.loads(request("GET", "/next/api/session")[1])["packet_id"] == "next-packet"
        assert json.loads(request("GET", "/api/session")[1])["packet_id"] == packet["packet_id"]
        assert request("GET", "/next/%2e%2e/index.html")[0] == 403
        assert request("POST", "/next/api/reviews", shared_body())[0] == 400
        assert request("POST", "/next/api/reviews", shared_body(packet_id="next-packet"))[0] == 201
        assert len(original.latest()) == len(next_store.latest()) == 1
        assert original.latest()["d:v1:evidence"]["packet_id"] != next_store.latest()["d:v1:evidence"]["packet_id"]
    finally:
        conn.close()
        server.shutdown()
        worker.join()
        server.server_close()


@pytest.mark.parametrize(
    "text,offsets,available",
    [
        ("A B", [(0, 1), (2, 3)], True),
        ("AB", [(0, 1), (0, 2)], False),
        ("AB", [(0, 1)], False),
    ],
)
def test_offset_audit_preserves_unavailable_measurements(text, offsets, available):
    class Meter:
        def encode(self, text, special=False):
            return SimpleNamespace(ids=list(range(len(offsets))), offsets=offsets)

    result = offset_audit(
        {"text": text, "document_id": "toy", "version_id": "1", "text_sha256": "sha"}, Meter()
    )
    assert result["formal_attribution_available"] is available
    assert (result["na_reason"] is None) is available


def test_frontend_refresh_keeps_packet_and_materials_unchanged(tmp_path):
    from dataset_pilot import digest, read_json, write_json
    from review_frontend import build

    packet_dir = tmp_path / "packet"
    packet_dir.mkdir()
    (packet_dir / "assets").mkdir()
    (packet_dir / "assets/source.pdf").write_bytes(b"pinned pdf")
    (packet_dir / "assets/page.png").write_bytes(b"pinned image")
    write_json(
        packet_dir / "packet.json",
        {
            "packet_id": "immutable",
            "records": [{"pdf_file": "assets/source.pdf", "page_images": ["assets/page.png"]}],
        },
    )
    write_json(packet_dir / "summary.json", {"human_reviews_at_build": 0})
    write_json(
        packet_dir / "manifest.json",
        {
            "status": "success",
            "output_sha256": {
                str(p.relative_to(packet_dir)): digest(p.read_bytes())
                for p in packet_dir.rglob("*")
                if p.is_file()
            },
        },
    )
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("new layout")
    (frontend / "assets").mkdir()
    (frontend / "assets/app.js").write_text("new frontend")
    output = tmp_path / "new"
    result = build(packet_dir, frontend, output)
    assert result["research_inputs_changed"] is False
    assert result["human_reviews_generated"] == 0
    assert (output / "packet.json").read_bytes() == (packet_dir / "packet.json").read_bytes()
    assert (output / "assets/source.pdf").read_bytes() == b"pinned pdf"
    assert read_json(output / "manifest.json")["status"] == "success"
    with pytest.raises(FileExistsError):
        build(packet_dir, frontend, output)
    coverage = tmp_path / "coverage"
    coverage.mkdir()
    write_json(coverage / "coverage.json", {"cases": []})
    write_json(coverage / "manifest.json", {"status": "success", "output_sha256": {
        "coverage.json": digest((coverage / "coverage.json").read_bytes())}})
    attached = tmp_path / "attached"
    build(packet_dir, frontend, attached, coverage=coverage)
    assert (attached / "packet.json").read_bytes() == (packet_dir / "packet.json").read_bytes()
    assert (attached / "coverage/coverage.json").read_bytes() == (coverage / "coverage.json").read_bytes()
    write_json(coverage / "coverage.json", {"cases": ["tampered"]})
    with pytest.raises(ValueError, match="Coverage result hash mismatch"):
        build(packet_dir, frontend, tmp_path / "bad_coverage", coverage=coverage)
    (packet_dir / "assets/source.pdf").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="hash mismatch"):
        build(packet_dir, frontend, tmp_path / "tampered_output")
    assert not (tmp_path / "tampered_output").exists()


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/path",
        "//example.com",
        "https://user@example.com",
        "https://*.example.com",
        "https://example.com?query=1",
    ],
)
def test_public_origin_rejects_ambiguous_or_unsafe_configuration(value):
    from review_server import public_origin

    with pytest.raises(ValueError):
        public_origin(value)


def test_reverse_proxy_accepts_only_configured_origin(packet, tmp_path):
    from review_server import public_origin

    assert public_origin("https://review.example.com/") == "https://review.example.com"
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("ready")
    store = ReviewStore(packet, tmp_path / "records", "ui_test")
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), handler(web, store, "token", "https://review.example.com")
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    conn = HTTPConnection("127.0.0.1", server.server_port)
    try:
        base = {
            "Host": "review.example.com",
            "Content-Type": "application/json",
            "X-Review-Token": "token",
        }
        for origin, expected in [
            ("https://wrong.example.com", 403),
            ("https://review.example.com", 201),
        ]:
            conn.request("POST", "/api/reviews", json.dumps(body()), {**base, "Origin": origin})
            response = conn.getresponse()
            response.read()
            assert response.status == expected
    finally:
        conn.close()
        server.shutdown()
        worker.join()
        server.server_close()
