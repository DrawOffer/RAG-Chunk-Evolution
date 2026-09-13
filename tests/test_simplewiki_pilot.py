"""Protect source fidelity, complete displayed edits, and separate human provenance."""

import json
from copy import deepcopy

import pytest
from dataset_pilot import digest
from review_server import ReviewStore
from simplewiki_pilot import WIKI_END_SECTIONS, canonical, change_groups, evidence_span


def test_prose_keeps_link_text_and_unicode_but_excludes_non_prose():
    text, _ = (
        canonical("""<div class="mw-parser-output"><figure><figcaption>IMAGE</figcaption></figure>
    <p>A <a href="/x">bicycle</a> &amp; 🚲.<sup>1</sup></p>
    <div class="mw-heading"><h2>Types</h2><span class="mw-editsection">EDIT</span></div>
    <ul><li>Small bikes</li><li>Large bikes</li></ul><table><tr><td>TABLE</td></tr></table>
    <h2>References</h2><ol><li>REFERENCE</li></ol></div>""")
    )
    assert text == "A bicycle & 🚲.\n\nTypes\n\nSmall bikes\n\nLarge bikes"


def test_prose_stops_at_singular_external_link_heading():
    html = '<div class="mw-parser-output"><p>Body</p><h2>External link</h2><p>Site</p></div>'
    text, _ = canonical(html)
    assert text == "Body"


def test_prose_excludes_broken_media_template_placeholders_and_citation_errors():
    html = """<div class="mw-parser-output"><p>Lead
    <span typeof="mw:Error mw:File"><span>File:broken.jpg</span></span>
    <a class="new" title="Template:IPA-all">Template:IPA-all</a> tail.</p>
    <p><span class="cs1-visible-error citation-comment">Missing title</span>Body</p></div>"""
    text, _ = canonical(html, WIKI_END_SECTIONS)
    assert text == "Lead tail.\n\nBody"


@pytest.mark.parametrize(
    "heading",
    (
        "來源", "来源", "注解及資料來源", "注解及资料来源",
        "註解及資料來源", "註解及资料来源", "延伸閱讀", "延伸阅读",
        "書籍", "书籍",
    ),
)
def test_wiki_prose_stops_at_additional_chinese_source_headings(heading):
    html = f'<div class="mw-parser-output"><p>正文</p><h2>{heading}</h2><p>书目</p></div>'
    text, _ = canonical(html, WIKI_END_SECTIONS)
    assert text == "正文"


@pytest.mark.parametrize(
    "old,new",
    [
        ("A 🚲 bicycle has two wheels.", "A 🚲 small bicycle has two wheels."),
        ("Word deleted.\n\nKeep this.", "Word.\n\nKeep this."),
        ("x " * 100 + "old " + "y " * 100, "x " * 100 + "new " + "y " * 100 + "end"),
        ("abc", ""),
        ("", "abc"),
        ("unchanged", "unchanged"),
    ],
)
def test_displayed_edits_cover_entire_difference_without_rewriting_source(old, new):
    groups = change_groups(old, new, context=10)
    changes = [c for g in groups for c in g["changes"]]
    # Independently apply all displayed changes to the old source: none can be hidden/lost.
    recovered = old
    for c in reversed(changes):
        recovered = (
            recovered[: c["old_start"]]
            + new[c["new_start"] : c["new_end"]]
            + recovered[c["old_end"] :]
        )
    assert recovered == new
    for g in groups:
        for c in g["changes"]:
            assert g["old_start"] <= c["old_start"] <= c["old_end"] <= g["old_end"]
            assert g["new_start"] <= c["new_start"] <= c["new_end"] <= g["new_end"]


def test_evidence_keeps_subject_and_rejects_ambiguous_anchor():
    text = "Introduction.\n\nIts wheels are equal in size. This helps.\n\nEnd."
    s = evidence_span(text, "equal in size")
    assert text[s["start"] : s["end"]] == "Its wheels are equal in size. This helps."
    with pytest.raises(ValueError):
        evidence_span("same same", "same")
    with pytest.raises(ValueError):
        evidence_span(text, "missing")


def text_packet():
    return {
        "packet_id": "wiki-new",
        "tasks": [{"id": "d:v2:revision", "kind": "revision", "record_id": "d:v2"}],
        "records": [
            {
                "id": f"d:v{n}",
                "document_id": "d",
                "version_id": str(n),
                "canonical_sha256": f"source-{n}",
                "source_sha256": f"raw-{n}",
                "source_type": "text",
                "counterpart_id": f"d:v{3 - n}",
                "pdf_sha256": None,
                "page_images": [],
            }
            for n in (1, 2)
        ],
    }


def test_revision_feedback_pins_both_sources_and_never_counts_as_alignment_gold(tmp_path):
    packet = text_packet()
    store = ReviewStore(packet, tmp_path, "ui_test")
    body = {
        "packet_id": "wiki-new",
        "task_id": "d:v2:revision",
        "mode": "ui_test",
        "reviewer": "qa",
        "decisions": {"change_match": "yes", "context_sufficient": "unsure", "readable": "issue"},
        "confirmed": True,
        "inspected_pages": [],
        "inspected_text_sections": ["changes"],
    }
    row = store.save(body)
    assert row["canonical_sha256"] == "source-2"
    assert row["counterpart_canonical_sha256"] == "source-1"
    assert row["status"] == "needs_followup"
    assert not row["G2_alignment_audit"] and not row["eligible_for_final_evaluation"]
    assert row["actor_type"] == "agent_ui_test"
    assert ReviewStore(packet, tmp_path, "human").latest("qa") == {}
    with pytest.raises(ValueError):
        ReviewStore(packet, tmp_path, "human").import_reviews(store.export("qa"))
    wrong = deepcopy(body)
    wrong["packet_id"] = "old-paper-packet"
    with pytest.raises(ValueError):
        store.save(wrong)
    wrong = deepcopy(body)
    wrong["inspected_pages"] = [1]
    with pytest.raises(ValueError):
        store.save(wrong)


def test_frontend_refresh_keeps_text_materials_and_packet_identity(tmp_path):
    from review_frontend import build

    packet = text_packet()
    source = tmp_path / "source"
    source.mkdir()
    for r in packet["records"]:
        r["source_file"] = r["id"].replace(":", "-") + ".txt"
        (source / r["source_file"]).write_text("Frozen text 🚲")
    (source / "packet.json").write_text(json.dumps(packet))
    (source / "summary.json").write_text("{}")
    (source / "manifest.json").write_text(
        json.dumps(
            {
                "status": "success",
                "output_sha256": {
                    p.name: digest(p.read_bytes()) for p in source.iterdir() if p.is_file()
                },
            }
        )
    )
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("<title>UI</title>")
    output = tmp_path / "output"
    build(source, frontend, output)
    for p in source.iterdir():
        if p.name != "manifest.json":
            assert (output / p.name).read_bytes() == p.read_bytes()
    with pytest.raises(FileExistsError):
        build(source, frontend, output)
