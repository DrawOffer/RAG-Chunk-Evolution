"""Reproduce limited literal source checks; this does not approve source quality.

The probes were chosen after inspecting these restored development examples.
They are not a blind audit, an alignment metric, or rules for selecting articles.
"""

import argparse
from pathlib import Path

from basic_validation import read, sha, write
from resume_basic_validation import child

PROBES = {
    "zhwiki-144880": ["or killing"],
    "zhwiki-147863": ["1088年"],
    "zhwiki-2793": ["[[斯福罗金[]"],
    "zhwiki-3720": ["Amplitude modulation"],
    "zhwiki-48695": ["發展歷史"],
    "zhwiki-75266": ["全球电池网"],
}


def inspect(run_directory):
    root = Path(run_directory)
    manifest = read(root / "manifest.json")
    expected = manifest["output_sha256"].get("restored_cases.json")
    if expected is None or sha((root/"restored_cases.json").read_bytes()) != expected:
        raise ValueError("Restored cases are not bound to the run manifest")
    result = []
    cases = {c["document_id"]: c for c in read(root/"restored_cases.json")["cases"]}
    for did, probes in PROBES.items():
        if did not in cases:
            result.append({"document_id": did, "status": "source_unavailable"})
            continue
        case = cases[did]
        file = f"raw_snapshots/{case['language']}/{case['old_revision']}-{case['new_revision']}-revisions.json"
        path = child(root, file)
        raw_hash = sha(path.read_bytes())
        bound = [h for p, h in case["assets_sha256"].items() if p.endswith("/" + file)]
        if bound != [raw_hash]:
            raise ValueError("Revision metadata hash mismatch")
        page, = read(path)["query"]["pages"]
        revisions = {r["revid"]: r for r in page["revisions"]}
        if page["pageid"] != case["page_id"] or revisions[case["new_revision"]]["parentid"] != case["old_revision"]:
            raise ValueError("Revision identity/adjacency mismatch")
        if [sha(case[f"{side}_text"]) for side in ("old", "new")] != case["source_sha256"]:
            raise ValueError("Canonical text identity mismatch")
        checks = []
        for probe in probes:
            item = {"literal": probe}
            for side in ("old", "new"):
                wikitext = revisions[case[f"{side}_revision"]]["slots"]["main"]["content"]
                item[f"{side}_wikitext_count"] = wikitext.count(probe)
                item[f"{side}_canonical_count"] = case[f"{side}_text"].count(probe)
            checks.append(item)
        result.append({"document_id": did, "title": case["title"], "status": "literal_check_completed",
                       "old_revision": case["old_revision"], "new_revision": case["new_revision"],
                       "source_sha256": case["source_sha256"], "metadata_sha256": raw_hash,
                       "new_edit_comment": revisions[case["new_revision"]].get("comment", ""),
                       "original_cohort": case["cohort"], "cohort_changed": False, "checks": checks})
    return {"schema": "literal_source_diagnostic_v1", "independent_blind_review": False,
            "source_quality_approved": False, "new_source_approvals": 0, "cases": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write(args.output, inspect(args.run))
