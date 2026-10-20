"""Reviewer-requested sensitivity runs on the frozen paper articles (plans: review_sensitivity_001 for the
cost grid; review_sensitivity_002 for the overlap retrieval conditions).

grid       cost-only length grid and fixed-size overlap on all 143 paper articles; no model calls
prepare    chunk folders for the preregistered retrieval conditions, in the comparison-run format
retrieve   frozen BGE-M3 retrieval on those folders (Apple MPS; run on the original machine)
summarize  per-condition recompute and recall tables from prepared chunks and retrieval results

Frozen texts, questions and labels are read from hash-checked runs and never modified; every
output goes to a new folder and failures stay NA.
"""
import argparse
import bisect
import itertools
import shutil
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chunking_pilot import TokenMeter, compare_payloads, fixed_spans  # noqa: E402
from dataset_pilot import digest, read_json, write_json  # noqa: E402
from paper_summary import bootstrap_interval  # noqa: E402
from revision_coverage import verify_run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("fixed", "recursive", "steadlith_projected")
OVERLAP = "fixed_overlap"
CODE = ("scripts/review_sensitivity.py", "scripts/basic_length_sensitivity.py", "scripts/chunking_pilot.py",
        "scripts/length_calibration.py", "scripts/steadlith_adapter.py", "scripts/dense_retrieval.py",
        "scripts/paper_summary.py")


# ------------------------------------------------------------------ overlapping fixed-size windows
def fixed_overlap_spans(text, meter, target, overlap):
    """Greedy windows of <= target tokens; each next window re-starts <= overlap tokens back."""
    if not 0 <= overlap < target:
        raise ValueError("Overlap must be smaller than the target")
    spans, start = [], 0
    while start < len(text):
        end = start + fixed_spans(text[start:], meter, target)[0][1]
        spans.append((start, end))
        if end == len(text):
            break
        if overlap == 0:
            start = end
            continue
        window = text[start:end]
        encoded = meter.encode(window)
        boundaries, covered = [], 0
        for index, (a, b) in enumerate(encoded.offsets):
            if index and a >= covered and a > 0:
                boundaries.append(a)
            covered = max(covered, b)

        def fits(i):
            return meter.count(window[boundaries[i]:]) <= overlap
        # Earliest token boundary whose shared suffix fits: the largest allowed overlap.
        i = bisect.bisect_left(boundaries, encoded.offsets[max(1, len(encoded.ids) - overlap)][0])
        if i < len(boundaries) and fits(i):
            while i > 0 and fits(i - 1):
                i -= 1
        else:
            while i < len(boundaries) and not fits(i):
                i += 1
        start = start + boundaries[i] if i < len(boundaries) else end
    return spans


def overlap_chunks(text, meter, target, overlap):
    chunks = []
    for index, (start, end) in enumerate(fixed_overlap_spans(text, meter, target, overlap)):
        payload = text[start:end]
        chunks.append({"index": index, "source_spans": [[start, end]], "core_spans": [[start, end]],
                       "role": "source", "payload": payload, "payload_sha256": digest(payload),
                       "content_tokens": meter.count(payload),
                       "input_tokens_with_special": meter.count(payload, special=True)})
    validate_overlap_chunks(text, chunks, meter, target, overlap)
    return chunks


def validate_overlap_chunks(text, chunks, meter, target, overlap):
    previous_end = 0
    for i, chunk in enumerate(chunks):
        ((start, end),) = chunk["source_spans"]
        if chunk["index"] != i or not start < end <= len(text) or chunk["payload"] != text[start:end]:
            raise ValueError("Overlapping chunk is not an exact ordered source slice")
        if (i == 0 and start != 0) or (i and not chunks[i - 1]["source_spans"][0][0] < start <= previous_end):
            raise ValueError("Overlapping windows leave a gap or do not advance")
        if i and meter.count(text[start:previous_end]) > overlap:
            raise ValueError("Shared text exceeds the overlap budget")
        if chunk["content_tokens"] > target or chunk["payload_sha256"] != digest(chunk["payload"]):
            raise ValueError("Overlapping chunk exceeds target or hash mismatch")
        previous_end = end
    if previous_end != len(text):
        raise ValueError("Overlapping windows do not cover the text")


def split(case_text, meter, method, setting, root=ROOT):
    """setting: int target for the frozen methods or {'target', 'overlap_tokens'} for overlap."""
    from length_calibration import settings_for, split_text

    if isinstance(setting, dict):
        return overlap_chunks(case_text, meter, setting["target"], setting["overlap_tokens"])
    return split_text(case_text, meter, method, settings_for(method, setting), root)


def measure_overlap(case, setting, meter):
    row = {"document_id": case["document_id"], "case_id": case["case_id"], "language": case["language"],
           "cohort": case["cohort"], "method": OVERLAP, "target": setting["target"],
           "overlap_tokens": setting["overlap_tokens"], "source_sha256": case["source_sha256"]}
    try:
        chunks = [split(case[f"{side}_text"], meter, "fixed", setting) for side in ("old", "new")]
        replay = split(case["old_text"], meter, "fixed", setting)
        if replay != chunks[0] or compare_payloads(chunks[0], replay)["miss_input_tokens_estimated"] != 0:
            raise ValueError("No-edit control failed")
        cost = compare_payloads(*chunks)
        row.update(status="success", workload=cost, no_op_miss_tokens=0,
                   recompute_fraction=cost["miss_input_tokens_estimated"] / cost["full_new_input_tokens_estimated"],
                   chunk_lengths={side: [c["content_tokens"] for c in group]
                                  for side, group in zip(("old", "new"), chunks)})
    except Exception as exc:
        row.update(status="failed", error=f"{type(exc).__name__}: {exc}", no_op_miss_tokens=None)
    return row


# ------------------------------------------------------------------ frozen inputs
def load_plan(plan_path):
    plan = read_json(plan_path)
    manifest_path = ROOT / plan["paper_summary"]["manifest"]
    if digest(manifest_path.read_bytes()) != plan["paper_summary"]["manifest_sha256"]:
        raise ValueError("paper_summary_002 manifest changed")
    summary = ROOT / "reports/paper_summary_002.json"
    if digest(summary.read_bytes()) != plan["paper_summary"]["summary_sha256"]:
        raise ValueError("Frozen paper summary changed")
    return plan, read_json(summary)


def load_meter(plan):
    from tokenizers import Tokenizer

    config = read_json(ROOT / plan["tokenizer_config"])["tokenizer"]
    path = ROOT / config["path"]
    if digest(path.read_bytes()) != config["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    return TokenMeter(Tokenizer.from_file(str(path)))


def frozen_batch(batch):
    folder = ROOT / batch["chunking"]
    if digest((folder / "manifest.json").read_bytes()) != batch["chunking_manifest_sha256"]:
        raise ValueError(f"Frozen chunk run changed: {folder}")
    verify_run(folder)
    cases = read_json(folder / "cases.json")
    for case in cases:
        if [digest(case[f"{s}_text"]) for s in ("old", "new")] != case["source_sha256"]:
            raise ValueError("Canonical source hash mismatch")
    return folder, cases


def paper_cases(plan, summary):
    roles = {r["document_id"]: r["role"] for r in summary["per_document"]}
    out = []
    for batch in plan["batches"]:
        _, cases = frozen_batch(batch)
        for case in cases:
            if roles.get(case["document_id"]) == batch["role"]:
                out.append({**case, "case_id": case["id"], "cohort": batch["role"], "batch": batch["name"]})
    if sorted(c["document_id"] for c in out) != sorted(roles):
        raise ValueError("Frozen runs do not cover exactly the paper articles")
    return out


# ------------------------------------------------------------------ grid
def gate_analysis(rows, group, plan):
    """Stricter length gates and per-triple paired intervals on the group's constant pool."""
    seed = plan["sensitivity"]["bootstrap_seed"]
    common = group["sweep_common_document_ids"]
    lookup = {(r["document_id"], r["method"], r["target"]): r["recompute_fraction"] for r in rows
              if r["status"] == "success" and r["method"] in METHODS}
    gates = []
    for gate in (plan["sensitivity"]["length_ratio_gate"], *plan["sensitivity"]["stricter_gates"]):
        chosen = [t for t in group["all_triples"] if max(t["old_length_ratio"], t["new_length_ratio"]) <= gate]
        triples = []
        for t in chosen:
            targets = t["targets"]
            paired = {}
            for name, a, b in (("CDC minus fixed", "steadlith_projected", "fixed"),
                               ("recursive minus fixed", "recursive", "fixed"),
                               ("CDC minus recursive", "steadlith_projected", "recursive")):
                values = [lookup[d, a, targets[a]] - lookup[d, b, targets[b]] for d in common]
                out = bootstrap_interval(values, seed)
                paired[name] = {"mean": out["mean"], "ci95": out["ci95"]}
            triples.append({"targets": targets, "old_length_ratio": t["old_length_ratio"],
                            "new_length_ratio": t["new_length_ratio"],
                            "mean_recompute_fraction": t["mean_recompute_fraction"], "paired": paired})
        rec = [t["mean_recompute_fraction"] for t in chosen]

        def span(key):
            values = [t["paired"][key]["mean"] for t in triples]
            return [min(values), max(values)] if values else None
        gates.append({"gate": gate, "conditions": len(chosen), "triples": triples,
                      "fixed_highest": sum(max(r, key=r.get) == "fixed" for r in rec),
                      "fixed_above_recursive": sum(r["fixed"] > r["recursive"] for r in rec),
                      "fixed_above_cdc": sum(r["fixed"] > r["steadlith_projected"] for r in rec),
                      "cdc_minus_fixed_range": span("CDC minus fixed"),
                      "recursive_minus_fixed_range": span("recursive minus fixed"),
                      "cdc_minus_recursive_range": span("CDC minus recursive"),
                      "fixed_contrasts_with_ci_below_zero": sum(
                          t["paired"][k]["ci95"] is not None and t["paired"][k]["ci95"][1] < 0
                          for t in triples for k in ("CDC minus fixed", "recursive minus fixed")),
                      "fixed_contrasts": 2 * len(triples)})
    per = {(s["method"], s["target"]): s["mean_recompute_fraction"] for s in group["per_setting"]}
    ranges = {m: [min(per[m, t] for t in plan["sensitivity"]["targets"]),
                  max(per[m, t] for t in plan["sensitivity"]["targets"])] for m in METHODS} if common else None
    return {"gates": gates, "recompute_range_over_targets": ranges,
            "fixed_minimum_above_maximum": {m: ranges["fixed"][0] > ranges[m][1]
                                            for m in ("recursive", "steadlith_projected")} if ranges else None}


def overlap_analysis(rows, plan, cases):
    seed = plan["sensitivity"]["bootstrap_seed"]
    frozen = plan["frozen_settings"]
    lookup = {(r["document_id"], r["method"], r["target"]): r for r in rows}
    out = []
    for role, language in sorted({(c["cohort"], c["language"]) for c in cases}):
        docs = sorted(c["document_id"] for c in cases if (c["cohort"], c["language"]) == (role, language))
        ov = {d: lookup[d, OVERLAP, plan["overlap"]["target"]] for d in docs}
        base = {m: {d: lookup[d, m, frozen[m]] for d in docs} for m in METHODS}
        ok = [d for d in docs if ov[d]["status"] == "success" and base["fixed"][d]["status"] == "success"]
        common = [d for d in ok if all(base[m][d]["status"] == "success" for m in METHODS)]

        def mean(values):
            return statistics.mean(values) if values else None
        item = {"cohort": role, "language": language, "documents": len(docs), "overlap_successes": len(ok),
                "overlap_failures": sorted(set(docs) - {d for d in docs if ov[d]["status"] == "success"}),
                "mean_recompute": {"fixed_overlap": mean([ov[d]["recompute_fraction"] for d in ok]),
                                   "fixed": mean([base["fixed"][d]["recompute_fraction"] for d in ok])},
                "full_new_input_ratio_overlap_vs_fixed": sum(
                    ov[d]["workload"]["full_new_input_tokens_estimated"] for d in ok) / sum(
                    base["fixed"][d]["workload"]["full_new_input_tokens_estimated"] for d in ok) if ok else None,
                "miss_input_ratio_overlap_vs_fixed": sum(
                    ov[d]["workload"]["miss_input_tokens_estimated"] for d in ok) / sum(
                    base["fixed"][d]["workload"]["miss_input_tokens_estimated"] for d in ok) if ok else None,
                "paired": {"overlap minus fixed": bootstrap_interval(
                    [ov[d]["recompute_fraction"] - base["fixed"][d]["recompute_fraction"] for d in ok], seed)},
                "common_success_documents": len(common)}
        for method in ("recursive", "steadlith_projected"):
            item["paired"][f"{method} minus overlap"] = bootstrap_interval(
                [base[method][d]["recompute_fraction"] - ov[d]["recompute_fraction"] for d in common], seed)
        out.append(item)
    return out


def frozen_reproduction(rows, summary, plan):
    frozen = plan["frozen_settings"]
    lookup = {(r["document_id"], r["method"]): r for r in rows
              if r["method"] in METHODS and r["target"] == frozen[r["method"]]}
    mismatches = []
    for paper in summary["per_document"]:
        row = lookup[paper["document_id"], paper["method"]]
        same_status = (row["status"] == "success") == (paper["status"] == "success")
        same_value = paper["recompute_fraction"] is None or (
            row["status"] == "success" and abs(row["recompute_fraction"] - paper["recompute_fraction"]) <= 1e-12)
        if not (same_status and same_value):
            mismatches.append({"document_id": paper["document_id"], "method": paper["method"],
                               "paper": paper["recompute_fraction"], "grid": row.get("recompute_fraction")})
    return {"checked": len(summary["per_document"]), "mismatches": mismatches}


def run_grid(plan_path, output):
    from basic_length_sensitivity import comparison_summary, measure

    plan, summary = load_plan(plan_path)
    meter = load_meter(plan)
    cases = paper_cases(plan, summary)
    output.mkdir(parents=True, exist_ok=False)
    record = {"schema": "review_sensitivity_grid_v1", "status": "running", "plan_sha256": digest(plan_path.read_bytes()),
              "code_sha256": {p: digest((ROOT / p).read_bytes()) for p in CODE}, "model_called": False,
              "human_gold": False, "labels_read": False, "final_held_out_used": False}
    try:
        rows = []
        (output / "rows").mkdir()
        for case in cases:
            for method, target in itertools.product(METHODS, plan["sensitivity"]["targets"]):
                row = measure(case, method, target, root=ROOT, meter=meter)
                rows.append(row)
                write_json(output / "rows" / f"{case['document_id']}--{method}--{target}.json", row)
            row = measure_overlap(case, plan["overlap"], meter)
            rows.append(row)
            write_json(output / "rows" / f"{case['document_id']}--{OVERLAP}--{plan['overlap']['target']}.json", row)
            print(case["document_id"], "done", flush=True)
        groups = []
        for role, language in sorted({(c["cohort"], c["language"]) for c in cases}):
            group = comparison_summary([r for r in rows if r["method"] in METHODS], plan, role, language)
            groups.append({**group, **gate_analysis(
                [r for r in rows if r["cohort"] == role and r["language"] == language], group, plan)})
        result = {"schema": "review_sensitivity_grid_result_v1", "groups": groups,
                  "overlap": overlap_analysis(rows, plan, cases),
                  "frozen_reproduction": frozen_reproduction(rows, summary, plan),
                  "rows": len(rows), "successes": sum(r["status"] == "success" for r in rows),
                  "failures": [{"document_id": r["document_id"], "method": r["method"], "target": r["target"],
                                "error": r.get("error")} for r in rows if r["status"] != "success"],
                  "no_op_successes": sum(r.get("no_op_miss_tokens") == 0 for r in rows),
                  "interpretation": "Sensitivity conditions on a development sample; not independent samples, "
                                    "significance tests or retuned parameters."}
        write_json(output / "summary.json", result)
        record["status"] = "success"
    except BaseException as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        record["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                   for p in sorted(output.rglob("*.json")) if p.name != "manifest.json"}
        write_json(output / "manifest.json", record)


# ------------------------------------------------------------------ retrieval conditions
def build_condition(batch, condition, settings, meter, output):
    """Comparison-run folder whose chunks follow `settings`; cases and questions stay frozen."""
    folder, cases = frozen_batch(batch)
    frozen_manifest = read_json(folder / "manifest.json")
    frozen_rows = {(r["case_id"], r["method"]): r for r in read_json(folder / "summary.json")["rows"]}
    output.mkdir(parents=True, exist_ok=False)
    (output / "chunks").mkdir()
    write_json(output / "cases.json", cases)
    rows = []
    for case in cases:
        for method in METHODS:
            frozen = frozen_rows[case["id"], method]
            row = {k: frozen[k] for k in ("case_id", "document_id", "topic_group", "language", "size_band", "method")}
            row.update(ER=None, UAF=None, formal_metrics_na_reason="natural_alignment_not_audited",
                       setting=settings[method])
            chunks = {}
            try:
                for side in ("old", "new"):
                    chunks[side] = split(case[f"{side}_text"], meter, method, settings[method])
                    if any(c["content_tokens"] > 512 for c in chunks[side]):
                        raise ValueError("Common content ceiling exceeded")
                if split(case["old_text"], meter, method, settings[method]) != chunks["old"]:
                    raise ValueError("No-op chunk output changed")
                row.update(status="success", workload=compare_payloads(chunks["old"], chunks["new"]),
                           no_op={"status": "success", "miss_input_tokens_estimated": 0})
            except Exception as exc:
                chunks = {}
                row.update(status="failed", error_type=type(exc).__name__, error=str(exc),
                           no_op={"status": "not_completed"})
            write_json(output / "chunks" / f"{case['id']}--{method}.json", {"row": row, "chunks": chunks})
            rows.append(row)
    write_json(output / "summary.json", {"schema": "comparison_summary_v1", "condition": condition,
                                         "rows": rows, "human_gold": False})
    manifest = {"schema": "comparison_run_v1", "status": "success", "metric_version": "v0.2",
                "condition": condition, "settings": settings, "frozen_chunk_run": batch["chunking"],
                "frozen_chunk_manifest_sha256": batch["chunking_manifest_sha256"],
                "label_provenance": frozen_manifest.get("label_provenance"),
                "question_source_binding_sha256": frozen_manifest.get("question_source_binding_sha256"),
                "embedding_model_called": False, "human_gold": False, "final_held_out_used": False}
    manifest["output_sha256"] = {str(p.relative_to(output)): digest(p.read_bytes())
                                 for p in sorted(output.rglob("*.json"))}
    write_json(output / "manifest.json", manifest)
    return rows


def empty_output(output):
    """Create `output`, or accept an existing empty folder; never write into a used one."""
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise FileExistsError(f"Output exists and is not an empty folder: {output}")
    output.mkdir(parents=True, exist_ok=True)


def prepare(plan_path, output):
    plan, _ = load_plan(plan_path)
    meter = load_meter(plan)
    conditions = {k: v for k, v in plan["retrieval_conditions"].items() if k != "rule"}
    empty_output(output)
    index = {}
    for condition, settings in conditions.items():
        for batch in [b for b in plan["batches"] if b["role"] == "primary"]:
            folder = output / condition / batch["name"]
            folder.parent.mkdir(exist_ok=True)
            rows = build_condition(batch, condition, settings, meter, folder)
            index[f"{condition}/{batch['name']}"] = {
                "manifest_sha256": digest((folder / "manifest.json").read_bytes()),
                "failures": [[r["document_id"], r["method"]] for r in rows if r["status"] != "success"]}
            print(condition, batch["name"], len(rows), "rows", flush=True)
    write_json(output / "index.json", {"schema": "review_sensitivity_chunks_v1",
                                       "plan_sha256": digest(plan_path.read_bytes()),
                                       "code_sha256": {p: digest((ROOT / p).read_bytes()) for p in CODE},
                                       "folders": index})
    return index


def selected_folders(index, conditions=None):
    """Prepared folder keys, optionally restricted to the named retrieval conditions."""
    keys = list(index["folders"])
    if conditions is None:
        return keys
    unknown = set(conditions) - {k.split("/")[0] for k in keys}
    if unknown:
        raise ValueError(f"Unknown retrieval conditions: {sorted(unknown)}")
    return [k for k in keys if k.split("/")[0] in conditions]


def retrieve(plan_path, chunks, output, device, expected_index=None, conditions=None):
    from dense_retrieval import run as dense_run

    plan, _ = load_plan(plan_path)
    index = read_json(chunks / "index.json")
    if index["plan_sha256"] != digest(plan_path.read_bytes()):
        raise ValueError("Prepared chunks belong to another plan")
    if expected_index and read_json(expected_index)["folders"] != index["folders"]:
        raise ValueError("Prepared chunks differ from the reference preparation")
    keys = selected_folders(index, conditions)
    batches = {b["name"]: b for b in plan["batches"]}
    output.mkdir(parents=True, exist_ok=False)
    for key in keys:
        condition, name = key.split("/")
        questions = ROOT / batches[name]["retrieval"] / "questions.json"
        (output / condition).mkdir(exist_ok=True)
        print("retrieval", key, flush=True)
        dense_run(ROOT, chunks / key, questions, output / key, device)
    shutil.copyfile(chunks / "index.json", output / "chunks_index.json")


def summarize(plan_path, chunks, retrieval, output, conditions=None):
    from paper_summary import load_batch, method_table, paired_table

    plan, summary = load_plan(plan_path)
    seed = plan["sensitivity"]["bootstrap_seed"]
    index = read_json(chunks / "index.json")
    frozen_rows = {(r["document_id"], r["method"]): r for r in summary["per_document"] if r["role"] == "primary"}
    result = {"schema": "review_sensitivity_retrieval_v1", "plan_sha256": digest(plan_path.read_bytes()),
              "seed": seed, "conditions": {}}
    for condition in sorted({k.split("/")[0] for k in selected_folders(index, conditions)}):
        rows = []
        for key in sorted(k for k in index["folders"] if k.startswith(condition + "/")):
            name = key.split("/")[1]
            rows += load_batch(name, chunks / key, retrieval / key, "primary")
        control = None
        if condition.startswith("fixed_overlap"):
            same = [r for r in rows if r["method"] != "fixed" and r["status"] == "success"]
            control = {"rows": len(same), "recall_mismatches": [
                [r["document_id"], r["method"]] for r in same
                if r["evidence_recall_full"] != frozen_rows[r["document_id"], r["method"]]["evidence_recall_full"]
                or r["recompute_fraction"] != frozen_rows[r["document_id"], r["method"]]["recompute_fraction"]]}
        result["conditions"][condition] = {
            "table_common": method_table(rows, "common"), "table_full": method_table(rows, "full"),
            "paired": paired_table(rows, seed), "frozen_method_control": control,
            "per_document": rows}
    write_json(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("grid", "prepare", "retrieve", "summarize"))
    parser.add_argument("--plan", type=Path, default=ROOT / "configs/review_sensitivity_001.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, help="prepared condition folders (retrieve, summarize)")
    parser.add_argument("--retrieval", type=Path, help="retrieval output folder (summarize)")
    parser.add_argument("--expected-index", type=Path, help="reference index.json from the first preparation")
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    parser.add_argument("--conditions", nargs="+", help="retrieval conditions to run (retrieve, summarize); default all")
    args = parser.parse_args()
    if args.command == "grid":
        run_grid(args.plan, args.output)
    elif args.command == "prepare":
        prepare(args.plan, args.output)
    elif args.command == "retrieve":
        retrieve(args.plan, args.chunks, args.output, args.device, args.expected_index, args.conditions)
    else:
        summarize(args.plan, args.chunks, args.retrieval, args.output, args.conditions)


if __name__ == "__main__":
    main()
