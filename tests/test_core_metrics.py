from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from core_metrics import CONFIG_FIELDS, SourceMass, evaluate_pair, source_chunks, validate_alignment
from dataset_pilot import read_json, write_json
from metric_contract_validation import (
    ToyMeter,
    build,
    compare_expected,
    real_tokenizer_checks,
    run_case,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "tests/fixtures/core_metric_contracts_v1.json"
TOKEN_PATH = ROOT / "tests/fixtures/core_metric_tokenizer_v1.json"
FIXTURE = read_json(FIXTURE_PATH)
CONFIG = FIXTURE["embedding_config"]
METER = ToyMeter({"kind": "characters", "special_tokens": 0})


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda c: c["id"])
def test_authored_hand_computed_contract(case):
    before = deepcopy(case)
    actual = run_case(case, CONFIG, ToyMeter(case["meter"]))
    assert compare_expected(actual, case["expected"]) == []
    assert case == before
    assert actual["embedding_executed"] is False
    assert actual["alignment"]["human_audit_certified"] is False
    for record in actual["metrics"].values():
        assert record["metric_version"] == "v0.2"
        assert (record["value"] is None) == (record["na_reason"] is not None)


def measure(old="ABCD", new="ABCD", old_payloads=None, new_payloads=None, matches=None, **kwargs):
    return evaluate_pair(
        old,
        new,
        source_chunks(old, old_payloads or [old]),
        source_chunks(new, new_payloads or [new]),
        [[0, len(old), 0, len(new)]] if matches is None else matches,
        kwargs.pop("meter", METER),
        CONFIG,
        kwargs.pop("new_config", CONFIG),
        document_id="synthetic",
        method_namespace="given-layout",
        alignment_provenance="authored",
        **kwargs,
    )


@pytest.mark.parametrize("field", CONFIG_FIELDS)
def test_cache_uses_every_frozen_embedding_configuration_field(field):
    changed = {**CONFIG, field: "different-revision"}
    if field == "truncation":
        with pytest.raises(ValueError, match="overflow rejection"):
            measure(new_config=changed)
        return
    actual = measure(new_config=changed)
    assert actual["counts"]["unique_misses"] == 1
    assert actual["metrics"]["miss_input_tokens"]["exact"] == "4"
    assert actual["metrics"]["uaf"]["na_reason"] == "config_only"


def test_reordered_configuration_keys_do_not_invalidate_cache():
    assert measure(new_config=dict(reversed(list(CONFIG.items()))))["counts"]["unique_misses"] == 0


@pytest.mark.parametrize(
    "old,new,matches,moved,error",
    [
        ("AAAA", "AAAAAAAA", [[0, 4, 0, 4], [0, 4, 4, 8]], [], "one-to-one"),
        ("AB", "AC", [[0, 2, 0, 2]], [], "unequal"),
        ("AB", "AB", [[0, 3, 0, 3]], [], "Invalid source"),
        ("ABCD", "CDAB", [[0, 2, 2, 4], [2, 4, 0, 2]], [], "move annotations"),
        ("AB", "AB", [[0, 2, 0, 2]], [1], "moved match index"),
    ],
)
def test_invalid_alignment_is_not_silently_treated_as_truth(old, new, matches, moved, error):
    with pytest.raises(ValueError, match=error):
        validate_alignment(old, new, matches, moved)


@pytest.mark.parametrize(
    "broken",
    [
        [{"payload": "ABC", "source_spans": [[0, 3]], "core_spans": [[0, 3]], "role": "source"}],
        [{"payload": "OTHER", "source_spans": [[0, 4]], "core_spans": [[0, 4]], "role": "source"}],
        [{"payload": "ABCD", "source_spans": [[0, 4]], "core_spans": [[0, 3]], "role": "source"}],
        [{"payload": "ABCD", "source_spans": [[0, 4]], "core_spans": [[0, 4]], "role": "derived"}],
    ],
)
def test_incomplete_or_transformed_source_output_is_rejected(broken):
    with pytest.raises(ValueError):
        evaluate_pair(
            "ABCD",
            "ABCD",
            source_chunks("ABCD", ["ABCD"]),
            broken,
            [[0, 4, 0, 4]],
            METER,
            CONFIG,
            CONFIG,
            document_id="fixture",
            method_namespace="given",
            alignment_provenance="authored",
        )


def test_new_missing_offsets_keeps_known_input_and_character_counts():
    actual = measure(
        old="ABCD",
        new="ABZD",
        matches=[[0, 2, 0, 2], [3, 4, 3, 4]],
        source_offsets_override={"new": None},
    )
    assert actual["metrics"]["miss_input_tokens"]["exact"] == "4"
    assert actual["metrics"]["rer_compute"]["numerator"] == "4"
    assert actual["metrics"]["rer_compute"]["na_reason"] == "new:missing_offsets"
    assert actual["character_counts"]["unchanged_reprocessed"] == 3
    assert actual["metrics"]["er_char"]["exact"] == "1/4"


@pytest.mark.parametrize(
    "offsets,ids,reason",
    [
        ([(0, 1)], [1, 2], "offset_count_mismatch"),
        ([(0, 1), (0, 2)], [1, 2], "overlapping_or_unordered_offsets"),
        ([(0, 0), (1, 2)], [1, 2], "invalid_offsets"),
        ([(0, 1)], [1], "unmapped_nonwhitespace"),
        ([(1, 2), (0, 1)], [1, 2], "overlapping_or_unordered_offsets"),
    ],
)
def test_unusable_offsets_return_explicit_na(offsets, ids, reason):
    class Meter:
        def encode(self, text, special=False):
            return SimpleNamespace(ids=ids, offsets=offsets)

    mass = SourceMass("AB", Meter(), "new")
    assert mass.reason == "new:" + reason
    assert mass.weight([(0, 2)]) is None


def test_cache_hash_collision_requires_identity_check(monkeypatch):
    import core_metrics

    original = core_metrics.cache_identity
    monkeypatch.setattr(
        core_metrics, "cache_identity", lambda p, c: ("collision", original(p, c)[1])
    )
    with pytest.raises(ValueError, match="collision"):
        measure(old_payloads=["AB", "CD"])


def test_complete_input_limit_includes_special_tokens():
    with pytest.raises(ValueError, match="overflowing"):
        measure(
            new="ABZD",
            matches=[[0, 2, 0, 2], [3, 4, 3, 4]],
            max_input_tokens=5,
            meter=ToyMeter({"kind": "characters", "special_tokens": 2}),
        )


def test_pinned_real_tokenizer_contracts():
    fixture = read_json(TOKEN_PATH)
    if not (ROOT / fixture["tokenizer"]["path"]).exists():
        pytest.skip("Pinned tokenizer missing; full validation run requires it and never skips")
    results = real_tokenizer_checks(ROOT, fixture)
    assert len(results) == 13
    assert all(r["status"] == "passed" for r in results), results


def test_runner_retains_failed_expectations_and_refuses_overwrite(tmp_path, monkeypatch):
    # Isolate report/failure persistence; real-tokenizer behavior has its own integration test.
    monkeypatch.setattr("metric_contract_validation.real_tokenizer_checks", lambda *args: [])
    fixture = deepcopy(FIXTURE)
    fixture["cases"][0]["expected"]["er"] = "99"
    path = tmp_path / "wrong_expected.json"
    write_json(path, fixture)
    # Expected values are never regenerated to fit results.
    output = tmp_path / "failed"
    with pytest.raises(ValueError, match="expectations did not all pass"):
        build(ROOT, path, TOKEN_PATH, output)
    saved = (output / "manifest.json").read_bytes()
    assert read_json(output / "manifest.json")["status"] == "failed"
    assert read_json(output / "summary.json")["cases"][0]["status"] == "failed"
    assert read_json(output / "contracts.snapshot.json")["cases"][0]["expected"]["er"] == "99"
    with pytest.raises(FileExistsError):
        build(ROOT, FIXTURE_PATH, TOKEN_PATH, output)
    assert (output / "manifest.json").read_bytes() == saved


def test_runner_records_missing_tokenizer_failure(tmp_path):
    token_fixture = read_json(TOKEN_PATH)
    token_fixture["tokenizer"]["path"] = str(tmp_path / "missing-tokenizer.json")
    path = tmp_path / "missing.json"
    write_json(path, token_fixture)
    output = tmp_path / "failed"
    with pytest.raises((FileNotFoundError, ValueError)):
        build(ROOT, FIXTURE_PATH, path, output)
    assert read_json(output / "manifest.json")["status"] == "failed"


def test_runner_rejects_missing_expected_values(tmp_path):
    fixture = deepcopy(FIXTURE)
    del fixture["cases"][0]["expected"]["er"]
    path = tmp_path / "incomplete.json"
    write_json(path, fixture)
    output = tmp_path / "failed"
    with pytest.raises(ValueError, match="Incomplete independent expected"):
        build(ROOT, path, TOKEN_PATH, output)
    assert read_json(output / "manifest.json")["status"] == "failed"
