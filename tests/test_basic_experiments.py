from copy import deepcopy

import pytest
from basic_length_sensitivity import (
    METHODS,
    comparison_summary,
    interval,
    present_but_uncached,
)
from basic_source_recheck import read, review_hints, sha, validate_metadata, write


def metadata_fixture():
    sample = {"case_id": "zhwiki-7-10-11", "timestamps": ["a", "b"]}
    revisions = [{"revid": 10, "parentid": 9, "timestamp": "a"},
                 {"revid": 11, "parentid": 10, "timestamp": "b"}]
    for r in revisions:
        r["slots"] = {"main": {"contentmodel": "wikitext", "content": "same text"}}
    return sample, {"query": {"pages": [{"pageid": 7, "revisions": revisions}]}}


def test_adjacent_ids_and_exact_timestamps():
    sample, response = metadata_fixture()
    _, rows = validate_metadata(sample, response)
    assert [r["revid"] for r in rows] == [10, 11]


@pytest.mark.parametrize("field,value", [("parentid", 8), ("timestamp", "changed"), ("revid", 12)])
def test_wrong_revision_evidence_rejected(field, value):
    sample, response = metadata_fixture()
    response["query"]["pages"][0]["revisions"][1][field] = value
    with pytest.raises(ValueError):
        validate_metadata(sample, response)


def test_missing_raw_content_not_promoted():
    sample, response = metadata_fixture()
    del response["query"]["pages"][0]["revisions"][1]["slots"]["main"]["content"]
    with pytest.raises(ValueError):
        validate_metadata(sample, response)


def test_wrong_page_rejected():
    sample, response = metadata_fixture()
    response["query"]["pages"][0]["pageid"] = 8
    with pytest.raises(ValueError):
        validate_metadata(sample, response)


def test_hints_are_not_source_acceptance():
    assert review_hints([{"revid": 1, "comment": "expand body"}], []) == []
    hints = review_hints([], [{"revid": 2, "comment": "rv vandalism"}])
    assert hints[0]["location"] == "following"


def test_result_files_are_append_only(tmp_path):
    path = tmp_path / "new.json"
    write(path, {"ER": None})
    assert read(path) == {"ER": None}
    with pytest.raises(FileExistsError):
        write(path, {"ER": 0})


def test_exact_presence_is_not_a_cache_hit_or_alignment():
    old = [{"payload": "AB"}, {"payload": "CD"}]
    c = {"payload": "BC", "source_spans": [[0, 2]], "payload_sha256": sha("BC"),
         "input_tokens_with_special": 4}
    out = present_but_uncached("ABCD", old, [c, c])
    assert out["unique_input_tokens"] == 4
    assert len(out["occurrences"]) == 2
    assert not out["alignment_claim"]
    assert not out["theoretically_avoidable_claim"]


def sweep_fixture():
    rows = []
    for did in ("doc1", "doc2"):
        for method in METHODS:
            for target in (256, 304):
                rows.append({"document_id": did, "method": method, "target": target,
                             "language": "zh", "cohort": "primary", "status": "success",
                             "chunk_lengths": {"old": [300, 300], "new": [300, 300]},
                             "recompute_fraction": .2 if method == "recursive" else .6,
                             "workload": {"miss_input_tokens_estimated": 120,
                                          "full_new_input_tokens_estimated": 600}})
    return rows, {"sensitivity": {"targets": [256, 304], "length_ratio_gate": 1.15}}


def test_failed_config_excludes_document_from_whole_sweep_not_only_bad_score():
    rows, plan = sweep_fixture()
    rows[-1]["status"] = "failed"
    result = comparison_summary(rows, plan, "primary", "zh")
    assert result["sweep_common_document_ids"] == ["doc1"]
    assert result["sweep_excluded_document_ids"] == ["doc2"]
    assert result["matched_triples"] == 8


def test_matching_does_not_depend_on_recompute_score():
    rows, plan = sweep_fixture()
    first = comparison_summary(rows, plan, "primary", "zh")
    other = deepcopy(rows)
    for r in other:
        r["recompute_fraction"] = 1-r["recompute_fraction"]
    second = comparison_summary(other, plan, "primary", "zh")
    assert first["matched_triples"] == second["matched_triples"]
    assert [r["targets"] for r in first["all_triples"]] == [r["targets"] for r in second["all_triples"]]


def test_old_version_length_gate_cannot_be_ignored():
    rows, plan = sweep_fixture()
    for row in rows:
        if row["method"] == "recursive":
            row["chunk_lengths"]["old"] = [500]
    result = comparison_summary(rows, plan, "primary", "zh")
    assert result["matched_triples"] == 0


def test_empty_or_all_failed_inputs_remain_unscored():
    rows, plan = sweep_fixture()
    for row in rows:
        row["status"] = "failed"
    result = comparison_summary(rows, plan, "primary", "zh")
    assert result["matched_cdc_minus_recursive_range"] is None
    assert result["matched_triples"] == 0


def test_document_cluster_interval_is_deterministic_and_small_n_is_na():
    assert interval([.1, .2], 1) is None
    assert interval([.1, .2, .3], 5, 100) == interval([.1, .2, .3], 5, 100)
