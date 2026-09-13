#!/usr/bin/env python3
"""Build the three source-bound question specs needed after the final refill audit."""

from __future__ import annotations

import argparse
from pathlib import Path

from dataset_pilot import read_json, write_json
from revision_coverage import verify_run


def paragraph(text: str, needle: str) -> str:
    start = text.index(needle)
    end = text.find("\n\n", start)
    return text[start:] if end < 0 else text[start:end]


def absence(reason: str, terms: list[str], checked: str) -> dict:
    return {
        "answerable": False,
        "answer_draft": reason,
        "answer_zh": reason,
        "evidence_quotes": [],
        "absence_reason": reason,
        "absence_search": {
            "scope": "full_document",
            "terms": terms,
            "alternatives_checked": checked,
        },
    }


def answer(draft: str, answer_zh: str, quote: str) -> dict:
    return {
        "answerable": True,
        "answer_draft": draft,
        "answer_zh": answer_zh,
        "evidence_quotes": [[quote]],
    }


def run(source_run: Path, output: Path) -> None:
    verify_run(source_run)
    cases = {case["document_id"]: case for case in read_json(source_run / "cases.json")}
    fishing = cases["enwiki-36581"]
    newspaper = cases["enwiki-22112840"]
    tennis = cases["enwiki-29773"]

    commercial = "Commercial fishing provides a large quantity of food to many countries"
    newspaper_intro = "A newspaper is a publication containing news and information and advertising"
    tennis_intro = "Tennis is a racquet sport played between either two players"
    specs = [
        {
            "document_id": fishing["document_id"],
            "source_case_id": fishing["id"],
            "source_verdict": "accept",
            "source_reason_zh": "捕鱼正文连贯；题面限定新版明确表述，消除旧版定义的隐含推断歧义。",
            "edit_operations": ["revision"],
            "edit_position": "distributed",
            "questions": [
                {
                    "query_text": "Which category of animals does the new version explicitly say the term fishing does not apply to?",
                    "question_zh": "新版明确说 fishing 一词不适用于捕猎哪一类动物？",
                    "answer_state": "introduced",
                    "direct_edit_related": True,
                    "evidence_moved": False,
                    "change_explanation_zh": "新版首次明确排除水生哺乳动物；旧版没有明确排除类别。",
                    "labels": {
                        "old": absence(
                            "旧版没有明确指出被排除的动物类别。",
                            ["aquatic mammals", "whales", "not applied to the hunting"],
                            "检查旧版全文的定义、商业捕鱼、休闲捕鱼及其他水生动物段落，未找到明确排除类别。",
                        ),
                        "new": answer(
                            "Aquatic mammals such as whales.",
                            "鲸等水生哺乳动物。",
                            paragraph(fishing["new_text"], "The term fishing is not applied"),
                        ),
                    },
                },
                {
                    "query_text": "What does commercial fishing provide to many countries?",
                    "question_zh": "商业捕鱼为许多国家提供什么？",
                    "answer_state": "stable",
                    "direct_edit_related": True,
                    "evidence_moved": True,
                    "change_explanation_zh": "商业捕鱼提供大量食物的表述在两版均保留，但整段从休闲捕鱼之前重排到其后。",
                    "labels": {
                        "old": answer(
                            "A large quantity of food.",
                            "大量食物。",
                            paragraph(fishing["old_text"], commercial),
                        ),
                        "new": answer(
                            "A large quantity of food.",
                            "大量食物。",
                            paragraph(fishing["new_text"], commercial),
                        ),
                    },
                },
            ],
        },
        {
            "document_id": newspaper["document_id"],
            "source_case_id": newspaper["id"],
            "source_verdict": "accept",
            "source_reason_zh": "新版按注释删除各国报纸长列表并保留独立列表链接，正文连贯。",
            "edit_operations": ["delete"],
            "edit_position": "distributed",
            "questions": [
                {
                    "query_text": "Which major publishing groups in India did the old version name?",
                    "question_zh": "旧版列出了印度哪些主要报业集团？",
                    "answer_state": "removed",
                    "direct_edit_related": True,
                    "evidence_moved": False,
                    "change_explanation_zh": "新版删除各国报纸长列表，印度报业集团名单不再出现。",
                    "labels": {
                        "old": answer(
                            "The Times of India, Indian Express, Hindustan Times, The Hindu, Deccan Chronicle, Anandabazar Patrika, Malayala Manorama, Sahara, Bhaskar, and Jagran groups.",
                            "Times of India、Indian Express、Hindustan Times、The Hindu、Deccan Chronicle、Anandabazar Patrika、Malayala Manorama、Sahara、Bhaskar 和 Jagran 集团。",
                            paragraph(
                                newspaper["old_text"],
                                "There are several major publishing groups in India",
                            ),
                        ),
                        "new": absence(
                            "新版不再列出这些印度报业集团。",
                            ["Times of India Group", "Indian Express Group", "Jagran group"],
                            "检查新版全文的国家报纸、发行量、报业集团和 India 相关位置，未找到同等名单。",
                        ),
                    },
                },
                {
                    "query_text": "What low-cost paper are newspapers usually printed on?",
                    "question_zh": "报纸通常印在什么低成本纸张上？",
                    "answer_state": "stable",
                    "direct_edit_related": False,
                    "evidence_moved": False,
                    "change_explanation_zh": "导言中的 newsprint 定义在两版保持不变。",
                    "labels": {
                        "old": answer(
                            "Newsprint.",
                            "新闻纸（newsprint）。",
                            paragraph(newspaper["old_text"], newspaper_intro),
                        ),
                        "new": answer(
                            "Newsprint.",
                            "新闻纸（newsprint）。",
                            paragraph(newspaper["new_text"], newspaper_intro),
                        ),
                    },
                },
            ],
        },
        {
            "document_id": tennis["document_id"],
            "source_case_id": tennis["id"],
            "source_verdict": "accept",
            "source_reason_zh": "新版按注释补充比赛方式，正文连贯，后继仅修复链接。",
            "edit_operations": ["insert", "rewrite"],
            "edit_position": "distributed",
            "questions": [
                {
                    "query_text": "In most cases, how soon after the previous point must service occur?",
                    "question_zh": "在多数情况下，上一分结束后多久内必须发球？",
                    "answer_state": "introduced",
                    "direct_edit_related": True,
                    "evidence_moved": False,
                    "change_explanation_zh": "新版新增比赛连续性和发球间隔规则。",
                    "labels": {
                        "old": absence(
                            "旧版没有说明该发球时间间隔。",
                            ["20 s", "previous point", "service is required"],
                            "检查旧版全文的 rules、service、scoring 和 match 段落，未找到对应时间限制。",
                        ),
                        "new": answer(
                            "No more than 20 seconds.",
                            "不超过20秒。",
                            paragraph(
                                tennis["new_text"], "A tennis match is intended to be continuous"
                            ),
                        ),
                    },
                },
                {
                    "query_text": "What are the singles and doubles player configurations in tennis?",
                    "question_zh": "网球单打和双打分别由多少名球员组成？",
                    "answer_state": "stable",
                    "direct_edit_related": False,
                    "evidence_moved": False,
                    "change_explanation_zh": "单打和双打的球员配置在两版均保留。",
                    "labels": {
                        "old": answer(
                            "Singles has two players; doubles has two teams of two players.",
                            "单打两人；双打两队、每队两人。",
                            paragraph(tennis["old_text"], tennis_intro),
                        ),
                        "new": answer(
                            "Singles has two players; doubles has two teams of two players.",
                            "单打两人；双打两队、每队两人。",
                            paragraph(tennis["new_text"], tennis_intro),
                        ),
                    },
                },
            ],
        },
    ]
    output.parent.mkdir(parents=True, exist_ok=False)
    write_json(output, {"schema": "supplement_question_spec_batch_v1", "specs": specs})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.sources, args.output)
