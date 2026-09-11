"""Re-fetch fixed revision pairs; freeze a NEW rendering and preserve source concerns.

No replacement selection, questions, embeddings, or chunking scores are used.
A matching token count is not proof that a rendering matches a historical snapshot.
"""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import subprocess
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "RAG-Chunk-Evolution/0.2 (revision reproducibility; github.com/ql-link/RAG-Chunk-Evolution)"


def sha(data):
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def download(url, timeout=45):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def pinned_asset(asset):
    path = ROOT / asset["path"]
    if not path.is_file():
        data = download(asset["url"])
        if sha(data) != asset["sha256"]:
            raise ValueError(f"Downloaded asset hash mismatch: {asset['path']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    if sha(path.read_bytes()) != asset["sha256"]:
        raise ValueError(f"Existing asset hash mismatch: {asset['path']}")
    return path


def api(language, params, destination, spacing=1.0):
    if language not in {"zh", "en"}:
        raise ValueError("Unsupported language")
    if destination.exists():
        raise FileExistsError(destination)
    url = f"https://{language}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {**params, "format": "json", "formatversion": 2, "maxlag": 5})
    for attempt in range(2):
        time.sleep(spacing)
        try:
            data = download(url)
            result = json.loads(data)
            if "error" in result:
                raise ValueError(f"Wikipedia API: {result['error']}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(data)
            return result
        except urllib.error.HTTPError as exc:
            # Respect access denials; never rotate identities or bypass the server.
            if attempt or exc.code not in {429, 502, 503, 504}:
                raise
            retry = exc.headers.get("Retry-After", "10")
            if not retry.isdecimal() or int(retry) > 60:
                raise
            time.sleep(max(10, int(retry)))
        except (urllib.error.URLError, TimeoutError):
            if attempt:
                raise
            time.sleep(5)
    raise RuntimeError("Exhausted bounded requests")


def validate_metadata(sample, response):
    pages = response.get("query", {}).get("pages", [])
    if len(pages) != 1:
        raise ValueError("Expected exactly one page")
    page = pages[0]
    _, page_id, old_id, new_id = sample["case_id"].split("-")
    page_id, old_id, new_id = map(int, (page_id, old_id, new_id))
    revisions = {r["revid"]: r for r in page.get("revisions", [])}
    if (page.get("pageid") != page_id or set(revisions) != {old_id, new_id}
            or revisions[new_id].get("parentid") != old_id):
        raise ValueError("Page identity or adjacent revision check failed")
    for index, rid in enumerate((old_id, new_id)):
        revision = revisions[rid]
        if revision.get("timestamp") != sample["timestamps"][index]:
            raise ValueError("Timestamp differs from frozen source record")
        main = revision.get("slots", {}).get("main", {})
        if main.get("contentmodel") != "wikitext" or not isinstance(main.get("content"), str):
            raise ValueError("Missing or unsupported exact revision content")
    return page, [revisions[old_id], revisions[new_id]]


def review_hints(revisions, following):
    pattern = re.compile(r"revert|undid|vandal|undo|blank|\brv[v]?\b|回退|撤销|撤銷|還原|破壞|清空", re.I)
    hints = []
    for label, records in (("pair", revisions), ("following", following)):
        for item in records:
            text = item.get("comment", "") + " " + " ".join(item.get("tags", []))
            if pattern.search(text):
                hints.append({"location": label, "revision": item["revid"], "comment": item.get("comment", "")})
    return hints


def fetch_pair(sample, cohort, raw, meter):
    from revision_coverage import edit_profile
    from simplewiki_pilot import WIKI_END_SECTIONS, canonical

    language = sample["language"]
    _, page_id, old_id, new_id = sample["case_id"].split("-")
    page_id, old_id, new_id = map(int, (page_id, old_id, new_id))
    folder = raw / sample["case_id"]
    metadata = api(language, {"action": "query", "prop": "revisions", "revids": f"{old_id}|{new_id}",
                             "rvprop": "ids|timestamp|comment|content|contentmodel|sha1|tags", "rvslots": "main"},
                   folder / "revisions.json")
    page, revisions = validate_metadata(sample, metadata)
    texts, blocks, unbounded, htmls = [], [], [], []
    for rid in (old_id, new_id):
        parsed = api(language, {"action": "parse", "oldid": rid, "prop": "text", "uselang": language,
                               **({"variant": "zh"} if language == "zh" else {})},
                     folder / f"{rid}-parse.json")["parse"]
        if parsed.get("revid") != rid or parsed.get("pageid") != page_id:
            raise ValueError("Rendered page/revision identity mismatch")
        html = parsed["text"]
        body, body_blocks = canonical(html, WIKI_END_SECTIONS)
        expanded, _ = canonical(html, set())
        texts.append(body)
        blocks.append(body_blocks)
        unbounded.append(expanded)
        htmls.append(html)
    following, following_error = [], None
    if cohort == "source_uncertain_diagnostic":
        try:
            result = api(language, {"action": "query", "prop": "revisions", "pageids": page_id,
                                   "rvstartid": new_id, "rvdir": "newer", "rvlimit": 6,
                                   "rvprop": "ids|timestamp|comment|tags|sha1"}, folder / "following.json")
            next_page, = result["query"]["pages"]
            if next_page["pageid"] != page_id:
                raise ValueError("Following-history page mismatch")
            following = [r for r in next_page.get("revisions", []) if r["revid"] != new_id]
        except Exception as exc:
            following_error = f"{type(exc).__name__}: {exc}"
    counts = [meter.count(text) for text in texts]
    eligibility = min(counts) >= 1024 and max(counts) <= 20000 and texts[0] != texts[1]
    result = {"case_id": sample["case_id"], "document_id": sample["document_id"],
              "language": language, "title": sample["title"], "cohort": cohort,
              "status": "success", "eligible_for_cost_diagnostic": eligibility,
              "size_band_frozen": sample["size_band"], "source_tokens": counts,
              "previous_source_tokens": sample["source_tokens"],
              "token_counts_match_prior": counts == sample["source_tokens"],
              "source_sha256": [sha(t) for t in texts], "html_sha256": [sha(h) for h in htmls],
              "wikitext_sha256": [sha(r["slots"]["main"]["content"]) for r in revisions],
              "timestamps": [r["timestamp"] for r in revisions],
              "revision_comments": [r.get("comment", "") for r in revisions],
              "following_revisions": following, "following_error": following_error,
              "source_hints": review_hints(revisions, following),
              "canonical_blocks": [len(b) for b in blocks],
              "excluded_suffix_chars": [len(a)-len(b) for a, b in zip(unbounded, texts)],
              "previous_rendering_identity": "unverified_original_snapshots_not_in_checkout",
              "source_clearance": "not_promoted_by_automated_checks",
              "body_change_proxy": edit_profile(*texts),
              "raw_wikitext_change_proxy": edit_profile(*[r["slots"]["main"]["content"] for r in revisions])}
    case = {**result, "old_text": texts[0], "new_text": texts[1]}
    return result, case


def bootstrap_assets(bundle):
    tokenizer = read(ROOT / "configs/dataset_pilot_001.json")["tokenizer"]
    pinned_asset(tokenizer)
    assets = read(ROOT / "manifests/steadlith_runtime_001.json")["assets"]
    for asset in assets:
        pinned_asset(asset)
    # A hash-checked abi3 wheel allows replay in an offline Python environment.
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    wheels = []
    for package in lock["package"]:
        if package["name"] != "tokenizers":
            continue
        for wheel in package.get("wheels", []):
            url = wheel["url"]
            if "cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64" in url:
                data = download(url)
                if sha(data) != wheel["hash"].split(":", 1)[1]:
                    raise ValueError("Wheel hash mismatch")
                path = bundle / Path(urllib.parse.urlsplit(url).path).name
                path.write_bytes(data)
                wheels.append(path.name)
    return {"tokenizer": tokenizer, "steadlith_assets": assets, "offline_wheels": wheels}


def run(plan_path, output):
    plan = read(plan_path)
    for path, expected in plan["input_sha256"].items():
        if sha((ROOT / path).read_bytes()) != expected:
            raise ValueError(f"Frozen input changed: {path}")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "basic_source_recheck_v1", "status": "running", "plan_sha256": sha(plan_path.read_bytes()),
                "started_at": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
                "tokenizers_version": importlib.metadata.version("tokenizers"),
                "code_sha256": sha(Path(__file__).read_bytes()), "human_gold": False,
                "final_held_out_used": False, "new_rendering_not_historical_replay": True}
    try:
        from chunking_pilot import TokenMeter
        from tokenizers import Tokenizer

        bundle = output / "assets"
        bundle.mkdir()
        manifest["assets"] = bootstrap_assets(bundle)
        meter = TokenMeter(Tokenizer.from_file(str(ROOT / manifest["assets"]["tokenizer"]["path"])))
        rows, cases = [], []
        source_records = read(ROOT / plan["source_records"])["source_features"]
        cohorts = read(ROOT / plan["cohort_records"])["cohorts"]
        groups = {did: key for key, value in cohorts.items() for did in value["document_ids"]}
        if len(source_records) != plan["expected_documents"] or len(groups) != len(source_records):
            raise ValueError("Frozen sample count mismatch")
        for record in source_records:
            sample = {**record, "cohort": groups[record["document_id"]]}
            print("source", sample["case_id"], flush=True)
            try:
                row, case = fetch_pair(sample, sample["cohort"], output / "raw", meter)
                cases.append(case)
            except Exception as exc:
                row = {"case_id": sample["case_id"], "document_id": sample["document_id"],
                       "language": sample["language"], "cohort": sample["cohort"], "title": sample["title"],
                       "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            rows.append(row)
            write(output / "source_rows" / f"{sample['document_id']}.json", row)
        write(output / "sources.json", cases)
        write(output / "source_audit.json", {"rows": rows, "attempted": len(rows), "fetched": len(cases),
                                             "independent_content_review_completed": False,
                                             "original_source_cohorts_preserved": True})
        manifest["status"] = "completed" if len(cases) == len(rows) else "completed_with_source_failures"
        # Package only named public dependencies, not a virtualenv or credentials.
        archive_paths = [manifest["assets"]["tokenizer"]["path"]] + [a["path"] for a in manifest["assets"]["steadlith_assets"]]
        subprocess.run(["tar", "-czf", str(output / "assets.tar.gz"), *archive_paths], cwd=ROOT, check=True)
    except BaseException as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): sha(p.read_bytes())
                                     for p in sorted(output.rglob("*")) if p.is_file() and p.name != "manifest.json"}
        write(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.plan, args.output)
