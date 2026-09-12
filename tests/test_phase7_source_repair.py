import hashlib
import json
from pathlib import Path

from phase7_source_repair import reextract_case


class Meter:
    def count(self, text):
        return len(text.split())


def digest(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def test_reextract_case_uses_bound_snapshots_and_filters_noise(tmp_path: Path):
    assets = {}
    for revision, body in ((1, "Old"), (2, "New")):
        path = tmp_path / f"{revision}-parse.json"
        payload = {"parse": {"revid": revision, "pageid": 7, "text": (
            f'<div class="mw-parser-output"><p>{body} text</p>'
            '<p><span typeof="mw:Error mw:File">File:bad.jpg</span></p></div>'
        )}}
        path.write_text(json.dumps(payload))
        assets[str(path)] = digest(path.read_bytes())
    case = {
        "id": "wiki-7-1-2", "page_id": 7, "old_revision": 1, "new_revision": 2,
        "assets_sha256": assets, "old_text": "stale", "new_text": "stale",
    }
    repaired = reextract_case(case, Meter())
    assert repaired["old_text"] == "Old text"
    assert repaired["new_text"] == "New text"
    assert repaired["source_sha256"] == [digest("Old text"), digest("New text")]
    assert repaired["source_tokens"] == [2, 2]
