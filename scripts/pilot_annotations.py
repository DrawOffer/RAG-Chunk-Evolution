"""Version-bound draft evidence; AI drafts are never promoted to human gold."""


def materialize(documents, curation, seeds):
    from dataset_pilot import PLACEHOLDERS, digest, sentence_coordinates

    keyed = {(d["document_id"], d["version_id"]): d for d in documents}
    roles = {}
    allowed = {"smoke_candidate", "stress_only", "identical_control", "quarantine"}
    if curation["schema"] != "pilot_curation_v1" or curation["human_approved"] != 0:
        raise ValueError("Pilot expects explicit unapproved agent curation")
    for row in curation["documents"]:
        doc_id = row["document_id"]
        if doc_id in roles or row["disposition"] not in allowed:
            raise ValueError("Duplicate document or invalid disposition")
        for version, expected in row["canonical_sha256"].items():
            if keyed[(doc_id, version)]["text_sha256"] != expected:
                raise ValueError("Curation refers to another canonical source")
        roles[doc_id] = row["disposition"]
    if set(roles) != {d["document_id"] for d in documents}:
        raise ValueError("Every candidate needs an explicit disposition")
    if seeds["schema"] != "pilot_question_seeds_v1" or seeds["human_reviewed"] is not False:
        raise ValueError("Only unreviewed draft question seeds are supported")
    questions, qrels, seen = [], [], set()
    for seed in seeds["questions"]:
        if seed["query_id"] in seen or seed["annotation_status"] != "agent_draft":
            raise ValueError("Duplicate question or unsupported approval status")
        seen.add(seed["query_id"])
        doc_id = seed["source_document_id"]
        if roles[doc_id] != "smoke_candidate":
            raise ValueError("Draft questions may only target smoke candidates")
        if set(seed["evidence_by_version"]) != {"1", "2"} or set(seed["answers_by_version"]) != {
            "1",
            "2",
        }:
            raise ValueError("Both versions need independent evidence and answers")
        questions.append({k: v for k, v in seed.items() if k != "evidence_by_version"})
        for version, evidence in seed["evidence_by_version"].items():
            doc = keyed[(doc_id, version)]
            a, b = evidence["start"], evidence["end"]
            if not 0 <= a < b <= len(doc["text"]):
                raise ValueError("Evidence is out of bounds")
            if evidence["canonical_sha256"] != doc["text_sha256"]:
                raise ValueError("Evidence refers to another canonical version")
            if digest(doc["text"][a:b]) != evidence["span_text_sha256"]:
                raise ValueError("Evidence content hash mismatch")
            source_doc, source_version, _, _ = sentence_coordinates(evidence["source_sentence_id"])
            if (source_doc, str(source_version)) != (doc_id, version):
                raise ValueError("Evidence sentence belongs to another version")
            unit = next(
                (
                    s
                    for s in doc["sentences"]
                    if s["source_sentence_id"] == evidence["source_sentence_id"]
                ),
                None,
            )
            if not unit or not unit["start"] <= a < b <= unit["end"]:
                raise ValueError("Evidence is outside its source sentence")
            if PLACEHOLDERS.search(doc["text"][a:b]):
                raise ValueError("This draft pilot forbids evidence containing placeholders")
            qrels.append(
                {
                    "schema": "version_evidence_draft_v1",
                    "query_id": seed["query_id"],
                    "source_document_id": doc_id,
                    "version_id": version,
                    "canonical_sha256": doc["text_sha256"],
                    "answerability": "answerable",
                    "evidence_span_sets": [
                        [{"start": a, "end": b, "text_sha256": evidence["span_text_sha256"]}]
                    ],
                    "source_sentence_ids": [evidence["source_sentence_id"]],
                    "annotation_provenance": {
                        "author_type": "AI_assistant",
                        "status": "agent_draft",
                        "human_reviewers": 0,
                        "eligible_for_final_evaluation": False,
                    },
                }
            )
    return roles, questions, qrels
