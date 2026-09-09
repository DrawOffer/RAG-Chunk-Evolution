"""Run separated natural/controlled/no-op coverage diagnostics; never label human reviews."""

import argparse
import copy
import difflib
import re
from collections import Counter
from pathlib import Path

from chunking_pilot import TokenMeter, chunk_text, compare_payloads, git_state
from dataset_pilot import digest, read_json, write_json
from simplewiki_pilot import change_groups
from steadlith_adapter import chunk_projected
from tokenizers import Tokenizer

ATOM = re.compile(r"[\u3400-\u9fff\U00020000-\U0003134f]|[^\W\u3400-\u9fff\U00020000-\U0003134f]+|[^\w\s]")


def edit_profile(old, new):
    a, b = ATOM.findall(old), ATOM.findall(new)
    operations = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    matched = sum(j - i for tag, i, j, _, _ in operations if tag == "equal")
    removed, added = len(a) - matched, len(b) - matched
    fraction = (removed + added) / (len(a) + len(b)) if a or b else None
    band = "undefined" if fraction is None else ("zero" if fraction == 0 else next(
        name for limit, name in ((.05, "small"), (.2, "medium"), (.5, "large"), (1, "extreme"))
        if fraction <= limit
    ))
    kinds = {tag for tag, *_ in operations if tag != "equal"}
    kind = "insert" if kinds == {"insert"} else (
        "delete" if kinds == {"delete"} else "mixed" if kinds else "format_only"
    )
    return {"atom_edit_fraction": fraction, "size_band": band,
            "old_atoms": len(a), "new_atoms": len(b), "removed_atoms": removed,
            "added_atoms": added, "display_type": kind,
            "is_formal_ER": False}


def synthetic(length, language):
    # Deliberately artificial, numbered and reproducible. Not a factual answer or
    # a paraphrase; common vocabulary may still match the old text in the proxy.
    parts, count, i = [], 0, 0
    while count < length:
        text = (f"【测试新增{i:05d}】这是一段用于检查切分变化的人工文字，不表示百科事实。\n\n"
                if language == "zh" else
                f"[Synthetic edit {i:05d}] This invented test sentence checks chunk changes; "
                "it makes no claim about the article.\n\n")
        parts.append(text)
        count += len(text)
        i += 1
    return "".join(parts)[:length]


def controlled_cases(base, plan):
    text = base["old_text"]
    n = len(text)
    common = {k: base[k] for k in ("document_id", "language", "title", "topic", "topic_group")}
    common |= {"cohort": "controlled", "review_status": "synthetic_not_human_reviewed",
               "old_text": text, "source_urls": [base["source_urls"][0]],
               "parent_case_id": base["id"], "eligibility": "included"}
    for fraction in plan["fractions"]:
        length = max(1, round(n * fraction))
        payload = synthetic(length, base["language"])
        for position in plan["positions"]:
            start = {"head": 0, "middle": (n-length)//2, "tail": n-length}[position]
            end, block = start + length, text[start:start + length]
            insert_at = {"head": 0, "middle": n//2, "tail": n}[position]
            remaining = text[:start] + text[end:]
            for operation in plan["operations"]:
                if operation == "insert":
                    new = text[:insert_at] + payload + text[insert_at:]
                    edits = [{"old_start": insert_at, "old_end": insert_at, "insert": payload}]
                elif operation in {"delete", "replace"}:
                    replacement = "" if operation == "delete" else payload
                    new = text[:start] + replacement + text[end:]
                    edits = [{"old_start": start, "old_end": end, "insert": replacement}]
                elif operation == "move":
                    new = block + remaining if position == "tail" else remaining + block
                    edits = [{"move_start": start, "move_end": end,
                              "destination": "head" if position == "tail" else "tail"}]
                elif operation == "duplicate":
                    new = text + block
                    edits = [{"copy_start": start, "copy_end": end, "destination": "tail"}]
                else:
                    raise ValueError("Unsupported controlled operation")
                yield {**common, "id": f"{base['document_id']}-{operation}-{fraction}-{position}",
                       "new_text": new, "operation": operation, "position": position,
                       "requested_fraction": fraction, "edited_block_characters": length,
                       "known_edits": edits}
    for extra in plan["extras"]:
        if extra == "no_op":
            new = text
        elif extra == "multi_location":
            payload = synthetic(max(1, round(n * .01)), base["language"])
            new = payload + text[:n//2] + payload + text[n//2:] + payload
        elif extra == "format_only":
            new = re.sub(r"\s+", " ", text).strip()
        elif extra == "full_replace":
            new = synthetic(n, base["language"])
        elif extra == "empty_new":
            new = ""
        else:
            raise ValueError("Unsupported controlled extra")
        yield {**common, "id": f"{base['document_id']}-{extra}", "new_text": new,
               "operation": extra, "position": "multiple" if extra == "multi_location" else "all",
               "cohort": "no_op" if extra == "no_op" else "controlled"}


def display_groups(case, context=100):
    """Display known program operations directly; natural changes remain inferred.

    Synthetic operation coordinates stay in the harness and are never passed to
    a chunker. This also avoids expensive word/whitespace diff on long test edits.
    """
    old, new = case["old_text"], case["new_text"]
    operation = case.get("operation")
    if old == new:
        return []
    if case["cohort"] == "natural" or operation == "format_only":
        return change_groups(old, new, context=context, cjk=case["language"] == "zh")
    edits = []
    if operation in {"insert", "delete", "replace"}:
        edit, = case["known_edits"]
        a, b = edit["old_start"], edit["old_end"]
        edits = [(a, b, a, a + len(edit["insert"]))]
    elif operation == "duplicate":
        edits = [(len(old), len(old), len(old), len(new))]
    elif operation == "move":
        edit, = case["known_edits"]
        a, b = edit["move_start"], edit["move_end"]
        length = b - a
        edits = ([(0, 0, 0, length), (a, b, len(new), len(new))]
                 if edit["destination"] == "head" else
                 [(a, b, a, a), (len(old), len(old), len(old)-length, len(new))])
    elif operation == "multi_location":
        length = (len(new) - len(old)) // 3
        edits = [(at, at, at + i*length, at + (i+1)*length)
                 for i, at in enumerate((0, len(old)//2, len(old)))]
    elif operation in {"full_replace", "empty_new"}:
        edits = [(0, len(old), 0, len(new))]
    else:
        raise ValueError("Unknown controlled display operation")
    groups = []
    for a, b, c, d in edits:
        change = {"old_start": a, "old_end": b, "new_start": c, "new_end": d,
                  "kind": "insert" if a == b else "delete" if c == d else "replace"}
        start_a, end_a = max(0, a-context), min(len(old), b+context)
        start_b, end_b = max(0, c-context), min(len(new), d+context)
        if groups and start_a <= groups[-1]["old_end"] and start_b <= groups[-1]["new_end"]:
            groups[-1]["old_end"] = max(groups[-1]["old_end"], end_a)
            groups[-1]["new_end"] = max(groups[-1]["new_end"], end_b)
            groups[-1]["changes"].append(change)
        else:
            groups.append({"old_start": start_a, "old_end": end_a,
                           "new_start": start_b, "new_end": end_b, "changes": [change]})
    return groups


def verify_run(folder):
    manifest = read_json(folder / "manifest.json")
    if manifest["status"] != "success":
        raise ValueError("Source run incomplete")
    for name, expected in manifest["output_sha256"].items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder.resolve()) or digest(path.read_bytes()) != expected:
            raise ValueError("Source run hash mismatch")
    return manifest


def run(root, plan_path, sources, output):
    plan = read_json(plan_path)
    source_manifest = verify_run(sources)
    if source_manifest["plan_sha256"] != digest(plan_path.read_bytes()):
        raise ValueError("Source selection and method plan do not match")
    config = read_json(root / plan["source_config"])
    tokenizer = root / config["tokenizer"]["path"]
    if digest(tokenizer.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tokenizer)))
    originals = read_json(sources / "cases.json")
    natural = [c for c in originals if c["eligibility"] == "included"]
    bases = [c for c in natural if c.get("original_small_pair")]
    if len(bases) != len(config["samples"]):
        raise ValueError("All six original frozen development sources must be available")
    cases = natural + [c for base in bases for c in controlled_cases(base, plan["controlled"])]
    output.mkdir(parents=True, exist_ok=False)
    (output / "cases").mkdir()
    frozen_config = {"plan": plan, "source_manifest_sha256": digest((sources / "manifest.json").read_bytes()),
                     "tokenizer": config["tokenizer"], "git": git_state(root)}
    write_json(output / "frozen_config.json", frozen_config)
    protocol = (root / "docs/research_protocol.md").read_text()
    if not protocol.startswith("# 实验协议 v0.6\n"):
        raise ValueError("Unexpected coverage protocol version")
    (output / "protocol_snapshot.md").write_text(protocol)
    (output / "metric_snapshot.md").write_bytes((root / "docs/metric_definitions.md").read_bytes())
    manifest = {"schema": "revision_coverage_run_v1", "status": "running",
                "protocol_version": "v0.6", "metric_version": "v0.2",
                "plan_sha256": digest(plan_path.read_bytes()), "human_reviews_generated": 0,
                "model_calls": 0, "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/revision_coverage.py", "scripts/steadlith_adapter.py",
                    "scripts/chunking_pilot.py", "scripts/simplewiki_pilot.py")},
                "upstream_manifest_sha256": digest((root / "manifests/steadlith_runtime_001.json").read_bytes())}
    old_cache, summaries = {}, []
    try:
        for index, case in enumerate(cases):
            old, new = case["old_text"], case["new_text"]
            profile = edit_profile(old, new)
            groups = display_groups(case)
            rows = []
            for method, settings in plan["methods"].items():
                def split(text):
                    return (chunk_projected(text, meter, settings, root) if method == "steadlith_projected"
                            else chunk_text(text, meter, method, settings["target"]))
                stage = "old_version"
                try:
                    key = (method, digest(old))
                    if key not in old_cache:
                        try:
                            old_cache[key] = split(old)
                        except Exception as exc:
                            old_cache[key] = exc
                    cached = old_cache[key]
                    if isinstance(cached, Exception):
                        raise ValueError(f"old_version: {type(cached).__name__}: {cached}")
                    old_chunks = copy.deepcopy(cached)
                    stage = "new_version"
                    new_chunks = split(new)
                    metrics = compare_payloads(old_chunks, new_chunks)
                    rows.append({"method": method, "status": "success", **metrics,
                                 "recompute_input_fraction": (1 - metrics["saved_input_fraction"]
                                    if metrics["saved_input_fraction"] is not None else None),
                                 "new_chunk_details": [{k: v for k, v in c.items() if k != "payload"}
                                                       for c in new_chunks]})
                except Exception as exc:
                    rows.append({"method": method, "status": "failed",
                                 "error_type": type(exc).__name__, "error": str(exc),
                                 "failure_stage": stage})
            detail = {**case, **profile, "change_groups": groups, "results": rows,
                      "display_provenance": ("inferred_unreviewed" if case["cohort"] == "natural"
                                             else "known_program_edit"),
                      "source_sha256": [digest(old), digest(new)],
                      "source_tokens": [meter.count(old), meter.count(new)]}
            write_json(output / "cases" / f"{case['id']}.json", detail)
            summary = {k: v for k, v in detail.items() if k not in (
                "old_text", "new_text", "change_groups", "known_edits", "assets_sha256", "results")}
            summary["change_group_count"] = len(groups)
            summary["results"] = [{k: v for k, v in r.items() if k != "new_chunk_details"} for r in rows]
            summaries.append(summary)
            if index % 30 == 0:
                print(f"{index + 1}/{len(cases)} {case['id']}", flush=True)
        excluded = [{k: v for k, v in c.items() if k not in ("old_text", "new_text", "assets_sha256")}
                    for c in originals if c["eligibility"] != "included"]
        coverage = {"schema": "revision_coverage_results_v1", "cohort": "development_coverage_only",
                    "cases": summaries, "excluded": excluded,
                    "acquisition_failures": read_json(sources / "failures.json"),
                    "independent_documents": len({c["document_id"] for c in cases}),
                    "counts_by_cohort": dict(Counter(c["cohort"] for c in cases)),
                    "configuration": plan, "formal_ER_UAF": "NA: natural alignment unaudited; Chinese token offsets unresolved",
                    "retrieval": "not_run", "human_reviews_generated": 0}
        write_json(output / "coverage.json", coverage)
        manifest["status"] = "success"
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                     for p in sorted(output.rglob("*")) if p.is_file() and p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("configs/revision_coverage_001.json"))
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], args.plan, args.sources, args.output)
