"""Resume integrity and rate-limit contracts without making any network requests."""

import urllib.error
from pathlib import Path

import pytest
from basic_validation import sha, write
from resume_basic_validation import PacedFetch, child, retry_delay, seed_cache


@pytest.mark.parametrize("relative", ["../outside", "/tmp/absolute", "raw/../../bad", "."])
def test_rejects_unsafe_artifact_paths(tmp_path, relative):
    with pytest.raises(ValueError, match="Unsafe"):
        child(tmp_path, relative)


def test_rejects_symlink_escape(tmp_path):
    (tmp_path/"link").symlink_to(tmp_path.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="Unsafe"):
        child(tmp_path, "link/outside")


def make_previous(tmp_path):
    previous = tmp_path/"previous"
    previous.mkdir()
    asset = previous/"raw_snapshots/zh/1-parse.json"
    asset.parent.mkdir(parents=True)
    asset.write_text('{"original": true}\n')
    cases = previous/"restored_cases.json"
    write(cases, {"cases": [{"assets_sha256": {"runs/old/raw_snapshots/zh/1-parse.json": sha(asset.read_bytes())}}]})
    manifest = previous/"manifest.json"
    write(manifest, {"status": "checks_completed", "output_sha256": {"restored_cases.json": sha(cases.read_bytes())}})
    return previous, sha(manifest.read_bytes())


def test_verified_cache_is_reused_byte_for_byte(tmp_path):
    previous, expected = make_previous(tmp_path)
    result = seed_cache(previous, expected, tmp_path/"next")
    assert len(result["verified_copied_assets"]) == 1
    assert (previous/"raw_snapshots/zh/1-parse.json").read_bytes() == (tmp_path/"next/raw_snapshots/zh/1-parse.json").read_bytes()


@pytest.mark.parametrize("target", ["manifest.json", "restored_cases.json", "raw_snapshots/zh/1-parse.json"])
def test_resume_rejects_tampered_artifacts(tmp_path, target):
    previous, expected = make_previous(tmp_path)
    with (previous/target).open("a") as handle:
        handle.write(" ")
    with pytest.raises(ValueError, match="hash mismatch"):
        seed_cache(previous, expected, tmp_path/"next")


@pytest.mark.parametrize("header,expected", [(None, 120), ("30", 120), ("240", 240), ("nan", 120), ("garbage", 120)])
def test_retry_after_has_conservative_bounded_interpretation(header, expected):
    assert retry_delay(header) == expected


def test_long_retry_after_is_not_shortened_or_retried(tmp_path):
    calls, sleeps = [], []
    def fetcher(*args):
        calls.append(args)
        raise urllib.error.HTTPError("https://example.invalid", 429, "limited", {"Retry-After": "3600"}, None)
    paced = PacedFetch(fetcher, sleeper=sleeps.append)
    with pytest.raises(urllib.error.HTTPError):
        paced("zh", {}, tmp_path/"a.json")
    with pytest.raises(RuntimeError, match="global_transport"):
        paced("en", {}, tmp_path/"b.json")
    assert len(calls) == 1
    assert sleeps == [8]
    assert paced.events[0]["retry_after"] == "3600"


def test_single_global_retry_budget_and_recorded_delay(tmp_path):
    calls, sleeps = [], []
    def fetcher(*args):
        calls.append(args)
        if len(calls) <= 2:
            raise urllib.error.HTTPError("https://example.invalid", 429, "limited", {}, None)
    paced = PacedFetch(fetcher, sleeper=sleeps.append)
    with pytest.raises(urllib.error.HTTPError):
        paced("zh", {}, tmp_path/"a.json")
    assert len(calls) == 2
    assert sleeps == [8, 120, 8]
    assert paced.blocked
    assert [e["will_retry"] for e in paced.events] == [True, False]


def test_cached_snapshot_never_triggers_network_or_delay(tmp_path):
    path = tmp_path/"cached.json"
    write(path, {"cached": True})
    def forbidden(*args):
        raise AssertionError("No network or sleeping for verified cached input")
    paced = PacedFetch(forbidden, sleeper=forbidden)
    assert paced("zh", {}, path) == {"cached": True}
    assert paced.events == []


def test_nonretryable_404_does_not_block_other_documents(tmp_path):
    def fetcher(*args):
        raise urllib.error.HTTPError("https://example.invalid", 404, "missing", {}, None)
    paced = PacedFetch(fetcher, sleeper=lambda _: None)
    with pytest.raises(urllib.error.HTTPError):
        paced("zh", {}, tmp_path/"missing.json")
    assert paced.blocked is None


def test_successful_request_is_paced_and_recorded(tmp_path):
    sleeps = []
    paced = PacedFetch(lambda *args: {"ok": True}, sleeper=sleeps.append)
    assert paced("en", {}, Path(tmp_path)/"new.json") == {"ok": True}
    assert sleeps == [8]
    assert paced.events[0]["status"] == "success"
