"""Choose chunk-length configurations on isolated articles, without reuse or retrieval scores."""

import argparse
import itertools
import math
import statistics
from collections import defaultdict
from pathlib import Path

from anchored_chunking import chunk_anchored, settings_for_target
from chunking_pilot import TokenMeter, chunk_text
from dataset_pilot import digest, read_json, write_json
from revision_coverage import verify_run
from steadlith_adapter import chunk_projected
from tokenizers import Tokenizer

METHODS = ("fixed", "recursive", "steadlith_projected")
REVISION = "74c5b55b2285ab2a51b796f5d5f8b8c82969ef2c"


def settings_for(method, target, mask_bits=None):
    if method == "anchored":
        if mask_bits is None:
            raise ValueError("Anchored packing needs calibrated mask_bits")
        return settings_for_target(target, mask_bits)
    if method != "steadlith_projected":
        return {"target": target, "overlap": 0}
    return {"revision": REVISION, "window_words": 48, "min_tokens": target//2,
            "max_tokens": target, "primary_mask_bits": 8, "backup_mask_bits": 6,
            "snap_window_words": 24, "snap_to_boundaries": False, "source_content_limit": 512}


def split_text(text, meter, method, settings, root=None):
    if method == "steadlith_projected":
        return chunk_projected(text, meter, settings, root)
    if method == "anchored":
        return chunk_anchored(text, meter, settings)
    return chunk_text(text, meter, method, settings["target"])


def choose(candidates, languages=("zh", "en")):
    by_method = {m: [c for c in candidates if c["method"] == m] for m in METHODS}
    ranked = []
    for combination in itertools.product(*(by_method[m] for m in METHODS)):
        medians = [[c["document_balanced_medians"].get(lang) for c in combination]
                   for lang in languages]
        if any(v is None or v <= 0 for values in medians for v in values):
            continue
        ratios = {lang: max(values)/min(values) for lang, values in zip(languages, medians)}
        failures = sum(c["failure_count"] for c in combination)
        feasible = failures == 0 and max(ratios.values()) <= 1.15
        score = sum(math.log(v/320)**2 for values in medians for v in values)
        key = (not feasible, failures, 0 if feasible else max(ratios.values()), score,
               tuple(c["target"] for c in combination))
        ranked.append((key, combination, ratios, score))
    if not ranked:
        return {"status": "failed", "reason": "No configuration combination has lengths in both languages",
                "chosen": None}
    key, combination, ratios, score = min(ranked, key=lambda row: row[0])
    return {"status": "passed" if not key[0] else "failed",
            "reason": None if not key[0] else "Calibration failures or language-wise length ratio >1.15",
            "language_median_ratios": ratios, "distance_to_320_score": score,
            "chosen": {c["method"]: c["settings"] for c in combination},
            "chosen_candidates": [c["id"] for c in combination]}


def calibrate(root, plan_path, sources, output):
    source_manifest = verify_run(sources)
    plan = read_json(plan_path)
    if source_manifest["split"] != "calibration" or source_manifest["plan_sha256"] != digest(plan_path.read_bytes()):
        raise ValueError("Wrong calibration source cohort or plan")
    ids = set(read_json(sources / "selected_ids.json"))
    cases = [c for c in read_json(sources / "cases.json") if c["id"] in ids]
    if len(cases) != len(ids) or len({c["document_id"] for c in cases}) != len(cases):
        raise ValueError("Missing/duplicate calibration documents")
    if any(sum(c["language"] == lang for c in cases) < 2 for lang in ("zh", "en")):
        raise ValueError("Need at least two independent calibration articles per language")
    config = read_json(root / "configs/wikipedia_bilingual_001.json")
    tok = root / config["tokenizer"]["path"]
    if digest(tok.read_bytes()) != config["tokenizer"]["sha256"]:
        raise ValueError("Tokenizer hash mismatch")
    meter = TokenMeter(Tokenizer.from_file(str(tok)))
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"schema": "length_calibration_run_v1", "status": "running",
                "plan_sha256": digest(plan_path.read_bytes()),
                "source_manifest_sha256": digest((sources / "manifest.json").read_bytes()),
                "code_sha256": {p: digest((root / p).read_bytes()) for p in (
                    "scripts/length_calibration.py", "scripts/steadlith_adapter.py", "scripts/chunking_pilot.py")},
                "reuse_scores_used": False, "retrieval_scores_used": False}
    try:
        candidates = []
        for method in METHODS:
            for target in plan["calibration"]["targets"]:
                settings = settings_for(method, target)
                rows, lengths = [], defaultdict(list)
                for case in cases:
                    for side in ("old", "new"):
                        try:
                            chunks = split_text(case[f"{side}_text"], meter, method, settings, root)
                            values = [c["content_tokens"] for c in chunks]
                            lengths[(case["language"], case["document_id"])].extend(values)
                            row = {"document_id": case["document_id"], "side": side,
                                   "language": case["language"], "status": "success",
                                   "lengths": values, "chunk_count": len(chunks)}
                        except Exception as exc:
                            row = {"document_id": case["document_id"], "side": side,
                                   "language": case["language"], "status": "failed",
                                   "error_type": type(exc).__name__, "error": str(exc)}
                        rows.append(row)
                medians = {lang: statistics.median([statistics.median(v) for (language, _), v in lengths.items()
                                                   if language == lang and v])
                           if any(language == lang and v for (language, _), v in lengths.items()) else None
                           for lang in ("zh", "en")}
                candidate = {"id": f"{method}-{target}", "method": method, "target": target,
                             "settings": settings, "rows": rows, "document_balanced_medians": medians,
                             "failure_count": sum(r["status"] == "failed" for r in rows)}
                candidates.append(candidate)
                print(candidate["id"], medians, "failures", candidate["failure_count"], flush=True)
        result = {"schema": "length_calibration_v1", "split": "calibration",
                  "source_document_ids": sorted(c["document_id"] for c in cases),
                  "source_topic_groups": sorted({c["topic_group"] for c in cases}),
                  "candidates": candidates, "selection": choose(candidates),
                  "source_case_sha256": {c["id"]: c["source_sha256"] for c in cases},
                  "comparison_exposure": False, "human_source_review": "pending"}
        write_json(output / "calibration.json", result)
        manifest["status"] = "success"
        print(result["selection"], flush=True)
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {p.name: digest(p.read_bytes()) for p in output.glob("*.json")
                                     if p.name != "manifest.json"}
        write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("configs/comparison_preparation_001.json"))
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    calibrate(Path(__file__).resolve().parents[1], args.plan, args.sources, args.output)
