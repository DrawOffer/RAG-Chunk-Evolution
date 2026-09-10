"""Loopback-only review server. Human records are append-only and separate from frozen packets."""

import argparse
import json
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from dataset_pilot import digest, read_json

FIELDS = {
    "revision": ("change_match", "context_sufficient", "readable"),
    "source": ("version_match", "body_scope", "extraction_quality"),
    "evidence": ("source_match", "sufficiency", "answer_accuracy"),
}


class ReviewStore:
    progress_scope = "individual_legacy"

    def __init__(self, packet, state, mode="human"):
        if mode not in {"human", "ui_test"}:
            raise ValueError("Unsupported review mode")
        self.packet, self.state, self.mode = packet, Path(state), mode
        self.tasks = {t["id"]: t for t in packet["tasks"]}
        self.records = {r["id"]: r for r in packet["records"]}
        self.lock = threading.RLock()

    def reviewer(self, value):
        if (
            not isinstance(value, str)
            or not 1 <= len(value.strip()) <= 80
            or any(ord(c) < 32 for c in value)
        ):
            raise ValueError("请填写 1–80 字的审阅称呼")
        return value.strip()

    def folder(self, reviewer):
        return self.state / self.mode / self.packet["packet_id"] / digest(self.reviewer(reviewer))

    def latest(self, reviewer):
        with self.lock:
            result = {}
            for path in sorted(self.folder(reviewer).glob("*.json")):
                row = read_json(path)
                if (
                    row["packet_id"] != self.packet["packet_id"]
                    or row["reviewer"] != self.reviewer(reviewer)
                    or row["mode"] != self.mode
                ):
                    raise ValueError("审阅记录与当前材料不一致，未载入")
                result[row["task_id"]] = row
            return result

    def validate(self, body):
        if not isinstance(body, dict):
            raise ValueError("需要一条 JSON 审核记录")
        reviewer = self.reviewer(body.get("reviewer"))
        if body.get("packet_id") != self.packet["packet_id"] or body.get("mode") != self.mode:
            raise ValueError("材料版本或审核模式不一致，不能保存")
        task = self.tasks.get(body.get("task_id"))
        if task is None:
            raise ValueError("未知审核项")
        record = self.records[task["record_id"]]
        review_format = body.get("review_format", "legacy_fields_v1")
        if review_format not in {"legacy_fields_v1", "answer_check_v1"}:
            raise ValueError("未知的审核表单版本")
        overall = review_format == "answer_check_v1"
        if overall and (self.progress_scope != "shared" or task["kind"] != "evidence"
                        or record.get("source_type") != "text"):
            raise ValueError("整体回答判断仅适用于共用的文字证据核对")
        required_fields = ("answer_verdict",) if overall else FIELDS[task["kind"]]
        decisions = body.get("decisions", {})
        if (
            not isinstance(decisions, dict)
            or set(decisions) != set(required_fields)
            or any(v not in {"yes", "issue", "unsure"} for v in decisions.values())
        ):
            raise ValueError("请逐项选择判断；没有默认通过选项")
        if body.get("confirmed") is not True:
            raise ValueError("请确认已核对当前版本的材料")
        note = body.get("note", "")
        if not isinstance(note, str) or len(note) > 10000:
            raise ValueError("说明不能超过 10000 字")
        pages = body.get("inspected_pages", [])
        if not isinstance(pages, list) or any(
            type(p) is not int or not 1 <= p <= len(record["page_images"]) for p in pages
        ):
            raise ValueError("查看页码无效")
        sections = body.get("inspected_text_sections", [])
        allowed_sections = {"evidence", "head", "middle", "tail", "full", "changes"}
        if not isinstance(sections, list) or any(
            not isinstance(s, str) or s not in allowed_sections for s in sections
        ):
            raise ValueError("查看文本范围无效")
        positive = decisions.get("answer_verdict" if overall else "sufficiency") == "yes"
        if record.get("answerable") is False and positive and "full" not in sections:
            raise ValueError("确认这一版没有充分依据前，请展开全文核查；拿不准可以记录不确定")
        values = set(decisions.values())
        status = (
            "needs_followup"
            if "issue" in values
            else "uncertain"
            if "unsure" in values
            else "checked"
        )
        return {
            "schema": "local_review_event_v1",
            "packet_id": self.packet["packet_id"],
            "mode": self.mode,
            "actor_type": "human_self_report" if self.mode == "human" else "agent_ui_test",
            "reviewer": reviewer,
            "task_id": task["id"],
            "kind": task["kind"],
            "document_id": record["document_id"],
            "version_id": record["version_id"],
            "canonical_sha256": record["canonical_sha256"],
            "pdf_sha256": record["pdf_sha256"],
            **(
                {
                    "source_type": "text",
                    "source_sha256": record["source_sha256"],
                    "counterpart_id": record["counterpart_id"],
                    "counterpart_canonical_sha256": self.records[record["counterpart_id"]][
                        "canonical_sha256"
                    ],
                    "review_scope": "readability_and_display_check_not_alignment_validation"
                    if task["kind"] == "revision"
                    else "draft_evidence_review",
                }
                if record.get("source_type") == "text"
                else {}
            ),
            "query_id": record["query_id"] if task["kind"] == "evidence" else None,
            "evidence": record["evidence"] if task["kind"] == "evidence" else None,
            **({key: record.get(key) for key in ("answerable", "evidence_sets", "absence_reason")}
               if "evidence_sets" in record else {}),
            **({"review_format": "answer_check_v1", "review_scope": "overall_answer_grounding_review"}
               if overall else {}),
            "decisions": decisions,
            "note": note,
            "confirmed": True,
            "inspected_pages": sorted(set(pages)),
            "inspected_text_sections": sorted(set(sections)),
            "status": status,
            "eligible_for_final_evaluation": False,
            "G2_alignment_audit": False,
        }

    def save(self, body):
        row = self.validate(body)
        with self.lock:
            folder = self.folder(row["reviewer"])
            folder.mkdir(parents=True, exist_ok=True)
            row.update(
                record_id=uuid.uuid4().hex, created_at=datetime.now(timezone.utc).isoformat()
            )
            target = folder / f"{time.time_ns():020d}-{row['record_id']}.json"
            payload = (
                json.dumps(row, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            ).encode()
            # Atomic creation, never rewrite an earlier review or a frozen input.
            import os

            temp = target.with_suffix(".pending")
            with temp.open("xb") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            temp.rename(target)
            return row

    def export(self, reviewer):
        return {
            "schema": "local_review_export_v1",
            "packet_id": self.packet["packet_id"],
            "mode": self.mode,
            "reviewer": self.reviewer(reviewer),
            "reviews": list(self.latest(reviewer).values()),
        }

    def import_reviews(self, bundle):
        if not isinstance(bundle, dict):
            raise ValueError("需要本页导出的 JSON 备份")
        if (
            bundle.get("schema") != "local_review_export_v1"
            or bundle.get("packet_id") != self.packet["packet_id"]
            or bundle.get("mode") != self.mode
        ):
            raise ValueError("备份不属于这批材料或审核模式")
        reviewer = self.reviewer(bundle.get("reviewer"))
        reviews = bundle.get("reviews")
        if (
            not isinstance(reviews, list)
            or len(reviews) > len(self.tasks)
            or any(not isinstance(r, dict) for r in reviews)
        ):
            raise ValueError("备份记录数量无效")
        if len({r.get("task_id") for r in reviews}) != len(reviews):
            raise ValueError("备份包含重复审核项")
        clean = []
        for item in reviews:
            if item.get("reviewer") != reviewer or item.get("actor_type") != (
                "human_self_report" if self.mode == "human" else "agent_ui_test"
            ):
                raise ValueError("备份审阅者或记录来源不一致")
            clean.append(self.validate(item))
        added, same, conflicts = 0, 0, []
        with self.lock:
            existing = self.latest(reviewer)
            for row in clean:
                old = existing.get(row["task_id"])
                if old:
                    if all(row[k] == old[k] for k in ("decisions", "note", "confirmed")):
                        same += 1
                    else:
                        conflicts.append(row["task_id"])
                else:
                    self.save(row)
                    added += 1
        return {"added": added, "unchanged": same, "conflicts": conflicts, "reviewer": reviewer}


class ReviewConflict(ValueError):
    """A stale browser must not replace a newer shared judgment."""


class SharedReviewStore(ReviewStore):
    """One append-only progress view per packet/mode, including existing named records."""

    progress_scope = "shared"

    def folder(self, reviewer=None):
        return self.state / self.mode / self.packet["packet_id"] / "shared"

    def validate(self, body):
        if not isinstance(body, dict):
            raise ValueError("需要一条 JSON 审核记录")
        row = super().validate({**body, "reviewer": "shared"})
        row.update(schema="local_review_event_v3" if row.get("review_format") == "answer_check_v1"
                   else "local_review_event_v2", progress_scope="shared")
        return row

    def checked_record(self, item):
        """Validate provenance and material binding without relabeling old human records."""
        clean = self.validate(item)
        expected_actor = "human_self_report" if self.mode == "human" else "agent_ui_test"
        if item.get("actor_type") != expected_actor:
            raise ValueError("备份或历史记录的来源与当前模式不一致")
        if clean.get("review_format") == "answer_check_v1" and (
            item.get("schema") != "local_review_event_v3"
            or item.get("review_scope") != "overall_answer_grounding_review"
        ):
            raise ValueError("整体判断的记录版本或审核用途不一致")
        for key in (
            "kind",
            "document_id",
            "version_id",
            "canonical_sha256",
            "pdf_sha256",
            "query_id",
            "evidence",
            "source_type",
            "source_sha256",
            "counterpart_id",
            "counterpart_canonical_sha256",
            "answerable",
            "evidence_sets",
            "absence_reason",
        ):
            if item.get(key) != clean.get(key):
                raise ValueError("备份或历史记录与当前原文不一致")
        if (
            item.get("G2_alignment_audit") is not False
            or item.get("eligible_for_final_evaluation") is not False
        ):
            raise ValueError("不能把其他审核用途的记录作为本页试审进度")
        return clean

    def latest(self, reviewer=None):
        with self.lock:
            result = {}
            packet_folder = self.folder().parent
            # Existing filenames start with save time, so ordering works across named folders.
            for path in sorted(
                packet_folder.glob("*/*.json"), key=lambda p: (p.name, p.parent.name)
            ):
                item = read_json(path)
                self.checked_record(item)
                if not isinstance(item.get("record_id"), str):
                    raise ValueError("历史记录缺少保存版本")
                result[item["task_id"]] = item
            return result

    def save(self, body):
        self.validate(body)
        with self.lock:
            current = self.latest().get(body["task_id"])
            if "base_record_id" not in body or body["base_record_id"] != (
                current["record_id"] if current else None
            ):
                raise ReviewConflict("这项已更新，请载入最新记录后继续；当前草稿仍保留")
            return super().save(body)

    def export(self, reviewer=None):
        return {
            "schema": "local_review_export_v2",
            "progress_scope": "shared",
            "packet_id": self.packet["packet_id"],
            "mode": self.mode,
            "reviews": list(self.latest().values()),
        }

    def import_reviews(self, bundle):
        if not isinstance(bundle, dict):
            raise ValueError("需要本页导出的 JSON 备份")
        if (
            bundle.get("schema") not in {"local_review_export_v1", "local_review_export_v2"}
            or bundle.get("packet_id") != self.packet["packet_id"]
            or bundle.get("mode") != self.mode
        ):
            raise ValueError("备份不属于这批材料或审核模式")
        if (
            bundle["schema"] == "local_review_export_v2"
            and bundle.get("progress_scope") != "shared"
        ):
            raise ValueError("备份进度范围无效")
        reviews = bundle.get("reviews")
        if (
            not isinstance(reviews, list)
            or len(reviews) > len(self.tasks)
            or any(not isinstance(r, dict) for r in reviews)
        ):
            raise ValueError("备份记录数量无效")
        if len({r.get("task_id") for r in reviews}) != len(reviews):
            raise ValueError("备份包含重复审核项")
        clean = []
        for item in reviews:
            if bundle["schema"] == "local_review_export_v1" and item.get("reviewer") != bundle.get(
                "reviewer"
            ):
                raise ValueError("旧备份的记录来源不一致")
            clean.append(self.checked_record(item))
        added, same, conflicts = 0, 0, []
        with self.lock:
            existing = self.latest()
            for row in clean:
                old = existing.get(row["task_id"])
                if old:
                    if all(row[k] == old[k] for k in ("decisions", "note", "confirmed")):
                        same += 1
                    else:
                        conflicts.append(row["task_id"])
                else:
                    self.save({**row, "base_record_id": None})
                    added += 1
        return {"added": added, "unchanged": same, "conflicts": conflicts}


def public_origin(value):
    if value is None:
        return None
    parsed = urlparse(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or "*" in parsed.netloc
    ):
        raise ValueError("Public origin must be one exact http(s) origin without a path")
    _ = parsed.port
    return f"{parsed.scheme}://{parsed.netloc}"


def handler(packet_dir, store, token, external_origin=None, next_packet=None, next_store=None,
            collection_routes=None):
    root = packet_dir.resolve()
    external_origin = public_origin(external_origin)
    if (next_packet is None) != (next_store is None):
        raise ValueError("Next packet and store must be supplied together")

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def allowed_host(self):
            hosts = {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }
            if external_origin:
                hosts.add(urlparse(external_origin).netloc)
            return self.headers.get("Host") in hosts

        def route(self):
            parsed = urlparse(self.path)
            for prefix, (folder, route_store) in sorted((collection_routes or {}).items(), reverse=True):
                if parsed.path.startswith(prefix):
                    return folder.resolve(), route_store, parsed._replace(path="/" + parsed.path[len(prefix):])
            if next_packet is not None and parsed.path.startswith("/next/"):
                return next_packet.resolve(), next_store, parsed._replace(path=parsed.path[5:])
            return root, store, parsed

        def send_json(self, obj, status=200):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed_host():
                return self.send_json({"error": "仅接受本机地址"}, 403)
            current_root, current_store, parsed = self.route()
            try:
                if parsed.path == "/api/session":
                    return self.send_json(
                        {
                            "token": token,
                            "mode": current_store.mode,
                            "packet_id": current_store.packet["packet_id"],
                            "progress_scope": current_store.progress_scope,
                            "review_formats": ["legacy_fields_v1", "answer_check_v1"]
                            if current_store.progress_scope == "shared" else ["legacy_fields_v1"],
                        }
                    )
                if parsed.path in {"/api/reviews", "/api/export"}:
                    name = parse_qs(parsed.query).get("reviewer", [""])[0]
                    return self.send_json(current_store.export(name))
                if parsed.path.startswith("/api/"):
                    return self.send_json({"error": "未知接口"}, 404)
                target = (current_root / unquote(parsed.path).lstrip("/")).resolve()
                if (
                    not target.is_relative_to(current_root)
                    or target.is_dir()
                    and parsed.path not in {"/", "/index.html"}
                ):
                    return self.send_json({"error": "不可访问该路径"}, 403)
                self.directory = str(current_root)
                self.path = parsed.geturl()
                return super().do_GET()
            except (ValueError, OSError, KeyError) as exc:
                return self.send_json({"error": str(exc)}, 400)

        def do_POST(self):
            origin = self.headers.get("Origin")
            expected = f"http://{self.headers.get('Host')}"
            if (
                not self.allowed_host()
                or origin not in {None, expected, external_origin}
                or self.headers.get("X-Review-Token") != token
            ):
                return self.send_json({"error": "保存请求来源无效，请刷新网页重试"}, 403)
            if self.headers.get_content_type() != "application/json":
                return self.send_json({"error": "需要 JSON 记录"}, 415)
            try:
                _, current_store, parsed = self.route()
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1_000_000:
                    raise ValueError("记录长度无效")
                body = json.loads(self.rfile.read(length))
                if parsed.path == "/api/reviews":
                    return self.send_json(current_store.save(body), 201)
                if parsed.path == "/api/import":
                    return self.send_json(current_store.import_reviews(body))
                return self.send_json({"error": "未知接口"}, 404)
            except ReviewConflict as exc:
                return self.send_json({"error": str(exc)}, 409)
            except (ValueError, TypeError, OSError, KeyError) as exc:
                return self.send_json({"error": str(exc)}, 400)

        def list_directory(self, path):
            self.send_error(403)
            return None

        def log_message(self, fmt, *args):
            pass

    return Handler


def load_collection(folder, state, mode, index_store):
    """Load immutable small batches, each with its own shared human progress."""
    folder = folder.resolve()
    if state.resolve().is_relative_to(folder):
        raise ValueError("Review state must be outside the immutable collection")
    manifest = read_json(folder / "manifest.json")
    if manifest.get("status") != "success":
        raise ValueError("Cannot serve an incomplete collection")
    for name, expected in manifest["output_sha256"].items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder) or digest(path.read_bytes()) != expected:
            raise ValueError("Collection asset hash mismatch")
    collection = read_json(folder / "collection.json")
    routes = {"/supplement/": (folder, index_store)}
    for batch in collection["batches"]:
        name = batch["directory"]
        if not isinstance(name, str) or not name.startswith("batch-") or not name[6:].isdigit():
            raise ValueError("Invalid collection batch name")
        path = (folder / name).resolve()
        if not path.is_relative_to(folder):
            raise ValueError("Invalid collection batch path")
        packet = read_json(path / "packet.json")
        if packet["packet_id"] != batch["packet_id"] or len(packet["tasks"]) > 6:
            raise ValueError("Collection batch identity or size mismatch")
        prefix = f"/supplement/{name}/"
        if prefix in routes:
            raise ValueError("Duplicate collection batch")
        routes[prefix] = (path, SharedReviewStore(packet, state, mode))
    return routes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--packet", type=Path, required=True)
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--next-packet", type=Path, help="Optional small new review batch at /next/; old progress is retained")
    p.add_argument("--collection", type=Path, help="Immutable small review batches served at /supplement/")
    p.add_argument("--port", type=int, default=8876)
    p.add_argument("--mode", choices=["human", "ui_test"], default="human")
    p.add_argument(
        "--public-origin",
        type=public_origin,
        help="Exact external origin when behind a reverse proxy; does not change the loopback bind",
    )
    a = p.parse_args()
    if a.state.resolve().is_relative_to(a.packet.resolve()):
        raise ValueError("Review state must be outside the immutable packet")
    manifest = read_json(a.packet / "manifest.json")
    if manifest["status"] != "success":
        raise ValueError("Cannot serve an incomplete review packet")
    for name, expected in manifest["output_sha256"].items():
        if digest((a.packet / name).read_bytes()) != expected:
            raise ValueError(f"Packet hash mismatch: {name}")
    store = SharedReviewStore(read_json(a.packet / "packet.json"), a.state, a.mode)
    next_store = None
    if a.next_packet:
        if a.state.resolve().is_relative_to(a.next_packet.resolve()):
            raise ValueError("Review state must be outside the next packet")
        manifest = read_json(a.next_packet / "manifest.json")
        if manifest["status"] != "success":
            raise ValueError("Cannot serve an incomplete next packet")
        for name, expected in manifest["output_sha256"].items():
            asset = (a.next_packet / name).resolve()
            if not asset.is_relative_to(a.next_packet.resolve()) or digest(asset.read_bytes()) != expected:
                raise ValueError(f"Next packet hash mismatch: {name}")
        next_store = SharedReviewStore(read_json(a.next_packet / "packet.json"), a.state, a.mode)
    collection_routes = load_collection(a.collection, a.state, a.mode, store) if a.collection else None
    server = ThreadingHTTPServer(
        ("127.0.0.1", a.port), handler(a.packet, store, secrets.token_urlsafe(32), a.public_origin,
                                    a.next_packet, next_store, collection_routes)
    )
    print(f"Review workbench: http://127.0.0.1:{a.port}/ — mode={a.mode}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
