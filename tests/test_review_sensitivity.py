from types import SimpleNamespace

import pytest
import review_sensitivity
from basic_length_sensitivity import comparison_summary
from chunking_pilot import compare_payloads
from dataset_pilot import read_json, write_json
from review_sensitivity import (
    empty_output,
    fixed_overlap_spans,
    gate_analysis,
    overlap_chunks,
    prepare,
    selected_folders,
    validate_overlap_chunks,
)


class CharacterMeter:
    def encode(self, text, special=False):
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])

    def count(self, text, special=False):
        return len(text) + (2 if special and text else 0)


def test_overlap_windows_are_hand_computed_exact_slices():
    meter = CharacterMeter()
    assert fixed_overlap_spans("ABCDEFGHIJ", meter, 4, 2) == [(0, 4), (2, 6), (4, 8), (6, 10)]
    assert fixed_overlap_spans("ABCDEFGHIJ", meter, 4, 0) == [(0, 4), (4, 8), (8, 10)]
    old = overlap_chunks("ABCDEFGHIJ", meter, 4, 2)
    assert [c["payload"] for c in old] == ["ABCD", "CDEF", "EFGH", "GHIJ"]
    new = overlap_chunks("XABCDEFGHIJ", meter, 4, 2)
    assert [c["payload"] for c in new] == ["XABC", "BCDE", "DEFG", "FGHI", "HIJ"]
    cost = compare_payloads(old, new)
    assert cost["miss_input_tokens_estimated"] == cost["full_new_input_tokens_estimated"] == 4 * 6 + 5
    tail = compare_payloads(old, overlap_chunks("ABCDEFGHIJX", meter, 4, 2))
    assert tail["reusable_new_occurrences"] == 4 and tail["miss_input_tokens_estimated"] == 5
    with pytest.raises(ValueError):
        fixed_overlap_spans("ABCDEFGHIJ", meter, 4, 4)


def test_overlap_validation_rejects_gaps_and_excess_sharing():
    meter = CharacterMeter()
    chunks = overlap_chunks("ABCDEFGHIJ", meter, 4, 2)
    gap = [dict(c) for c in chunks]
    gap[1].update(source_spans=[[5, 9]], core_spans=[[5, 9]], payload="FGHI")
    with pytest.raises(ValueError):
        validate_overlap_chunks("ABCDEFGHIJ", gap, meter, 4, 2)
    with pytest.raises(ValueError):
        validate_overlap_chunks("ABCDEFGHIJ", chunks, meter, 4, 1)


def test_gate_analysis_applies_both_versions_and_pairs_on_the_constant_pool():
    plan = {"sensitivity": {"targets": [1, 2], "length_ratio_gate": 1.15, "stricter_gates": [1.05],
                            "bootstrap_seed": 1}}
    rows = []
    for d, doc in enumerate(("a", "b", "c")):
        for method, base in (("fixed", 0.7), ("recursive", 0.4), ("steadlith_projected", 0.5)):
            for target in (1, 2):
                length = 100 * target + (12 if method == "recursive" and target == 2 else 0)
                rows.append({"document_id": doc, "cohort": "primary", "language": "en", "method": method,
                             "target": target, "status": "success", "recompute_fraction": base + 0.01 * d,
                             "chunk_lengths": {"old": [length], "new": [length]},
                             "workload": {"miss_input_tokens_estimated": 1, "full_new_input_tokens_estimated": 2}})
    group = comparison_summary(rows, plan, "primary", "en")
    result = gate_analysis(rows, group, plan)
    gates = {g["gate"]: g for g in result["gates"]}
    assert gates[1.15]["conditions"] == 2 and gates[1.05]["conditions"] == 1
    assert gates[1.15]["fixed_highest"] == 2
    assert gates[1.15]["cdc_minus_fixed_range"] == pytest.approx([-0.2, -0.2])
    assert result["fixed_minimum_above_maximum"] == {"recursive": True, "steadlith_projected": True}


def test_empty_output_accepts_only_a_missing_or_empty_folder(tmp_path):
    empty_output(tmp_path / "new" / "nested")
    assert (tmp_path / "new" / "nested").is_dir()
    (tmp_path / "empty").mkdir()
    empty_output(tmp_path / "empty")
    (tmp_path / "used").mkdir()
    (tmp_path / "used" / "keep.json").write_text("{}")
    with pytest.raises(FileExistsError):
        empty_output(tmp_path / "used")
    assert (tmp_path / "used" / "keep.json").read_text() == "{}"
    (tmp_path / "file").write_text("")
    with pytest.raises(FileExistsError):
        empty_output(tmp_path / "file")


def fake_prepare_inputs(tmp_path, monkeypatch):
    frozen = tmp_path / "frozen"
    frozen.mkdir()
    cases = [{"id": "c1", "document_id": "d1", "old_text": "ABCDEFGHIJ", "new_text": "XABCDEFGHIJ"},
             {"id": "c2", "document_id": "d2", "old_text": "abcdefgh", "new_text": "abcdefghZ"}]
    write_json(frozen / "manifest.json", {"label_provenance": "p", "question_source_binding_sha256": "q"})
    write_json(frozen / "summary.json", {"rows": [
        {"case_id": c["id"], "document_id": c["document_id"], "topic_group": "t", "language": "en",
         "size_band": "s", "method": m} for c in cases for m in review_sensitivity.METHODS]})
    plan = {"batches": [{"name": "b1", "role": "primary", "chunking": "runs/frozen",
                         "chunking_manifest_sha256": "h"},
                        {"name": "b2", "role": "diagnostic", "chunking": "runs/other",
                         "chunking_manifest_sha256": "h2"}],
            "retrieval_conditions": {"rule": "r", "step": {"fixed": {"target": 4, "overlap_tokens": 2},
                                                           "recursive": 4, "steadlith_projected": 3}}}
    plan_path = tmp_path / "plan.json"
    write_json(plan_path, plan)

    def split(text, meter, method, setting, root=None):
        if method == "steadlith_projected" and "Z" in text:
            raise ValueError("fake CDC failure")
        if isinstance(setting, dict):
            return overlap_chunks(text, CharacterMeter(), setting["target"], setting["overlap_tokens"])
        return overlap_chunks(text, CharacterMeter(), setting, 0)

    monkeypatch.setattr(review_sensitivity, "load_plan", lambda path: (read_json(path), None))
    monkeypatch.setattr(review_sensitivity, "load_meter", lambda plan: None)
    monkeypatch.setattr(review_sensitivity, "frozen_batch", lambda batch: (frozen, cases))
    monkeypatch.setattr(review_sensitivity, "split", split)
    return plan_path


def test_prepare_fills_an_empty_folder_with_a_machine_independent_index(tmp_path, monkeypatch):
    plan_path = fake_prepare_inputs(tmp_path, monkeypatch)
    first, second = tmp_path / "first", tmp_path / "elsewhere" / "second"
    first.mkdir()
    index = prepare(plan_path, first)
    assert list(index) == ["step/b1"]
    assert index["step/b1"]["failures"] == [["d2", "steadlith_projected"]]
    assert prepare(plan_path, second) == index
    files = sorted(p.relative_to(first) for p in first.rglob("*.json"))
    assert files == sorted(p.relative_to(second) for p in second.rglob("*.json"))
    for name in files:
        assert (first / name).read_bytes() == (second / name).read_bytes()
        assert str(tmp_path) not in (first / name).read_text()
    assert read_json(first / "index.json")["folders"] == index
    with pytest.raises(FileExistsError):
        prepare(plan_path, first)


def test_selected_folders_restricts_to_named_conditions():
    index = {"folders": {"step_down/b1": {}, "step_down/b2": {}, "fixed_overlap_64/b1": {}}}
    assert selected_folders(index) == ["step_down/b1", "step_down/b2", "fixed_overlap_64/b1"]
    assert selected_folders(index, ["fixed_overlap_64"]) == ["fixed_overlap_64/b1"]
    with pytest.raises(ValueError):
        selected_folders(index, ["step_up"])
