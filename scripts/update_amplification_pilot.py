"""Diagnose how small document edits propagate into chunk recomputation.

This is a development-only diagnostic. Character alignment uses difflib and is not a
replacement for the audited alignment required by research protocol G2.
"""

import argparse
import difflib
import json
from pathlib import Path

from chunking_pilot import chunk_text, compare_payloads, load_inputs
from dataset_pilot import read_json, write_json


def equal_intervals(old_text, new_text):
    """Return exact-equal spans in the new text from a deterministic character diff."""
    matcher = difflib.SequenceMatcher(None, old_text, new_text, autojunk=False)
    intervals = []
    equal_chars = 0
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal" and j2 > j1:
            intervals.append((j1, j2))
            equal_chars += j2 - j1
    return intervals, equal_chars


def overlap_length(start, end, intervals):
    total = 0
    for a, b in intervals:
        if b <= start:
            continue
        if a >= end:
            break
        total += max(0, min(end, b) - max(start, a))
    return total


def diagnose(old_text, new_text, old_chunks, new_chunks):
    """Measure edit size and unchanged text trapped in cache-miss chunks."""
    compare_payloads(old_chunks, new_chunks)
    equal_spans, equal_chars = equal_intervals(old_text, new_text)
    changed_old = len(old_text) - equal_chars
    changed_new = len(new_text) - equal_chars

    miss_chars = 0
    unchanged_in_miss = 0
    for chunk in new_chunks:
        if chunk["reuse_status"] != "cache_miss":
            continue
        ((start, end),) = chunk["source_spans"]
        miss_chars += end - start
        unchanged_in_miss += overlap_length(start, end, equal_spans)

    total_chars = len(old_text) + len(new_text)
    return {
        "old_chars": len(old_text),
        "new_chars": len(new_text),
        "equal_chars": equal_chars,
        "changed_old_chars": changed_old,
        "changed_new_chars": changed_new,
        "diagnostic_edit_fraction": (changed_old + changed_new) / total_chars if total_chars else None,
        "new_chars_in_cache_miss_chunks": miss_chars,
        "recompute_char_fraction": miss_chars / len(new_text) if new_text else None,
        "unchanged_new_chars_in_cache_miss_chunks": unchanged_in_miss,
        "unchanged_in_miss_fraction": unchanged_in_miss / equal_chars if equal_chars else None,
        "unchanged_amplification_vs_changed_new": (
            unchanged_in_miss / changed_new if changed_new else None
        ),
    }


def render_markdown(rows):
    lines = [
        "# 更新放大诊断 001",
        "",
        "本报告使用 `difflib.SequenceMatcher(autojunk=False)` 对新旧 canonical 文本做字符级精确相同片段对齐。",
        "它用于解释开发样本，不是协议 G2 的人工审计真值，也不替代正式 ER/UAF 指标。",
        "",
        "| 文档 | 方法 | 实际改动比例* | 新版需重算字符 | 未改字符落入重算块 | 未改/新改放大倍数 |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        m = row["metrics"]
        amp = m["unchanged_amplification_vs_changed_new"]
        lines.append(
            "| {doc} | {method} | {edit:.2%} | {recompute:.2%} | {unchanged:.2%} | {amp} |".format(
                doc=row["document_id"],
                method=row["method"],
                edit=m["diagnostic_edit_fraction"] or 0,
                recompute=m["recompute_char_fraction"] or 0,
                unchanged=m["unchanged_in_miss_fraction"] or 0,
                amp="NA" if amp is None else f"{amp:.2f}x",
            )
        )
    lines.extend(
        [
            "",
            "\* 实际改动比例是诊断性字符 diff：旧版未匹配字符 + 新版未匹配字符，占新旧字符总量的比例。",
            "`未改字符落入重算块` 表示新版中被 diff 判定为未改的字符，有多少仍位于无法完整复用的 chunk 中。",
            "`未改/新改放大倍数` 表示这些被牵连的未改字符，相对于新版真正新增/替换字符的倍数。",
            "",
            "这些数值只能用于发现和解释现象。重复文本、多处移动和抽取错误会让自动字符对齐产生歧义；正式结论必须先通过 G2。",
        ]
    )
    return "\n".join(lines) + "\n"


def run(root, config_path, pack, output):
    config = read_json(config_path)
    keyed, pairs, meter = load_inputs(root, config, pack)
    rows = []
    for pair in pairs:
        old_doc = keyed[pair["document_id"], "1"]
        new_doc = keyed[pair["document_id"], "2"]
        for method in config["methods"]:
            old_chunks = chunk_text(old_doc["text"], meter, method, config["target_content_tokens"])
            new_chunks = chunk_text(new_doc["text"], meter, method, config["target_content_tokens"])
            metrics = diagnose(old_doc["text"], new_doc["text"], old_chunks, new_chunks)
            rows.append(
                {
                    "document_id": pair["document_id"],
                    "method": method,
                    "metrics": metrics,
                }
            )

    output.mkdir(parents=True, exist_ok=False)
    result = {
        "schema": "update_amplification_diagnostic_v1",
        "status": "development_diagnostic_not_g2_validated",
        "alignment": "difflib_sequence_matcher_character_equal_spans_autojunk_false",
        "rows": rows,
    }
    write_json(output / "summary.json", result)
    (output / "report.md").write_text(render_markdown(rows), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("configs/chunking_pilot_001.json"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    result = run(root, root / args.config, args.pack, args.output)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
