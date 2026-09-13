import json
from copy import deepcopy
from pathlib import Path

import pytest
import supplement_sources
from dataset_pilot import digest, write_json
from review_server import SharedReviewStore, load_collection
from supplement_delivery import audited_review
from supplement_review import attention_verdict, bind_quotes, validate_ai_reviews
from supplement_sources import candidate_pool, rank_candidates


def packet(answerable=True):
    text = "The hall opens at nine. Tickets cost five."
    records = []
    for i in (1, 2):
        records.append({"id": f"q:v{i}", "document_id": "d", "query_id": "q", "version_id": str(i),
                        "source_type": "text", "canonical_sha256": digest(text), "source_sha256": digest(text),
                        "pdf_sha256": None, "page_images": [], "counterpart_id": f"q:v{3-i}",
                        "evidence": {"start": 0, "end": 22} if answerable else None,
                        "answerable": answerable, "evidence_sets": [[[0, 22], [23, 41]]] if answerable else [],
                        "absence_reason": None if answerable else "The source does not state a closing time."})
    return {"packet_id": "p", "records": records,
            "tasks": [{"id": f"q:v{i}:evidence", "record_id": f"q:v{i}", "kind": "evidence"} for i in (1, 2)]}


def body():
    return {"packet_id": "p", "mode": "ui_test", "task_id": "q:v1:evidence", "base_record_id": None,
            "decisions": {k: "yes" for k in ("source_match", "sufficiency", "answer_accuracy")},
            "confirmed": True, "inspected_text_sections": ["full"]}


def test_multi_part_evidence_survives_shared_export_and_rejects_tampered_import(tmp_path):
    store = SharedReviewStore(packet(), tmp_path / "a", "ui_test")
    saved = store.save(body())
    assert saved["evidence_sets"] == [[[0, 22], [23, 41]]]
    bundle = store.export()
    target = SharedReviewStore(packet(), tmp_path / "b", "ui_test")
    assert target.import_reviews(bundle)["added"] == 1
    tampered = deepcopy(bundle)
    tampered["reviews"][0]["evidence_sets"] = [[[0, 22]]]
    with pytest.raises(ValueError, match="原文不一致"):
        target.import_reviews(tampered)


def test_absence_is_empty_not_fake_evidence_and_needs_full_scope_for_yes(tmp_path):
    store = SharedReviewStore(packet(False), tmp_path, "ui_test")
    row = body()
    row["inspected_text_sections"] = ["evidence"]
    with pytest.raises(ValueError, match="展开全文"):
        store.save(row)
    row["decisions"]["sufficiency"] = "unsure"
    saved = store.save(row)
    assert saved["evidence"] is None and saved["evidence_sets"] == []
    assert saved["answerable"] is False and saved["status"] == "uncertain"
    assert saved["actor_type"] == "agent_ui_test"
    assert saved["G2_alignment_audit"] is False


def test_overall_answer_review_is_versioned_and_does_not_invent_legacy_judgments(tmp_path):
    store = SharedReviewStore(packet(), tmp_path, "ui_test")
    legacy = store.save(body())
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.json")}
    payload = {**body(), "review_format": "answer_check_v1", "decisions": {"answer_verdict": "yes"},
               "base_record_id": legacy["record_id"]}
    row = store.save(payload)
    assert row["schema"] == "local_review_event_v3"
    assert row["review_scope"] == "overall_answer_grounding_review"
    assert row["decisions"] == {"answer_verdict": "yes"}
    assert row["evidence_sets"] == packet()["records"][0]["evidence_sets"]
    assert row["actor_type"] == "agent_ui_test"
    assert not row["eligible_for_final_evaluation"] and not row["G2_alignment_audit"]
    assert all(p.read_bytes() == content for p, content in before.items())
    assert SharedReviewStore(packet(), tmp_path, "human").latest() == {}
    restored = SharedReviewStore(packet(), tmp_path, "ui_test")
    assert restored.latest()[row["task_id"]] == row


def test_overall_answer_review_still_requires_full_source_for_absence(tmp_path):
    store = SharedReviewStore(packet(False), tmp_path, "ui_test")
    payload = {**body(), "review_format": "answer_check_v1", "decisions": {"answer_verdict": "yes"},
               "inspected_text_sections": ["evidence"]}
    with pytest.raises(ValueError, match="展开全文"):
        store.save(payload)
    payload["decisions"]["answer_verdict"] = "unsure"
    row = store.save(payload)
    assert row["status"] == "uncertain"
    payload.update(base_record_id=row["record_id"], inspected_text_sections=["full"])
    payload["decisions"]["answer_verdict"] = "yes"
    assert store.save(payload)["status"] == "checked"


@pytest.mark.parametrize("changes", [
    {"review_format": "unknown"},
    {"review_format": "legacy_fields_v1"},
    {"decisions": {"answer_verdict": "yes", "source_match": "yes"}},
    {"decisions": {"answer_verdict": "approved"}},
])
def test_overall_review_rejects_ambiguous_or_mixed_field_contracts(tmp_path, changes):
    store = SharedReviewStore(packet(), tmp_path, "ui_test")
    payload = {**body(), "review_format": "answer_check_v1", "decisions": {"answer_verdict": "yes"}}
    with pytest.raises(ValueError):
        store.save({**payload, **changes})
    assert store.latest() == {}


def test_overall_review_backup_preserves_format_and_rejects_changed_provenance(tmp_path):
    store = SharedReviewStore(packet(), tmp_path / "before", "ui_test")
    store.save({**body(), "review_format": "answer_check_v1", "decisions": {"answer_verdict": "issue"}})
    bundle = store.export()
    target = SharedReviewStore(packet(), tmp_path / "after", "ui_test")
    assert target.import_reviews(bundle)["added"] == 1
    restored = next(iter(target.latest().values()))
    assert restored["review_format"] == "answer_check_v1"
    assert restored["status"] == "needs_followup"
    assert target.import_reviews(bundle)["unchanged"] == 1
    for key, value in (("schema", "local_review_event_v2"), ("review_scope", "source_approved"),
                       ("review_format", "legacy_fields_v1")):
        tampered = deepcopy(bundle)
        tampered["reviews"][0][key] = value
        with pytest.raises(ValueError):
            target.import_reviews(tampered)


def test_collection_keeps_batches_and_existing_store_separate(tmp_path):
    folder = tmp_path / "collection"
    folder.mkdir()
    for n in (1, 2):
        current = packet()
        current["packet_id"] = f"p{n}"
        (folder / f"batch-{n:03d}").mkdir()
        write_json(folder / f"batch-{n:03d}" / "packet.json", current)
    write_json(folder / "collection.json", {"batches": [
        {"directory": f"batch-{n:03d}", "packet_id": f"p{n}"} for n in (1, 2)]})
    write_json(folder / "manifest.json", {"status": "success", "output_sha256": {
        str(p.relative_to(folder)): digest(p.read_bytes()) for p in folder.rglob("*.json")}})
    state = tmp_path / "state"
    old = SharedReviewStore(packet(), state, "ui_test")
    routes = load_collection(folder, state, "ui_test", old)
    routes["/supplement/batch-001/"][1].save({**body(), "packet_id": "p1"})
    assert not routes["/supplement/batch-002/"][1].export()["reviews"]
    assert not old.export()["reviews"]
    (folder / "batch-002/packet.json").write_text("{}")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_collection(folder, state, "ui_test", old)


def test_history_candidates_require_adjacent_parent_and_keep_exclusions():
    sample = {"language": "en", "title": "Example", "article_order": 0}
    page = {"pageid": 1, "title": "Example", "revisions": [
        {"revid": 1, "parentid": 0, "size": 5000},
        {"revid": 2, "parentid": 1, "size": 25000, "comment": "Expanded history"},
        {"revid": 3, "parentid": 2, "size": 5000, "comment": "Reverted vandalism"},
        {"revid": 4, "parentid": 99, "size": 7000}]}
    rows = candidate_pool(sample, page, {"min_raw_bytes": 3000, "max_raw_bytes": 250000})
    assert len(rows) == 2
    assert rank_candidates(rows, "extreme")[0]["new_revision"] == 2
    assert rows[1]["metadata_exclusion"] == "revert_or_disruption_hint"


def test_following_quick_revert_is_a_source_screen_not_a_method_result():
    sample = {"language": "en", "title": "Example", "article_order": 0}
    page = {"pageid": 1, "title": "Example", "revisions": [
        {"revid": 1, "parentid": 0, "size": 20000, "timestamp": "2020-01-01T00:00:00Z"},
        {"revid": 2, "parentid": 1, "size": 4000, "timestamp": "2020-01-01T01:00:00Z"},
        {"revid": 3, "parentid": 2, "size": 20000, "timestamp": "2020-01-01T01:00:30Z", "comment": "Reverted edits"}]}
    plan = {"min_raw_bytes": 3000, "max_raw_bytes": 250000, "exclude_followed_by_revert_within_seconds": 86400}
    rows = candidate_pool(sample, page, plan)
    assert rows[0]["metadata_exclusion"] == "followed_by_revert_hint"
    assert not rank_candidates(rows, "extreme")
    page["revisions"][-1]["comment"] = "Removed duplicated introduction"
    assert candidate_pool(sample, page, plan)[0]["metadata_exclusion"] is None
    page["revisions"][-1]["comment"] = "rv to last stable version"
    plan["revert_shorthand_filter"] = True
    assert candidate_pool(sample, page, plan)[0]["metadata_exclusion"] == "followed_by_revert_hint"


def test_history_reuses_only_hash_bound_cache(tmp_path, monkeypatch):
    raw = tmp_path / "new" / "en"
    cache = tmp_path / "cache"
    cached = cache / "en" / "history-00-0-0.json"
    cached.parent.mkdir(parents=True)
    payload = {"query": {"pages": [{"pageid": 7, "title": "X", "revisions": []}]}}
    cached.write_text(json.dumps(payload))
    plan = {
        "history_windows": [{"direction": "older", "limit": 1}],
        "history_cache_directory": str(cache),
        "_history_cache_sha256": {str(cached): digest(cached.read_bytes())},
    }
    monkeypatch.setattr(
        supplement_sources,
        "fetch",
        lambda language, params, destination: json.loads(Path(destination).read_text()),
    )
    sample = {"language": "en", "title": "X", "article_order": 0}
    assert supplement_sources.history(sample, plan, raw)["pageid"] == 7
    plan["_history_cache_sha256"][str(cached)] = "bad"
    with pytest.raises(ValueError, match="history cache hash mismatch"):
        supplement_sources.history(sample, plan, raw)


def test_quote_binding_preserves_unicode_conjunction_and_all_exact_alternatives():
    text = "😀甲。甲。中间。乙。"
    assert bind_quotes(text, [["甲。", "乙。"]]) == [[[1, 3], [8, 10]], [[3, 5], [8, 10]]]
    assert bind_quotes(text, []) == []
    with pytest.raises(ValueError, match="missing"):
        bind_quotes(text, [["丙。"]])


def test_ai_reviews_cannot_fill_missing_versions_or_claim_human_gold():
    label = {"verdict": "accept", "decisions": {key: "yes" for key in (
        "source_match", "sufficiency", "answer_accuracy")}, "reason_zh": "依据支持。"}
    row = {"question_id": "q", "actor_type": "ai_reviewer", "human_gold": False,
           "labels": {"old": deepcopy(label), "new": deepcopy(label)},
           **{key: {"verdict": "accept", "reason_zh": "已按原文检查。"} for key in (
               "source_scope", "answer_state", "edit_relatedness")}}
    assert validate_ai_reviews([{"id": "q"}], [row])["q"] == row
    disputed = {**row, "source_disagreement": {"verdict": "uncertain", "reason_zh": "初筛与复核不同。"}}
    assert attention_verdict(disputed) == "uncertain"
    missing = deepcopy(row)
    del missing["labels"]["old"]
    with pytest.raises(ValueError, match="Both versions"):
        validate_ai_reviews([{"id": "q"}], [missing])
    with pytest.raises(ValueError, match="human gold"):
        validate_ai_reviews([{"id": "q"}], [{**row, "human_gold": True}])
    inconsistent = deepcopy(row)
    inconsistent["labels"]["old"]["decisions"]["sufficiency"] = "issue"
    with pytest.raises(ValueError, match="conflicts"):
        validate_ai_reviews([{"id": "q"}], [inconsistent])


def test_independent_review_cannot_be_reused_for_changed_questions_or_source(tmp_path):
    questions = [{"id": "q", "case_id": "d-1-2", "source_sha256": ["old", "new"]}]
    source = tmp_path / "source.json"
    write_json(source, {"id": "d-1-2", "source_sha256": ["old", "new"]})
    review_input = tmp_path / "input.json"
    write_json(review_input, {"questions": questions, "source_files": [
        {"path": str(source), "sha256": digest(source.read_bytes())}]})
    label = {"verdict": "accept", "decisions": {k: "yes" for k in (
        "source_match", "sufficiency", "answer_accuracy")}, "reason_zh": "支持"}
    item = {"question_id": "q", "actor_type": "ai_reviewer", "human_gold": False,
            "labels": {s: deepcopy(label) for s in ("old", "new")},
            **{k: {"verdict": "accept", "reason_zh": "符合"} for k in (
                "source_scope", "answer_state", "edit_relatedness")}}
    review_output = tmp_path / "output.json"
    write_json(review_output, {"input_sha256": digest(review_input.read_bytes()),
                              "reviewer_model_requested": "gpt-5.6-luna", "items": [item]})
    entry = {"review_input": str(review_input), "review_output": str(review_output)}
    assert audited_review(entry, questions) == [item]
    with pytest.raises(ValueError, match="different question"):
        audited_review(entry, [{**questions[0], "query_text": "changed question"}])
    source.write_text("{}")
    with pytest.raises(ValueError, match="source artifact changed"):
        audited_review(entry, questions)


@pytest.mark.parametrize("retain_seeds", [False, True])
def test_acquisition_retains_seed_cohort_and_can_promote_fetched_quota_alternatives(tmp_path, monkeypatch, retain_seeds):
    (tmp_path / "configs").mkdir()
    token = tmp_path / "tokenizer.json"
    token.write_text("fixture")
    write_json(tmp_path / "configs/wikipedia_bilingual_001.json", {"tokenizer": {
        "path": "tokenizer.json", "sha256": digest(token.read_bytes())}})
    monkeypatch.setattr(supplement_sources, "Tokenizer", type("Tokenizer", (), {"from_file": lambda p: None}))
    monkeypatch.setattr(supplement_sources, "TokenMeter", lambda t: None)
    monkeypatch.setattr(supplement_sources, "history", lambda sample, plan, raw: {
        "pageid": sample["article_order"], "title": sample["title"], "revisions": [
            {"revid": sample["article_order"] * 10, "parentid": 0, "size": 5000},
            {"revid": sample["article_order"] * 10 + 1, "parentid": sample["article_order"] * 10, "size": 5100}]})
    def fake_pair(candidate, raw, meter, minimum, fetcher):
        for rid in (candidate["old_revision"], candidate["new_revision"]):
            write_json(raw / f"{rid}-parse.json", {"parse": {"text": "no math"}})
        return {**candidate, "id": str(candidate["page_id"]), "document_id": str(candidate["page_id"]),
                "old_text": "old", "new_text": "new", "source_tokens": [1100, 1101], "exclusion_reason": None}
    monkeypatch.setattr(supplement_sources, "load_pair", fake_pair)
    monkeypatch.setattr(supplement_sources, "edit_profile", lambda a, b: {"size_band": "small"})
    plan = {"raw_directory": "raw", "samples": [{"language": "en", "title": str(i), "article_order": i,
            "topic_group": str(i)} for i in (1, 2)], "excluded_document_ids": [], "excluded_topic_groups": [],
            "min_raw_bytes": 3000, "max_raw_bytes": 250000, "max_pairs_per_article": 8,
            "max_pairs_per_language": 100, "min_source_tokens": 1024, "max_source_tokens": 20000,
            "target_per_language": 2, "target_per_language_band": 1, "band_order": ["extreme"],
            "fill_total_after_band_search": True}
    if retain_seeds:
        plan["seed_case_files"] = []
        for i in (1, 2):
            name = f"seed-{i}.json"
            write_json(tmp_path / name, {"language": "en", "old_revision": i * 10, "new_revision": i * 10 + 1})
            plan["seed_case_files"].append(name)
    output = tmp_path / "output"
    output.mkdir()
    cases, selected, failures = supplement_sources.acquire_language("en", tmp_path, plan, output)
    assert selected == ["1", "2"] and not failures
    assert len(cases) == 2 and all(c["selected_provisional"] for c in cases)
    assert cases[1].get("promoted_from_quota_alternative", False) is (not retain_seeds)
