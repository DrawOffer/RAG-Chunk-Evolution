"""Freeze a bounded, method-blind search for larger adjacent Wikipedia revisions."""

import argparse
import json
import re
import time
import urllib.error
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from simplewiki_pilot import WIKI_END_SECTIONS, canonical
from tokenizers import Tokenizer
from wikipedia_snapshot import fetch as fetch_once


def fetch(language, params, destination):
    destination = Path(destination)
    if destination.exists():
        return fetch_once(language, params, destination)
    for attempt in range(3):
        time.sleep(3)
        try:
            return fetch_once(language, params, destination)
        except (urllib.error.URLError, TimeoutError) as exc:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.with_suffix(".attempts.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"attempt": attempt + 1, "error": str(exc)}) + "\n")
            if attempt == 2:
                raise
            delay = 10
            if isinstance(exc, urllib.error.HTTPError):
                if exc.code not in (429, 502, 503, 504):
                    raise
                retry = exc.headers.get("Retry-After", "60")
                # Do not continue repeatedly against a long server-requested pause.
                if not retry.isdecimal() or int(retry) > 120:
                    raise
                delay = max(60, int(retry))
            print(f"Retrying {destination.name} after {delay}s: {exc}", flush=True)
            time.sleep(delay)


def flagged(revision):
    text = revision.get("comment", "") + " " + " ".join(revision.get("tags", []))
    return bool(re.search(r"revert|undid|vandal|undo|blank|回退|撤销|撤銷|還原|破壞|清空", text, re.I))


def select_candidates(histories, plan):
    selected, pool = [], []
    for sample, history in histories:
        page, = history["query"]["pages"]
        if page["pageid"] != sample["page_id"]:
            raise ValueError("History page identity mismatch")
        by_id = {r["revid"]: r for r in page["revisions"]}
        for revision in by_id.values():
            parent = by_id.get(revision["parentid"])
            if parent is None:
                continue
            fraction = abs(revision["size"] - parent["size"]) / max(
                1, revision["size"] + parent["size"]
            )
            pool.append({
                "wiki": sample["wiki"], "language": sample["language"],
                "page_id": sample["page_id"], "title": sample["title"],
                "topic": sample["topic"], "topic_group": sample["topic_group"],
                "old_revision": parent["revid"], "new_revision": revision["revid"],
                "comment": revision.get("comment", ""),
                "tags": revision.get("tags", []),
                "revert_or_disruption_hint": flagged(revision) or flagged(parent),
                "discovery_byte_fraction": fraction,
                "old_bytes": parent["size"], "new_bytes": revision["size"],
            })
    for language in ("zh", "en"):
        for low, high in plan["discovery_byte_bands"]:
            candidates = [r for r in pool if r["language"] == language
                          and low < r["discovery_byte_fraction"] <= high]
            counts = Counter()
            for _ in range(plan["natural_candidates_per_language_per_proxy_band"]):
                if not candidates:
                    break
                row = min(candidates, key=lambda r: (
                    r["revert_or_disruption_hint"], counts[r["page_id"]],
                    abs(r["discovery_byte_fraction"] - (low + high) / 2), r["new_revision"],
                ))
                candidates.remove(row)
                counts[row["page_id"]] += 1
                selected.append({**row, "discovery_band": [low, high]})
    return selected, pool


def load_pair(sample, folder, meter, minimum, fetcher=None):
    fetcher = fetcher or fetch
    language = sample["language"]
    old_id, new_id = sample["old_revision"], sample["new_revision"]
    meta_path = folder / f"{old_id}-{new_id}-revisions.json"
    metadata = fetcher(language, {
        "action": "query", "prop": "revisions", "revids": f"{old_id}|{new_id}",
        "rvprop": "ids|timestamp|comment|content|contentmodel", "rvslots": "main",
    }, meta_path)
    page, = metadata["query"]["pages"]
    revisions = {r["revid"]: r for r in page["revisions"]}
    if page["pageid"] != sample["page_id"] or revisions[new_id]["parentid"] != old_id:
        raise ValueError("Not an adjacent revision pair of the expected page")
    texts, assets = [], {str(meta_path): digest(meta_path.read_bytes())}
    for rid in (old_id, new_id):
        # Retain exact wikitext as well as the retrieval-time rendering.
        content = revisions[rid]["slots"]["main"]["content"]
        if not isinstance(content, str):
            raise ValueError("Missing revision content")
        path = folder / f"{rid}-parse.json"
        parsed = fetcher(language, {
            "action": "parse", "oldid": rid, "prop": "text", "uselang": language,
            **({"variant": "zh"} if language == "zh" else {}),
        }, path)["parse"]
        if parsed["revid"] != rid or parsed["pageid"] != sample["page_id"]:
            raise ValueError("Rendering revision/page mismatch")
        text, _ = canonical(parsed["text"], WIKI_END_SECTIONS)
        texts.append(text)
        assets[str(path)] = digest(path.read_bytes())
    counts = [meter.count(t) for t in texts]
    reason = "below_1024_tokens" if min(counts) < minimum else (
        "no_body_change" if texts[0] == texts[1] else None
    )
    return {
        **sample, "id": f"{sample['wiki']}-{sample['page_id']}-{old_id}-{new_id}",
        "document_id": f"{sample['wiki']}-{sample['page_id']}",
        "cohort": "natural", "review_status": "unreviewed",
        "old_text": texts[0], "new_text": texts[1], "source_tokens": counts,
        "source_sha256": [digest(t) for t in texts],
        "source_urls": [f"https://{language}.wikipedia.org/w/index.php?oldid={i}"
                        for i in (old_id, new_id)],
        "timestamps": [revisions[i]["timestamp"] for i in (old_id, new_id)],
        "assets_sha256": assets, "eligibility": "excluded" if reason else "included",
        "exclusion_reason": reason,
    }


def prepare(root, plan_path, output):
    plan = read_json(plan_path)
    config = read_json(root / plan["source_config"])
    raw = root / plan["raw_directory"]
    # Selection and source inputs are saved before any method runner is invoked.
    history_pairs = []
    for sample in config["samples"]:
        language = config["collections"][sample["wiki"]]["language"]
        history = fetch(language, {
            "action": "query", "prop": "revisions", "pageids": sample["page_id"],
            "rvprop": "ids|timestamp|comment|size|tags",
            "rvlimit": plan["history_limit_per_article"], "rvstart": plan["before"],
        }, raw / language / f"{sample['page_id']}-history.json")
        history_pairs.append(({**sample, "language": language}, history))
    selected, pool = select_candidates(history_pairs, plan)
    selection = {"plan_sha256": digest(plan_path.read_bytes()), "selected": selected,
                 "candidate_pool": pool}
    selection_path = raw / "selection.json"
    if selection_path.exists() and read_json(selection_path) != selection:
        raise ValueError("Selection changed: use a new acquisition directory")
    if not selection_path.exists():
        write_json(selection_path, selection)
    tokenizer = root / config["tokenizer"]["path"]
    if digest(tokenizer.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer)))
    cases, failures = [], []
    original = []
    for s, _ in history_pairs:
        original.append({k: s[k] for k in (
            "wiki", "language", "page_id", "title", "topic", "topic_group",
            "old_revision", "new_revision",
        )} | {"original_small_pair": True})
    for s in original + selected:
        try:
            if s.get("original_small_pair"):
                # Reuse the frozen HTML of the existing packet, never a new rendering.
                source = config["collections"][s["wiki"]]
                destination = raw / s["language"]
                destination.mkdir(parents=True, exist_ok=True)
                meta_source = root / source["revisions_file"]
                if digest(meta_source.read_bytes()) != config["input_sha256"][source["revisions_file"]]:
                    raise ValueError("Original revision content hash mismatch")
                original_page, = [p for p in read_json(meta_source)["query"]["pages"]
                                  if p["pageid"] == s["page_id"]]
                pair_meta = {"query": {"pages": [{**original_page, "revisions": [
                    r for r in original_page["revisions"]
                    if r["revid"] in (s["old_revision"], s["new_revision"])
                ]}]}}
                meta_target = destination / f"{s['old_revision']}-{s['new_revision']}-revisions.json"
                if not meta_target.exists():
                    write_json(meta_target, pair_meta)
                for rid in (s["old_revision"], s["new_revision"]):
                    source_path = root / source["raw_dir"] / f"{rid}-parse.json"
                    expected = config["input_sha256"][str(source_path.relative_to(root))]
                    data = source_path.read_bytes()
                    if digest(data) != expected:
                        raise ValueError("Original frozen rendering hash mismatch")
                    target = destination / source_path.name
                    if target.exists() and target.read_bytes() != data:
                        raise ValueError("Original rendering collision")
                    if not target.exists():
                        target.write_bytes(data)
            case = load_pair(s, raw / s["language"], meter, plan["min_source_tokens_natural"])
            cases.append(case)
            print(s["title"], s["new_revision"], case["source_tokens"],
                  case["eligibility"], case["exclusion_reason"], flush=True)
        except Exception as exc:
            failures.append({**s, "error_type": type(exc).__name__, "error": str(exc)})
            print(s["title"], s["new_revision"], type(exc).__name__, str(exc), flush=True)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "cases.json", cases)
    write_json(output / "failures.json", failures)
    write_json(output / "manifest.json", {
        "schema": "revision_coverage_sources_v1", "status": "success",
        "plan_sha256": digest(plan_path.read_bytes()),
        "source_config_sha256": digest((root / plan["source_config"]).read_bytes()),
        "code_sha256": {p: digest((root / p).read_bytes()) for p in (
            "scripts/revision_coverage_sources.py", "scripts/wikipedia_snapshot.py",
            "scripts/simplewiki_pilot.py", "scripts/chunking_pilot.py")},
        "raw_sha256": {str(p.relative_to(root)): digest(p.read_bytes())
                       for p in sorted(raw.rglob("*")) if p.is_file()},
        "output_sha256": {p.name: digest(p.read_bytes()) for p in sorted(output.glob("*.json"))},
        "method_results_used_for_selection": False, "human_reviews_generated": 0,
        "failures": len(failures),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("configs/revision_coverage_001.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(Path(__file__).resolve().parents[1], args.plan, args.output)
