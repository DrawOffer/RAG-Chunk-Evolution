from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from chunking_pilot import TokenMeter, build, chunk_text, compare_payloads, validate_chunks
from dataset_pilot import read_json, write_json
from tokenizers import Tokenizer


class CharacterMeter:
    def encode(self, text, special=False):
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])

    def count(self, text, special=False):
        return len(text) + (2 if special and text else 0)


def test_prefix_insertion_and_single_character_edit_have_hand_computed_costs():
    meter = CharacterMeter()
    old = chunk_text("ABCDEFGHIJKL", meter, "fixed", 4)
    new = chunk_text("XABCDEFGHIJKL", meter, "fixed", 4)
    assert [c["payload"] for c in old] == ["ABCD", "EFGH", "IJKL"]
    assert [c["payload"] for c in new] == ["XABC", "DEFG", "HIJK", "L"]
    result = compare_payloads(old, new)
    assert result["reusable_new_occurrences"] == 0
    assert result["miss_input_tokens_estimated"] == 13 + 4 * 2
    replaced = chunk_text("ABCZEFGHIJKL", meter, "fixed", 4)
    result = compare_payloads(old, replaced)
    assert result["reusable_new_occurrences"] == 2
    assert result["miss_input_tokens_estimated"] == 6


def test_identical_move_delete_and_duplicate_payloads():
    meter = CharacterMeter()
    old = chunk_text("AAAABBBB", meter, "fixed", 4)
    for text in ("AAAABBBB", "BBBBAAAA", "AAAA"):
        result = compare_payloads(old, chunk_text(text, meter, "fixed", 4))
        assert result["miss_input_tokens_estimated"] == 0
    repeated = chunk_text("CCCCCCCC", meter, "fixed", 4)
    result = compare_payloads(old, repeated)
    assert result["cache_miss_occurrences"] == 2
    assert result["unique_miss_payloads"] == 1
    assert result["miss_input_tokens_estimated"] == 6
    assert [c["compute_once_here"] for c in repeated] == [True, False]
    reused = chunk_text("AAAAAAAA", meter, "fixed", 4)
    assert compare_payloads(old, reused)["reusable_new_occurrences"] == 2
    assert all(c["old_matching_indices"] == [0] for c in reused)


def test_whitespace_changes_are_not_normalized_for_reuse():
    meter = CharacterMeter()
    old = chunk_text("A B", meter, "fixed", 8)
    new = chunk_text("A  B", meter, "fixed", 8)
    assert compare_payloads(old, new)["unique_miss_payloads"] == 1


def test_recursive_prefers_paragraph_and_sentence_boundaries():
    meter = CharacterMeter()
    assert [c["payload"] for c in chunk_text("AAAA\n\nBBBB\n\nCCCC", meter, "recursive", 8)] == [
        "AAAA\n\n",
        "BBBB\n\n",
        "CCCC",
    ]
    assert [c["payload"] for c in chunk_text("AAA. BBB. CCC.", meter, "recursive", 9)] == [
        "AAA. ",
        "BBB. CCC.",
    ]


@pytest.mark.parametrize("method", ["fixed", "recursive"])
def test_empty_input_and_unbroken_long_unicode_text(method):
    meter = CharacterMeter()
    assert chunk_text("", meter, method, 4) == []
    text = "😀中é\n\n" * 5 + "ZZZZZZZZ"
    chunks = chunk_text(text, meter, method, 4)
    assert "".join(c["payload"] for c in chunks) == text
    result = compare_payloads([], [])
    assert result["saved_input_fraction"] is None
    assert result["saved_input_fraction_na_reason"] == "no_new_input_tokens"


def test_partition_validation_rejects_gaps_and_fabricated_payload():
    meter = CharacterMeter()
    chunks = chunk_text("ABCDEFGH", meter, "fixed", 4)
    broken = deepcopy(chunks)
    broken[1]["source_spans"] = [[5, 8]]
    with pytest.raises(ValueError, match="omit"):
        validate_chunks("ABCDEFGH", broken, meter, 4)
    broken = deepcopy(chunks)
    broken[0]["payload"] = "OTHER"
    with pytest.raises(ValueError, match="exact source slice"):
        validate_chunks("ABCDEFGH", broken, meter, 4)


@pytest.mark.parametrize("method", ["fixed", "recursive"])
def test_real_tokenizer_unicode_offsets_and_exact_512_limit(method):
    path = Path(".cache/tokenizers/bge-m3.json")
    if not path.exists():
        pytest.skip("Fetch the pinned tokenizer to run the real-tokenizer integration check")
    meter = TokenMeter(Tokenizer.from_file(str(path)))
    text = (
        "  中文 😀 café e\u0301 ligature ﬁ.\n\nA sentence with [MATH] and hyphen-words. " * 100
    ) + "\n  "
    chunks = chunk_text(text, meter, method, 512)
    assert "".join(c["payload"] for c in chunks) == text
    assert all(c["content_tokens"] <= 512 for c in chunks)
    assert all(c["input_tokens_with_special"] == c["content_tokens"] + 2 for c in chunks)
    assert compare_payloads(chunks, deepcopy(chunks))["miss_input_tokens_estimated"] == 0


def test_html_escapes_source_and_retains_placeholder_like_words(tmp_path):
    from chunking_review import render

    chunks = chunk_text("<script>alert('CARDS')</script>", CharacterMeter(), "fixed", 100)
    new = deepcopy(chunks)
    comparison = compare_payloads(chunks, new)
    records = [
        {
            "document_id": "example",
            "method": "fixed",
            "version_id": v,
            "chunks": c,
            "source_url": "https://example.org",
        }
        for v, c in (("1", chunks), ("2", new))
    ]
    target = tmp_path / "review.html"
    render(
        records,
        {
            "successful_partitions": 2,
            "failures": [],
            "comparisons": [{"document_id": "example", "method": "fixed", **comparison}],
        },
        target,
    )
    result = target.read_text()
    assert "&lt;script&gt;alert(&#x27;CARDS&#x27;)&lt;/script&gt;" in result
    assert "<script>alert" not in result


def test_runner_retains_input_failure_and_refuses_to_overwrite(tmp_path):
    config = read_json(Path("configs/chunking_pilot_001.json"))
    config_path = tmp_path / "config.json"
    write_json(config_path, config)
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "smoke_documents.jsonl").write_text("tampered\n")
    output = tmp_path / "run"
    with pytest.raises(ValueError, match="Frozen input hash mismatch"):
        build(Path.cwd(), config_path, pack, output)
    manifest = read_json(output / "manifest.json")
    assert manifest["status"] == "failed"
    before = (output / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        build(Path.cwd(), config_path, pack, output)
    assert (output / "manifest.json").read_bytes() == before
