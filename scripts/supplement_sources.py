"""Acquire a frozen, source-only Wikipedia supplement; never run chunkers or score questions."""

import argparse
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from chunking_pilot import TokenMeter
from comparison_sources import fetch
from dataset_pilot import digest, read_json, write_json
from revision_coverage import edit_profile
from revision_coverage_sources import flagged, load_pair
from tokenizers import Tokenizer

BANDS = {"small": (0, .05), "medium": (.05, .2), "large": (.2, .5), "extreme": (.5, 1)}


def source_flagged(revision, plan):
    text = revision.get("comment", "") + " " + " ".join(revision.get("tags", []))
    return flagged(revision) or bool(plan.get("revert_shorthand_filter") and re.search(
        r"\brv[v]?\b|\brvt\b|\brestor(?:e|ed|ing)\b|破坏|还原", text, re.I))


def history(sample, plan, raw, fetcher=fetch):
    pages = []
    for wi, window in enumerate(plan["history_windows"]):
        remaining, continuation, index = window["limit"], {}, 0
        while remaining > 0:
            params = {"action": "query", "prop": "revisions", "titles": sample["title"],
                      "redirects": 1, "rvprop": "ids|timestamp|comment|size|tags",
                      "rvdir": window["direction"], "rvlimit": min(500, remaining), **continuation}
            if window.get("start"):
                params["rvstart"] = window["start"]
            if window.get("end"):
                params["rvend"] = window["end"]
            name = f"history-{sample['article_order']:02d}-{wi}-{index}.json"
            destination = raw / name
            if plan.get("history_cache_directory"):
                cached = Path(plan["history_cache_directory"]) / sample["language"] / name
                if cached.exists():
                    expected = plan.get("_history_cache_sha256", {}).get(str(cached))
                    if expected is None or digest(cached.read_bytes()) != expected:
                        raise ValueError("Frozen history cache hash mismatch")
                    destination = cached
            response = fetcher(sample["language"], params, destination)
            page, = response["query"]["pages"]
            if "missing" in page or "revisions" not in page:
                raise ValueError("Missing page or revision history")
            pages.append(page)
            remaining -= len(page["revisions"])
            if not response.get("continue") or not page["revisions"]:
                break
            continuation = response["continue"]
            index += 1
    if len({p["pageid"] for p in pages}) != 1:
        raise ValueError("Page identity changed across history windows")
    page = pages[0]
    revisions = {r["revid"]: r for p in pages for r in p["revisions"]}
    return {**page, "revisions": list(revisions.values())}


def candidate_pool(sample, page, plan):
    revisions = {r["revid"]: r for r in page["revisions"]}
    children = {r["parentid"]: r for r in page["revisions"]}
    rows = []
    for new in revisions.values():
        old = revisions.get(new["parentid"])
        if old is None:
            continue
        reason = None
        if source_flagged(new, plan) or source_flagged(old, plan):
            reason = "revert_or_disruption_hint"
        elif min(old["size"], new["size"]) < plan["min_raw_bytes"]:
            reason = "raw_size_below_gate"
        elif max(old["size"], new["size"]) > plan["max_raw_bytes"]:
            reason = "raw_size_above_gate"
        child = children.get(new["revid"])
        if child and source_flagged(child, plan) and plan.get("exclude_followed_by_revert_within_seconds"):
            seconds = (datetime.fromisoformat(child["timestamp"]) - datetime.fromisoformat(new["timestamp"])).total_seconds()
            if 0 <= seconds <= plan["exclude_followed_by_revert_within_seconds"]:
                reason = "followed_by_revert_hint"
        fraction = abs(new["size"] - old["size"]) / max(1, new["size"] + old["size"])
        case_id = f"{sample['language']}wiki-{page['pageid']}-{old['revid']}-{new['revid']}"
        if case_id in plan.get("known_source_exclusions", {}):
            reason = plan["known_source_exclusions"][case_id]
        rows.append({**sample, "wiki": sample["language"] + "wiki", "page_id": page["pageid"],
                     "requested_title": sample["title"], "title": page["title"],
                     "old_revision": old["revid"], "new_revision": new["revid"],
                     "comment": new.get("comment", ""), "old_comment": old.get("comment", ""),
                     "tags": new.get("tags", []), "old_bytes": old["size"], "new_bytes": new["size"],
                     "following_revision_metadata": child,
                     "discovery_byte_fraction": fraction,
                     "revert_or_disruption_hint": reason == "revert_or_disruption_hint",
                     "metadata_exclusion": reason})
    return rows


def rank_candidates(pool, band):
    low, high = BANDS[band]
    return sorted((c for c in pool if c["metadata_exclusion"] is None), key=lambda c: (
        not low < c["discovery_byte_fraction"] <= high,
        abs(c["discovery_byte_fraction"] - (low + high) / 2),
        c["article_order"], -c["new_revision"]))


def acquire_language(language, root, plan, output):
    resolve_ip = plan.get("curl_resolve", {}).get(language)
    fetcher = ((lambda lang, params, destination: fetch(
        lang, params, destination, resolve_ip=resolve_ip)) if resolve_ip else fetch)
    raw = root / plan["raw_directory"] / language
    raw.mkdir(parents=True, exist_ok=True)
    folder = output / language
    folder.mkdir(exist_ok=False)
    (folder / "cases").mkdir()
    tokenizer = read_json(root / "configs/wikipedia_bilingual_001.json")["tokenizer"]
    tokenizer_path = root / tokenizer["path"]
    if digest(tokenizer_path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer identity mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer_path)))
    pool, failures, cases, selected, seen_documents = [], [], [], [], set()
    for sample in (s for s in plan["samples"] if s["language"] == language):
        print(f"history {language} {sample['title']}", flush=True)
        try:
            page = (history(sample, plan, raw, fetcher=fetcher)
                    if resolve_ip
                    else history(sample, plan, raw))
            did = f"{language}wiki-{page['pageid']}"
            if did in plan["excluded_document_ids"] or did in seen_documents:
                raise ValueError("Previously exposed or duplicate document")
            if sample["topic_group"] in plan["excluded_topic_groups"]:
                raise ValueError("Previously exposed topic")
            seen_documents.add(did)
            pool.extend(candidate_pool(sample, page, plan))
        except Exception as exc:
            failures.append({"stage": "history", "sample": sample, "error": str(exc)})
            print(f"history failed {language} {sample['title']}: {exc}", flush=True)
        write_json(folder / "discovery_progress.json", {"pool_size": len(pool), "failures": failures})
    write_json(folder / "candidate_pool.json", pool)
    prior = plan.get("prior_pair_attempts", {}).get(language, [])
    budget_seen = {(c["old_revision"], c["new_revision"]) for c in prior}
    counts, attempts, tried, chosen_docs = Counter(), Counter(c["page_id"] for c in prior), set(), set()
    seeds = []
    for path in plan.get("seed_case_files", []):
        source = read_json(root / path)
        if source["language"] != language:
            continue
        matching = [c for c in pool if c["old_revision"] == source["old_revision"]
                    and c["new_revision"] == source["new_revision"] and not c["metadata_exclusion"]]
        seeds.extend(matching)
    stages = [("seed", seeds)] + [(b, rank_candidates(pool, b)) for b in plan["band_order"]]
    if plan.get("fill_total_after_band_search"):
        stages.append(("fill_total", rank_candidates(pool, "medium")))
    for requested_band, candidates in stages:
        stage_new_attempts = 0
        language_target = plan.get("target_per_language_map", {}).get(
            language, plan.get("target_per_language", 12)
        )
        band_targets = plan.get("target_per_language_band_map", {}).get(language, {})
        for candidate in candidates:
            band_target = band_targets.get(requested_band, plan["target_per_language_band"])
            if (len(selected) >= language_target
                    or requested_band in BANDS and counts[requested_band] >= band_target):
                break
            pageid = candidate["page_id"]
            identity = (candidate["old_revision"], candidate["new_revision"])
            if pageid in chosen_docs:
                continue
            if identity in tried:
                # A case already fetched for a full band can fill a remaining document slot.
                alternative = next((c for c in cases if (c["old_revision"], c["new_revision"]) == identity
                                    and c["selection_disposition"] == "quota_alternative"), None)
                if requested_band == "fill_total" and alternative is not None:
                    alternative.update(selected_provisional=True, selection_disposition="provisional",
                                       promoted_from_quota_alternative=True)
                    selected.append(alternative["id"])
                    chosen_docs.add(pageid)
                    counts[alternative["size_band"]] += 1
                    write_json(folder / "cases" / (alternative["id"] + ".json"), alternative)
                continue
            if identity not in budget_seen and (attempts[pageid] >= plan["max_pairs_per_article"]
                                                or len(budget_seen) >= plan["max_pairs_per_language"]):
                continue
            if (identity not in budget_seen and requested_band in BANDS
                    and stage_new_attempts >= plan.get("max_new_pairs_per_requested_band", 100)):
                break
            tried.add(identity)
            if identity not in budget_seen:
                attempts[pageid] += 1
                budget_seen.add(identity)
                stage_new_attempts += 1
            try:
                case = load_pair(candidate, raw, meter, plan["min_source_tokens"], fetcher=fetcher)
                case.update(edit_profile(case["old_text"], case["new_text"]))
                reasons = [case["exclusion_reason"]] if case["exclusion_reason"] else []
                if max(case["source_tokens"]) > plan["max_source_tokens"]:
                    reasons.append("over_source_token_limit")
                math_counts = [read_json(raw / f"{rid}-parse.json")["parse"]["text"].count('mw:Extension/math')
                               for rid in identity]
                if math_counts[0] != math_counts[1]:
                    reasons.append("changed_math_representation")
                band = case["size_band"]
                target_for_band = band_targets.get(band, plan["target_per_language_band"])
                take = not reasons and band in BANDS and (
                    counts[band] < target_for_band or requested_band in {"seed", "fill_total"})
                case.update(exclusion_reasons=reasons, eligible_for_development=not reasons,
                            selected_provisional=take, requested_band=requested_band,
                            human_source_review="pending", ai_source_review="pending",
                            source_scope_flags={"math_nodes": math_counts, "html_is_fetch_time_rendering": True,
                                                "body_excludes_tables_images_references": True},
                            selection_disposition="provisional" if take else "excluded" if reasons else "quota_alternative")
                if take:
                    counts[band] += 1
                    chosen_docs.add(pageid)
                    selected.append(case["id"])
                cases.append(case)
                write_json(folder / "cases" / (case["id"] + ".json"), case)
                print(f"pair {language} {case['title']} {case['size_band']} {case['source_tokens']} "
                      f"{'PROVISIONAL' if take else reasons or 'quota_alternative'}; coverage={dict(counts)}", flush=True)
            except Exception as exc:
                failures.append({"stage": "pair", "candidate": candidate, "error": str(exc)})
                print(f"pair failed {language} {candidate['title']}: {exc}", flush=True)
            write_json(folder / "acquisition_progress.json", {"counts": dict(counts), "attempted_pairs": len(tried),
                       "budget_distinct_pairs_including_prior": len(budget_seen), "selected_ids": selected, "failures": failures})
    write_json(folder / "failures.json", failures)
    write_json(folder / "selected_ids.json", selected)
    write_json(folder / "acquisition_progress.json", {"counts": dict(counts), "attempted_pairs": len(tried),
               "budget_distinct_pairs_including_prior": len(budget_seen), "selected_ids": selected, "failures": failures})
    return cases, selected, failures


def run(root, plan_path):
    plan = read_json(plan_path)
    if plan.get("history_cache_source_run"):
        cache_run = root / plan["history_cache_source_run"]
        cache_manifest = read_json(cache_run / "manifest.json")
        if cache_manifest.get("status") != "success":
            raise ValueError("History cache source run incomplete")
        expected = plan.get("history_cache_source_manifest_sha256")
        if expected != digest((cache_run / "manifest.json").read_bytes()):
            raise ValueError("History cache source manifest mismatch")
        plan["_history_cache_sha256"] = cache_manifest["raw_sha256"]
    raw, output = root / plan["raw_directory"], root / plan["output_directory"]
    raw.mkdir(parents=True, exist_ok=True)
    if (raw / "plan.json").exists() and read_json(raw / "plan.json") != plan:
        raise ValueError("Frozen acquisition plan changed")
    if not (raw / "plan.json").exists():
        write_json(raw / "plan.json", plan)
    output.mkdir(parents=True, exist_ok=False)
    (output / "protocol_snapshot.md").write_bytes((root / "docs/research_protocol.md").read_bytes())
    manifest = {"schema": "supplement_sources_v1", "status": "running", "plan_sha256": digest(plan_path.read_bytes()),
                "method_results_used_for_selection": False, "human_reviews_generated": 0,
                "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/supplement_sources.py", "scripts/comparison_sources.py", "scripts/revision_coverage_sources.py",
                    "scripts/revision_coverage.py", "scripts/simplewiki_pilot.py")}}
    write_json(output / "manifest.json", manifest)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda lang: acquire_language(lang, root, plan, output), ("zh", "en")))
        cases = [c for result in results for c in result[0]]
        ids = [i for result in results for i in result[1]]
        failures = [f for result in results for f in result[2]]
        write_json(output / "cases.json", cases)
        write_json(output / "selected_ids.json", ids)
        write_json(output / "failures.json", failures)
        manifest.update(status="success", provisional_documents=len(ids), attempted_pairs=len(cases), failures=len(failures))
    except BaseException as exc:
        manifest.update(status="failed", error=str(exc))
        raise
    finally:
        manifest["raw_sha256"] = {str(p.relative_to(root)): digest(p.read_bytes()) for p in sorted(raw.rglob("*.json"))}
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                     for p in sorted(output.rglob("*")) if p.is_file() and p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("configs/revision_supplement_acquisition_001.json"))
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], args.plan)
