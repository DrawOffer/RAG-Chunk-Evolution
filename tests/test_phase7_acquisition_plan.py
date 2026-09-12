from phase7_acquisition_plan import merge_pair_attempts


def test_merge_pair_attempts_preserves_history_and_deduplicates_latest() -> None:
    base = {
        "zh": [{"page_id": 1, "old_revision": 10, "new_revision": 11}],
        "en": [],
    }
    attempted = [
        {
            "language": "zh",
            "page_id": 1,
            "old_revision": 10,
            "new_revision": 11,
        },
        {
            "language": "en",
            "page_id": 2,
            "old_revision": 20,
            "new_revision": 21,
        },
    ]

    merged = merge_pair_attempts(base, attempted)

    assert merged == {
        "zh": [{"page_id": 1, "old_revision": 10, "new_revision": 11}],
        "en": [{"page_id": 2, "old_revision": 20, "new_revision": 21}],
    }
