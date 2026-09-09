"""Fetch a short, frozen source-only refill list from previously discovered histories."""

import argparse
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter
from comparison_sources import fetch
from dataset_pilot import digest, read_json, write_json
from revision_coverage import edit_profile
from revision_coverage_sources import load_pair
from tokenizers import Tokenizer


def run(plan_path):
    plan = read_json(plan_path)
    output, raw = Path(plan["output_directory"]), Path(plan["raw_directory"])
    output.mkdir(parents=True, exist_ok=False)
    (output / "cases").mkdir()
    raw.mkdir(parents=True, exist_ok=False)
    write_json(raw / "plan.json", plan)
    tokenizer = read_json(Path("configs/wikipedia_bilingual_001.json"))["tokenizer"]
    path = Path(tokenizer["path"])
    if digest(path.read_bytes()) != tokenizer["sha256"]:
        raise ValueError("Tokenizer identity mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(path)))
    prior = plan["prior_pair_attempts"]
    seen = {(c["old_revision"], c["new_revision"]) for c in prior}
    counts = Counter(c["page_id"] for c in prior)
    cases, selected, failures = [], [], []
    manifest = {"schema": "supplement_refill_v1", "status": "running", "plan_sha256": digest(plan_path.read_bytes()),
                "method_results_used_for_selection": False, "human_reviews_generated": 0,
                "code_sha256": {f"scripts/{s}.py": digest(Path(f"scripts/{s}.py").read_bytes()) for s in (
                    "supplement_refill", "comparison_sources", "revision_coverage_sources", "revision_coverage")}}
    write_json(output / "manifest.json", manifest)
    try:
        for candidate in plan["candidates"]:
            if len(selected) >= plan["target_documents"]:
                break
            identity = (candidate["old_revision"], candidate["new_revision"])
            if identity in seen or counts[candidate["page_id"]] >= 8 or len(seen) >= 100:
                raise ValueError("Frozen refill exceeds cumulative acquisition budget")
            seen.add(identity)
            counts[candidate["page_id"]] += 1
            try:
                case = load_pair(candidate, raw, meter, 1024, fetcher=fetch)
                case.update(edit_profile(case["old_text"], case["new_text"]))
                math_nodes = [read_json(raw / f"{rid}-parse.json")["parse"]["text"].count('mw:Extension/math')
                              for rid in identity]
                reasons = [case["exclusion_reason"]] if case["exclusion_reason"] else []
                if max(case["source_tokens"]) > 20000:
                    reasons.append("over_source_token_limit")
                if math_nodes[0] != math_nodes[1]:
                    reasons.append("changed_math_representation")
                if case["timestamps"][1] > plan["cutoff"]:
                    reasons.append("after_cutoff")
                case.update(exclusion_reasons=reasons, eligible_for_development=not reasons,
                            selected_provisional=not reasons, requested_band="recent_explanatory_refill",
                            human_source_review="pending", ai_source_review="pending",
                            source_scope_flags={"math_nodes": math_nodes, "html_is_fetch_time_rendering": True,
                                                "body_excludes_tables_images_references": True},
                            selection_disposition="excluded" if reasons else "provisional")
                cases.append(case)
                if not reasons:
                    selected.append(case["id"])
                write_json(output / "cases" / f"{case['id']}.json", case)
                print(case["id"], case["source_tokens"], case["size_band"], reasons or "PROVISIONAL", flush=True)
            except Exception as exc:
                failures.append({"candidate": candidate, "error": str(exc)})
                print("refill failed", candidate["title"], str(exc), flush=True)
        write_json(output / "cases.json", cases)
        write_json(output / "selected_ids.json", selected)
        write_json(output / "failures.json", failures)
        manifest.update(status="success", provisional_documents=len(selected), cumulative_distinct_pairs=len(seen))
    except BaseException as exc:
        manifest.update(status="failed", error=str(exc))
        raise
    finally:
        manifest["raw_sha256"] = {str(p): digest(p.read_bytes()) for p in raw.rglob("*.json")}
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes()) for p in output.rglob("*")
                                     if p.is_file() and p != output / "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    args = parser.parse_args()
    run(args.plan)
