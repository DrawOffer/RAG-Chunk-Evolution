"""Language provenance, unsupported attribution, and version-specific evidence contracts."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import simplewiki_pilot as wiki
from dataset_pilot import digest


@pytest.mark.parametrize(
    "old,new",
    [
        ("车轮是红色。下一句不变。", "车轮是蓝色。下一句不变。"),
        ("🚲車輪。Latin name.", "🚲新車輪。Latin new name."),
        ("一段文字。\n\n另一段。", "另一段。\n\n一段文字。"),
    ],
)
def test_chinese_edits_reconstruct_source_without_highlighting_whole_sentence(old, new):
    changes = [c for g in wiki.change_groups(old, new, cjk=True) for c in g["changes"]]
    result = old
    for c in reversed(changes):
        result = (
            result[: c["old_start"]] + new[c["new_start"] : c["new_end"]] + result[c["old_end"] :]
        )
    assert result == new
    if "红色" in old:
        assert [
            (old[c["old_start"] : c["old_end"]], new[c["new_start"] : c["new_end"]])
            for c in changes
        ] == [("红", "蓝")]


def test_chinese_reference_sections_and_explicit_evidence_keep_exact_codepoints():
    html = '<div class="mw-parser-output"><p>甲🚲。乙。</p><h2>參考資料</h2><p>不應納入</p></div>'
    text, _ = wiki.canonical(html, wiki.WIKI_END_SECTIONS)
    assert text == "甲🚲。乙。"
    span = wiki.evidence_span(text, "甲🚲", "乙。")
    assert text[span["start"] : span["end"]] == text
    with pytest.raises(ValueError):
        wiki.evidence_span(text, "乙。", "甲🚲")


@pytest.fixture
def materials(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    (root / "docs").mkdir()
    (root / "docs/research_protocol.md").write_text("# 实验协议 v0.5\n")
    (root / "docs/metric_definitions.md").write_text("v0.2")
    (root / "tokenizer.json").write_text("fixture")
    repo = Path(__file__).resolve().parents[1]
    (root / "scripts").mkdir()
    for name in [
        "simplewiki_pilot",
        "review_workbench",
        "core_metrics",
        "chunking_pilot",
        "dataset_pilot",
    ]:
        (root / f"scripts/{name}.py").write_bytes((repo / f"scripts/{name}.py").read_bytes())
    monkeypatch.setattr(wiki, "Tokenizer", SimpleNamespace(from_file=lambda _: None))
    monkeypatch.setattr(wiki, "TokenMeter", lambda _: None)
    monkeypatch.setattr(wiki, "git_state", lambda _: {})
    monkeypatch.setattr(
        wiki,
        "offset_audit",
        lambda doc, _: {
            "source_tokens": 1200,
            "formal_attribution_available": False,
            "na_reason": "source:overlapping_or_unordered_offsets",
        },
    )
    config = {
        "protocol_version": "v0.5",
        "cohort": "development_readability_only",
        "require_formal_attribution": False,
        "min_source_tokens": 1024,
        "tokenizer": {"path": "tokenizer.json", "sha256": digest(b"fixture")},
        "license": {},
        "input_sha256": {},
        "collections": {},
        "samples": [],
    }
    # Deliberately reuse numeric page/revision IDs on two distinct Wiki sites.
    for lang, title in [("zh", "测试"), ("en", "Example")]:
        (root / lang).mkdir()
        collection = {
            "revisions_file": f"{lang}/revisions.json",
            "raw_dir": lang,
            "language": lang,
            "site_name": lang,
            "hostname": f"{lang}.wikipedia.org",
        }
        config["collections"][lang + "wiki"] = collection
        revisions = []
        for rid, answer in [(1, "Alpha"), (2, "Beta")]:
            revisions.append(
                {
                    "revid": rid,
                    "parentid": rid - 1,
                    "timestamp": "2026-01-01T00:00:00Z",
                    "slots": {"main": {"content": title + answer}},
                }
            )
            (root / lang / f"{rid}-parse.json").write_text(
                json.dumps(
                    {
                        "parse": {
                            "pageid": 10,
                            "revid": rid,
                            "text": f'<div class="mw-parser-output"><p>{title}: {answer}.</p></div>',
                        }
                    }
                )
            )
        (root / lang / "revisions.json").write_text(
            json.dumps(
                {"query": {"pages": [{"pageid": 10, "title": title, "revisions": revisions}]}}
            )
        )
        config["samples"].append(
            {
                "wiki": lang + "wiki",
                "page_id": 10,
                "title": title,
                "topic": title,
                "topic_group": "example",
                "old_revision": 1,
                "new_revision": 2,
                "query_text": "Who?",
                "question_zh": "谁？",
                "answer_draft": "Alpha",
                "answer_zh": "甲",
                "evidence_anchor": "Alpha",
                "reading_hint": "",
                "version_answers": {
                    "2": {"answer_draft": "Beta", "answer_zh": "乙", "evidence_anchor": "Beta"}
                },
                "edit_description": "Replace a name",
                "edit_tags": ["rewrite"],
                "answer_relation": "changed",
            }
        )
        for path in (root / lang).iterdir():
            config["input_sha256"][str(path.relative_to(root))] = digest(path.read_bytes())
    return root, config


def run_build(root, config, output):
    path = root / "config.json"
    path.write_text(json.dumps(config))
    return wiki.build(root, path, output)


def test_two_languages_keep_distinct_identities_answers_and_explicit_na(materials, tmp_path):
    root, config = materials
    result = run_build(root, config, tmp_path / "out")
    assert result["documents"] == 2 and result["tasks"] == 6
    assert not result["formal_comparison_eligible"]
    packet = json.loads((tmp_path / "out/packet.json").read_text())
    assert packet["document_order"] == ["zhwiki-10", "enwiki-10"]
    assert len({r["id"] for r in packet["records"]}) == 4
    for row in packet["records"]:
        assert f"https://{row['language']}.wikipedia.org/" in row["source_url"]
        answer = "Alpha" if row["version_id"] == "1" else "Beta"
        assert row["answer_draft"] == answer
        assert answer in row["text"][row["evidence"]["start"] : row["evidence"]["end"]]
        assert row["metric_readiness"] == "attribution_NA"
        assert row["annotation_provenance"] == "agent_draft_not_human_gold"


@pytest.mark.parametrize(
    "problem",
    ["cohort", "required_offsets", "protocol", "unhashed_metadata", "wrong_page", "nonadjacent"],
)
def test_rejects_unverified_or_ineligible_materials(materials, tmp_path, problem):
    root, config = materials
    if problem == "cohort":
        config["cohort"] = "formal_comparison"
    elif problem == "required_offsets":
        config["require_formal_attribution"] = True
    elif problem == "protocol":
        config["protocol_version"] = "v0.4"
    elif problem == "unhashed_metadata":
        del config["input_sha256"]["zh/revisions.json"]
    elif problem == "wrong_page":
        config["samples"][0]["page_id"] = 99
    elif problem == "nonadjacent":
        path = root / "zh/revisions.json"
        obj = json.loads(path.read_text())
        obj["query"]["pages"][0]["revisions"][1]["parentid"] = 0
        path.write_text(json.dumps(obj))
        config["input_sha256"]["zh/revisions.json"] = digest(path.read_bytes())
    with pytest.raises(ValueError):
        run_build(root, config, tmp_path / "out")
    assert json.loads((tmp_path / "out/manifest.json").read_text())["status"] == "failed"
