"""Source-only selection of disjoint calibration and comparison Wikipedia articles."""

import argparse
import json
import re
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

from chunking_pilot import TokenMeter
from dataset_pilot import digest, read_json, write_json
from revision_coverage import edit_profile
from revision_coverage_sources import flagged, load_pair
from tokenizers import Tokenizer


def fetch(language, params, destination, resolve_ip=None):
    """Official API through curl; strict TLS, frozen responses, bounded backoff.

    The native urllib transport had repeated TLS EOFs in this environment. The
    query, API response format and source identity checks are unchanged.
    """
    if language not in {"zh", "en"}:
        raise ValueError("Unsupported source language")
    destination = Path(destination)
    if destination.exists():
        return read_json(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://{language}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {**params, "format": "json", "formatversion": 2})
    for attempt in range(3):
        time.sleep(3)
        with tempfile.TemporaryDirectory() as directory:
            body, headers = Path(directory)/"body", Path(directory)/"headers"
            command = [
                "curl", "--silent", "--show-error", "--location", "--connect-timeout", "20",
                "--max-time", "90", "--user-agent", "RAG-Chunk-Evolution/0.1 (research; small revision sample)",
                "--dump-header", str(headers), "--output", str(body), "--write-out", "%{http_code}",
            ]
            if resolve_ip:
                command.extend(["--noproxy", "*", "--resolve",
                                f"{language}.wikipedia.org:443:{resolve_ip}"])
            command.extend(["--url", url])
            result = subprocess.run(command, capture_output=True, text=True)
            status = result.stdout.strip()
            if result.returncode == 0 and status == "200":
                data = body.read_bytes()
                parsed = json.loads(data)
                if "error" in parsed:
                    raise ValueError(parsed["error"])
                with destination.open("xb") as f:
                    f.write(data)
                return parsed
            error = f"curl exit={result.returncode}, HTTP={status}: {result.stderr.strip()}"
            with destination.with_suffix(".curl-attempts.jsonl").open("a") as f:
                f.write(json.dumps({"attempt": attempt+1, "error": error})+"\n")
            header_text = headers.read_text() if headers.exists() else ""
            retry = re.findall(r"(?im)^retry-after:\s*(\d+)\s*$", header_text)
            delay = max(60, int(retry[-1])) if retry else (60 if status == "429" else 10)
            if attempt == 2:
                raise OSError(error)
            print(f"Source retry {attempt+1}: {destination.name}; waiting {delay}s", flush=True)
            time.sleep(delay)


def candidates(page, sample, plan):
    revisions = {r["revid"]: r for r in page["revisions"]}
    low, high = {"small": (0, .05), "medium": (.05, .2), "large": (.2, .5)}[
        sample["desired_byte_band"]]
    pool = []
    for r in revisions.values():
        old = revisions.get(r["parentid"])
        if not old or min(old["size"], r["size"]) < 3000 or max(old["size"], r["size"]) > 250000:
            continue
        fraction = abs(r["size"] - old["size"]) / (r["size"] + old["size"])
        if fraction == 0:
            continue
        pool.append({**sample, "wiki": sample["language"] + "wiki", "title": page["title"],
                     "requested_title": sample["title"], "topic": sample["topic_zh"],
                     "page_id": page["pageid"], "old_revision": old["revid"],
                     "new_revision": r["revid"], "comment": r.get("comment", ""),
                     "discovery_byte_fraction": fraction,
                     "revert_or_disruption_hint": flagged(r) or flagged(old),
                     "desired_band_found": low < fraction <= high})
    ranked = sorted(pool, key=lambda r: (
        r["revert_or_disruption_hint"], not r["desired_band_found"],
        abs(r["discovery_byte_fraction"] - (low+high)/2), -r["new_revision"],
    ))
    return ranked[:plan["candidates_per_article"]], pool


def prepare(root, plan_path, split, output):
    plan = read_json(plan_path)
    source_config = read_json(root / "configs/wikipedia_bilingual_001.json")
    tokenizer = root / source_config["tokenizer"]["path"]
    if digest(tokenizer.read_bytes()) != source_config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer identity mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer)))
    raw = root / plan["raw_directory"]
    raw.mkdir(parents=True, exist_ok=True)
    plan_copy = raw / "plan.json"
    if plan_copy.exists() and read_json(plan_copy) != plan:
        raise ValueError("Plan changed: acquire into a new raw directory")
    if not plan_copy.exists():
        write_json(plan_copy, plan)
    prior_ids = {(s["wiki"], s["page_id"]) for s in source_config["samples"]}
    previous_topics = {s["topic_group"] for s in source_config["samples"]}
    seen, cases, selected_ids, failures, selections = set(), [], [], [], []
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "comparison_sources_v1", "status": "running", "split": split,
                "plan_sha256": digest(plan_path.read_bytes()), "human_reviews_generated": 0,
                "method_results_used_for_selection": False,
                "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/comparison_sources.py", "scripts/revision_coverage_sources.py",
                    "scripts/simplewiki_pilot.py", "scripts/revision_coverage.py")}}
    try:
        for sample in [s for s in plan["samples"] if s["split"] == split]:
            language = sample["language"]
            folder = raw / language
            name = urllib.parse.quote(sample["title"].replace(" ", "_"), safe="")
            print(f"{split}: {language} {sample['title']}", flush=True)
            try:
                history = fetch(language, {"action": "query", "prop": "revisions",
                    "titles": sample["title"], "redirects": 1,
                    "rvprop": "ids|timestamp|comment|size|tags", "rvlimit": plan["history_limit"],
                    "rvstart": plan["before"]}, folder / f"{name}-history.json")
                page, = history["query"]["pages"]
                identity = (language + "wiki", page["pageid"])
                if identity in prior_ids or identity in seen or sample["topic_group"] in previous_topics:
                    raise ValueError("Duplicate or previously exposed document/topic")
                seen.add(identity)
                choices, pool = candidates(page, sample, plan)
                selection = {"sample": sample, "choices": choices, "pool": pool}
                select_path = folder / f"{page['pageid']}-selection.json"
                if select_path.exists() and read_json(select_path) != selection:
                    raise ValueError("Frozen candidate selection changed")
                if not select_path.exists():
                    write_json(select_path, selection)
                selections.append(selection)
                if not choices:
                    raise ValueError("No eligible adjacent candidates in bounded history")
                ids = sorted({rid for c in choices for rid in (c["old_revision"], c["new_revision"])})
                metadata = fetch(language, {"action": "query", "prop": "revisions",
                    "revids": "|".join(map(str, ids)), "rvprop": "ids|timestamp|comment|content|contentmodel",
                    "rvslots": "main"}, folder / f"{page['pageid']}-candidate-content.json")
                source_page, = metadata["query"]["pages"]
                if source_page["pageid"] != page["pageid"]:
                    raise ValueError("Candidate content belongs to another page")
                chosen = None
                for candidate in choices:
                    pair_path = folder / f"{candidate['old_revision']}-{candidate['new_revision']}-revisions.json"
                    pair = {**source_page, "revisions": [r for r in source_page["revisions"]
                            if r["revid"] in (candidate["old_revision"], candidate["new_revision"])]}
                    if not pair_path.exists():
                        write_json(pair_path, {"query": {"pages": [pair]}})
                    try:
                        case = load_pair(candidate, folder, meter, plan["min_source_tokens"], fetcher=fetch)
                        case |= edit_profile(case["old_text"], case["new_text"])
                        htmls = [read_json(folder / f"{rid}-parse.json")["parse"]["text"]
                                 for rid in (candidate["old_revision"], candidate["new_revision"])]
                        maths = [s.count('mw:Extension/math') for s in htmls]
                        case["source_scope_flags"] = {"math_nodes": maths,
                            "math_delta": maths[1] != maths[0], "html_is_fetch_time_rendering": True,
                            "body_excludes_tables_images_references": True}
                        reasons = [case["exclusion_reason"]] if case["exclusion_reason"] else []
                        if max(case["source_tokens"]) > plan["max_source_tokens"]:
                            reasons.append("over_20000_source_tokens")
                        if candidate["revert_or_disruption_hint"]:
                            reasons.append("revert_or_disruption_hint")
                        if maths[1] != maths[0]:
                            reasons.append("changed_math_representation")
                        case["exclusion_reasons"] = reasons
                        case["eligible_for_development"] = not reasons
                        case["selected_for_split"] = chosen is None and not reasons
                        case["human_source_review"] = "pending"
                        if case["selected_for_split"]:
                            chosen = case["id"]
                            selected_ids.append(chosen)
                        cases.append(case)
                        print(" ", case["id"], case["source_tokens"], case["size_band"],
                              "selected" if case["selected_for_split"] else reasons or "alternative", flush=True)
                    except Exception as exc:
                        failures.append({"sample": candidate, "error_type": type(exc).__name__, "error": str(exc)})
                        print(" ", type(exc).__name__, str(exc), flush=True)
            except Exception as exc:
                failures.append({"sample": sample, "error_type": type(exc).__name__, "error": str(exc)})
                print(" ", type(exc).__name__, str(exc), flush=True)
        write_json(output / "cases.json", cases)
        write_json(output / "selection.json", selections)
        write_json(output / "selected_ids.json", selected_ids)
        write_json(output / "failures.json", failures)
        manifest.update(status="success", selected_documents=len(selected_ids),
                        attempted_documents=len(selections), acquisition_failures=len(failures))
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["raw_sha256"] = {str(p.relative_to(root)): digest(p.read_bytes())
                                  for p in sorted(raw.rglob("*")) if p.is_file()}
        manifest["output_sha256"] = {p.name: digest(p.read_bytes())
                                     for p in sorted(output.glob("*.json")) if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("configs/comparison_preparation_001.json"))
    parser.add_argument("--split", choices=("calibration", "comparison"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(Path(__file__).resolve().parents[1], args.plan, args.split, args.output)
