"""Inventory all splits; calibrate workload variance on dev ONLY, without inference.

This is a prospective planning aid, not a held-out test or a full R1/P0 run.
Outputs never include corpus text. Existing run directories are never overwritten.
"""

import argparse
import hashlib
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from chunkevo.chunking import chunk_document
from chunkevo.cli import provenance, sha256, verified_path
from chunkevo.dataset import load_release, reconstruct
from chunkevo.reporting import write_json
from chunkevo.tokenization import HuggingFaceTokenizer, SourceMass

THRESHOLDS = (1024, 2048, 4096)
METHODS = ("fixed", "recursive")
SEED = 170906


def validate_config(lock, diagnostic):
    """Reject misleading scope/parameter declarations before reading any corpus."""
    expected = {
        "schema": "data_sufficiency_config_v1",
        "inventory_scope": ["train", "dev", "test"],
        "workload_scope": ["dev"],
        "target": 512,
        "overlap": 0,
        "minimum_token_thresholds": list(THRESHOLDS),
        "seed": SEED,
        "primary_cost_effect": 0.10,
        "quality_margin_scenario": 0.03,
    }
    for key, value in expected.items():
        if lock.get(key) != value:
            raise ValueError(f"Unsupported planning configuration: {key}")
    if [a["split"] for a in lock["assets"]] != expected["inventory_scope"]:
        raise ValueError("Assets must match inventory scope exactly")
    if diagnostic["chunking"] != {"methods": list(METHODS), "target": 512, "overlap": 0}:
        raise ValueError("Diagnostic chunking configuration has changed")
    if diagnostic["cache_scope"] != "same_document_previous_version":
        raise ValueError("Only previous-version cache is implemented")
    if diagnostic["embedding_identity"]["max_input_tokens"] != 8192:
        raise ValueError("Context limit has changed")


def quantile(values, p):
    if not values:
        return None
    values = sorted(values)
    position = (len(values) - 1) * p
    lo, hi = math.floor(position), math.ceil(position)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def distribution(values):
    return {
        "n": len(values),
        "min": min(values) if values else None,
        "p10": quantile(values, 0.1),
        "median": quantile(values, 0.5),
        "p90": quantile(values, 0.9),
        "max": max(values) if values else None,
    }


def required_n(sd, effect, alpha=0.05, power=0.8, sides=2):
    """Normal approximation for the mean of independent DOCUMENT paired differences."""
    if sd <= 0 or effect <= 0 or not 0 < alpha < 1 or not 0 < power < 1 or sides not in (1, 2):
        raise ValueError("Invalid sample-size parameters")
    z = statistics.NormalDist()
    return math.ceil(((z.inv_cdf(1 - alpha / sides) + z.inv_cdf(power)) * sd / effect) ** 2)


def bootstrap_documents(values, draws=5000):
    if len(values) < 2:
        raise ValueError("Need at least two independent documents")
    rng = random.Random(SEED)
    means, deviations = [], []
    for _ in range(draws):
        sample = rng.choices(values, k=len(values))
        means.append(statistics.mean(sample))
        deviations.append(statistics.stdev(sample))
    return {
        "mean_ci95_percentile": [quantile(means, 0.025), quantile(means, 0.975)],
        "sd_ci95_percentile": [quantile(deviations, 0.025), quantile(deviations, 0.975)],
        "resampling_unit": "document",
        "draws": draws,
        "seed": SEED,
    }


def paired_document_means(rows):
    """Average transitions within each document before equal-weighting documents."""
    grouped = defaultdict(list)
    for row in rows:
        if row["status"] == "success":
            grouped[row["document_id"]].append(row)
    result = []
    for doc_id, pairs in sorted(grouped.items()):
        averages = {
            method: statistics.mean(r["methods"][method]["RER_compute"] for r in pairs)
            for method in METHODS
        }
        result.append(
            {
                "document_id": doc_id,
                "transitions": len(pairs),
                **averages,
                "paired_difference_fixed_minus_recursive": averages["fixed"]
                - averages["recursive"],
            }
        )
    return result


def monte_carlo_power(values, n, effect, alpha, draws=3000):
    """Centered empirical document draws + PRESPECIFIED effect, fixed-SD z test.

    Conditional sensitivity only: neither true future variance nor exact bootstrap-test
    power is known. The centered-null rejection rate is also reported.
    """
    rng = random.Random(SEED + n)
    mu, sd = statistics.mean(values), statistics.stdev(values)
    centered = [v - mu for v in values]
    critical = statistics.NormalDist().inv_cdf(1 - alpha / 2)
    cutoff = critical * sd / math.sqrt(n)
    hits = null_hits = 0
    for _ in range(draws):
        error = sum(rng.choices(centered, k=n)) / n
        hits += abs(error + effect) > cutoff
        null_hits += abs(error) > cutoff
    probability = hits / draws
    return {
        "n_documents": n,
        "effect": effect,
        "alpha": alpha,
        "power": probability,
        "monte_carlo_se": math.sqrt(probability * (1 - probability) / draws),
        "centered_null_rejection_rate": null_hits / draws,
        "draws": draws,
        "test": "two-sided z with calibration SD; not a final inference procedure",
    }


def inventory_split(split, release, tokenizer):
    rows, errors = [], []
    for doc_id, record in sorted(release.items()):
        versions = sorted(
            int(k) for k, value in record.items() if k.isdigit() and isinstance(value, dict)
        )
        version_rows = []
        for version in versions:
            try:
                doc = reconstruct(doc_id, version, record)
                mass = SourceMass.build(doc.text, tokenizer)
                version_rows.append(
                    {
                        "version": version,
                        "characters": len(doc.text),
                        "source_tokens": mass.token_count,
                        "offsets_valid": mass.valid,
                        "uncovered_nonwhitespace": mass.diagnostics["uncovered_nonwhitespace"],
                        "sentences": len(doc.sentences),
                        "paragraphs": len(doc.paragraphs),
                        "canonical_sha256": hashlib.sha256(doc.text.encode()).hexdigest(),
                        "license": doc.metadata["license"],
                        "placeholder_char_fraction": doc.metadata["placeholder_characters"]
                        / len(doc.text)
                        if doc.text
                        else None,
                        "reconstruction_success": True,
                    }
                )
            except (ValueError, KeyError, TypeError) as exc:
                version_rows.append({"version": version, "reconstruction_success": False})
                errors.append(
                    {
                        "split": split,
                        "document_id": doc_id,
                        "version": version,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )
        by_version = {v["version"]: v for v in version_rows}
        pairs, gaps = [], []
        for left, right in zip(versions, versions[1:]):
            if right != left + 1:
                gaps.append([left, right])
                continue
            old, new = by_version[left], by_version[right]
            reconstructed = old["reconstruction_success"] and new["reconstruction_success"]
            measured = reconstructed and old["offsets_valid"] and new["offsets_valid"]
            nonempty = reconstructed and old["characters"] > 0 and new["characters"] > 0
            pairs.append(
                {
                    "old": left,
                    "new": right,
                    "reconstructed_nonempty": nonempty,
                    "source_token_metrics_available": measured and nonempty,
                    "identical_canonical_text": old["canonical_sha256"] == new["canonical_sha256"]
                    if reconstructed
                    else None,
                    "minimum_source_tokens": min(old["source_tokens"], new["source_tokens"])
                    if reconstructed
                    else None,
                }
            )
        rows.append(
            {
                "split": split,
                "document_id": doc_id,
                "versions": version_rows,
                "consecutive_pairs": pairs,
                "nonconsecutive_gaps": gaps,
            }
        )
    return rows, errors


def summarize_inventory(rows):
    versions = [v for r in rows for v in r["versions"] if v["reconstruction_success"]]
    pairs = [p for r in rows for p in r["consecutive_pairs"]]
    hist = Counter(len(r["versions"]) for r in rows)
    eligibility = {}
    for threshold in THRESHOLDS:

        def eligible(pair):
            return (
                pair["source_token_metrics_available"]
                and pair["minimum_source_tokens"] >= threshold
            )

        eligibility[str(threshold)] = {
            "documents_with_at_least_one_pair": sum(
                any(eligible(p) for p in r["consecutive_pairs"]) for r in rows
            ),
            "consecutive_pairs": sum(eligible(p) for p in pairs),
            "text_changed_pairs": sum(
                eligible(p) and not p["identical_canonical_text"] for p in pairs
            ),
            "documents_with_text_changed_pair": sum(
                any(
                    eligible(p) and not p["identical_canonical_text"]
                    for p in r["consecutive_pairs"]
                )
                for r in rows
            ),
        }
    return {
        "documents": len(rows),
        "versions": sum(len(r["versions"]) for r in rows),
        "reconstructed_versions": len(versions),
        "consecutive_pairs": len(pairs),
        "nonconsecutive_gaps": sum(len(r["nonconsecutive_gaps"]) for r in rows),
        "nonempty_reconstructed_pairs": sum(p["reconstructed_nonempty"] for p in pairs),
        "token_metrics_available_pairs": sum(p["source_token_metrics_available"] for p in pairs),
        "identical_text_pairs": sum(p["identical_canonical_text"] is True for p in pairs),
        "versions_histogram": dict(sorted(hist.items())),
        "documents_ge3_versions": sum(n for k, n in hist.items() if k >= 3),
        "documents_ge5_versions": sum(n for k, n in hist.items() if k >= 5),
        "documents_ge10_versions": sum(n for k, n in hist.items() if k >= 10),
        "version_source_tokens": distribution([v["source_tokens"] for v in versions]),
        "placeholder_char_fraction": distribution(
            [
                v["placeholder_char_fraction"]
                for v in versions
                if v["placeholder_char_fraction"] is not None
            ]
        ),
        "versions_invalid_offsets": sum(not v["offsets_valid"] for v in versions),
        "versions_missing_license": sum(not v["license"] for v in versions),
        "eligibility_both_versions_minimum_tokens": eligibility,
    }


def dev_workload(split, release, inventory, tokenizer, config):
    if split != "dev":
        raise ValueError("Workload calibration is restricted to dev; no train/test outcomes")
    rows = []
    for index, record in enumerate(inventory, 1):
        doc_id = record["document_id"]
        states = {}
        for v in record["versions"]:
            if not v["reconstruction_success"]:
                continue
            doc = reconstruct(doc_id, v["version"], release[doc_id])
            states[v["version"]] = {}
            for method in METHODS:
                try:
                    chunks = chunk_document(
                        doc, tokenizer, method, config["target"], config["overlap"]
                    )
                    unique = {c.payload: tokenizer.count(c.payload, special=True) for c in chunks}
                    if any(n > 8192 for n in unique.values()):
                        raise ValueError("Context overflow")
                    states[v["version"]][method] = (unique, len(chunks))
                except ValueError as exc:
                    states[v["version"]][method] = {"error": str(exc)}
        for pair in record["consecutive_pairs"]:
            row = {
                "document_id": doc_id,
                "old_version": pair["old"],
                "new_version": pair["new"],
                "minimum_source_tokens": pair["minimum_source_tokens"],
                "identical_canonical_text": pair["identical_canonical_text"],
                "status": "success",
                "methods": {},
            }
            if not pair["source_token_metrics_available"]:
                row.update(status="failed", error="source_offsets_or_reconstruction_unavailable")
                rows.append(row)
                continue
            new_tokens = next(
                v["source_tokens"] for v in record["versions"] if v["version"] == pair["new"]
            )
            for method in METHODS:
                old = states[pair["old"]][method]
                new = states[pair["new"]][method]
                if isinstance(old, dict) or isinstance(new, dict):
                    row.update(status="failed", error="chunking_or_context_failure")
                    continue
                missing = new[0].keys() - old[0].keys()
                work = sum(new[0][p] for p in missing)
                row["methods"][method] = {
                    "RER_compute": work / new_tokens,
                    "planned_embedding_tokens": work,
                    "new_source_tokens": new_tokens,
                    "new_chunks": new[1],
                    "unique_misses": len(missing),
                }
            rows.append(row)
        if index % 15 == 0:
            print(f"dev workload {index}/{len(inventory)} documents", flush=True)
    return rows


def sensitivity_summary(rows):
    """Descriptive dev calibration for length and observed-text-change subsets."""
    result = {}
    for threshold in THRESHOLDS:
        for changed_only in (False, True):
            subset = [
                r
                for r in rows
                if r["status"] == "success"
                and r["minimum_source_tokens"] >= threshold
                and (not changed_only or not r["identical_canonical_text"])
            ]
            docs = paired_document_means(subset)
            values = [r["paired_difference_fixed_minus_recursive"] for r in docs]
            sd = statistics.stdev(values) if len(values) >= 2 else None
            result[f"min{threshold}_{'changed_only' if changed_only else 'all_pairs'}"] = {
                "n_documents": len(docs),
                "n_transitions": len(subset),
                "difference_mean": statistics.mean(values) if values else None,
                "difference_sd": sd,
                "n_power80_six_comparisons_effect010": required_n(sd, 0.10, alpha=0.05 / 6)
                if sd
                else None,
                "n_power80_six_comparisons_effect005": required_n(sd, 0.05, alpha=0.05 / 6)
                if sd
                else None,
            }
    return result


def analyze_power(rows):
    documents = paired_document_means(rows)
    values = [r["paired_difference_fixed_minus_recursive"] for r in documents]
    sd = statistics.stdev(values)
    boot = bootstrap_documents(values)
    scenarios = []
    for scale, value in [
        ("empirical_sd", sd),
        ("bootstrap_sd_upper95", boot["sd_ci95_percentile"][1]),
        ("1.5x_empirical_sd", 1.5 * sd),
    ]:
        for effect in (0.10, 0.05, 0.03):
            scenarios.append(
                {
                    "variance_assumption": scale,
                    "sd": value,
                    "effect": effect,
                    "n_power80_single_comparison": required_n(value, effect),
                    "n_power80_six_comparisons": required_n(value, effect, alpha=0.05 / 6),
                    "n_power90_six_comparisons": required_n(
                        value, effect, alpha=0.05 / 6, power=0.9
                    ),
                }
            )
    quality = [
        {
            "assumed_document_sd": sd,
            "assumed_true_quality_difference": 0,
            "noninferiority_margin": 0.03,
            "alpha_one_sided": 0.05,
            "n_power80": required_n(sd, 0.03, sides=1),
            "n_power80_six_comparisons": required_n(sd, 0.03, alpha=0.05 / 6, sides=1),
        }
        for sd in (0.10, 0.15, 0.20, 0.30)
    ]
    return {
        "development_only": True,
        "primary_difference": "fixed minus recursive RER_compute",
        "document_rows": documents,
        "n_documents": len(documents),
        "n_successful_transitions": sum(r["transitions"] for r in documents),
        "fixed_mean": statistics.mean(r["fixed"] for r in documents),
        "recursive_mean": statistics.mean(r["recursive"] for r in documents),
        "difference_mean": statistics.mean(values),
        "difference_sd": sd,
        **boot,
        "planning_scenarios": scenarios,
        "normal_95ci_half_width_by_n": {
            str(n): 1.959963984540054 * sd / math.sqrt(n) for n in (50, 75, 100, 150, 200, 300, 500)
        },
        "monte_carlo": [
            monte_carlo_power(values, n, effect, alpha)
            for n in (75, 150, 300)
            for effect in (0.10, 0.05)
            for alpha in (0.05, 0.05 / 6)
        ],
        "quality_noninferiority_scenarios_NOT_measurements": quality,
    }


def run(root, output):
    output.mkdir(parents=True, exist_ok=False)
    lock = json.loads((root / "configs/data_sufficiency_001.json").read_text())
    config = json.loads((root / "configs/diagnostic_001.json").read_text())
    validate_config(lock, config)
    tokenizer = HuggingFaceTokenizer(verified_path(root, config["tokenizer"]))
    manifest = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "config": lock,
        "tokenizer": config["tokenizer"],
        **provenance(root),
    }
    write_json(output / "manifest.json", manifest)
    all_rows, errors, summaries, workload = [], [], {}, []
    try:
        for asset in lock["assets"]:
            split = asset["split"]
            release = load_release(verified_path(root, asset))
            rows, failures = inventory_split(split, release, tokenizer)
            all_rows.extend(rows)
            errors.extend(failures)
            summaries[split] = summarize_inventory(rows)
            print(
                f"{split} inventory: {summaries[split]['documents']} documents, "
                f"{summaries[split]['consecutive_pairs']} pairs",
                flush=True,
            )
            if split == "dev":
                workload = dev_workload(split, release, rows, tokenizer, config["chunking"])
        summaries["all"] = summarize_inventory(all_rows)
        doc_ids = defaultdict(list)
        hashes = defaultdict(list)
        for row in all_rows:
            doc_ids[row["document_id"]].append(row["split"])
            for v in row["versions"]:
                if v["reconstruction_success"]:
                    hashes[v["canonical_sha256"]].append(
                        (row["split"], row["document_id"], v["version"])
                    )
        duplicates = {
            "document_ids_across_splits": {k: v for k, v in doc_ids.items() if len(v) > 1},
            "identical_versions_across_documents": [
                v for v in hashes.values() if len({x[1] for x in v}) > 1
            ],
            "near_duplicate_check": "not performed",
        }
        result = {
            "schema": "data_sufficiency_v1",
            "inventory": summaries,
            "duplicates": duplicates,
            "inventory_errors": errors,
            "dev_workload_rows": workload,
            "dev_workload_failures": [r for r in workload if r["status"] != "success"],
            "power_planning": analyze_power(workload),
            "dev_subset_sensitivity": sensitivity_summary(workload),
            "scope": {
                "held_out_access": "integrity/length/hash metadata only; no method outcomes",
                "alignment_labels_used_for_workload": False,
                "human_audited_transitions": 0,
                "retrieval_questions": 0,
                "actual_embedding_requests": 0,
            },
        }
        write_json(output / "summary.json", result)
        write_json(output / "inventory.json", all_rows)
        manifest["status"] = (
            "success" if not errors and not result["dev_workload_failures"] else "partial"
        )
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        manifest["output_sha256"] = {
            p.name: sha256(p) for p in output.glob("*.json") if p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)
    return manifest["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    print(run(arguments.root, arguments.output))
