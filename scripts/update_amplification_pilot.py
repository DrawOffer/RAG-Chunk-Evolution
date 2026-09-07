"""Diagnose how small document edits propagate into chunk recomputation.

This is a development-only diagnostic. Alignment is deterministic and conservative, but
is not a replacement for the audited alignment required by research protocol G2.
"""

import argparse
import difflib
import json
import re
from pathlib import Path

from chunking_pilot import chunk_text, compare_payloads, load_inputs
from dataset_pilot import read_json, write_json

SMALL_DIFF_LIMIT = 20_000
ATOM_RE = re.compile(r"\S+|\s+")


def _atoms(text):
    result = []
    for match in ATOM_RE.finditer(text):
        result.append((match.group(), match.start(), match.end()))
    return result


def _char_equal_intervals(old_text, new_text, new_offset=0):
    matcher = difflib.SequenceMatcher(None, old_text, new_text, autojunk=False)
    return [
        (new_offset + j1, new_offset + j2)
        for tag, _i1, _i2, j1, j2 in matcher.get_opcodes()
        if tag == "equal" and j2 > j1
    ]


def _token_equal_intervals(old_text, new_text, new_offset=0):
    """Conservative exact-token alignment for large changed regions."""
    old_atoms = _atoms(old_text)
    new_atoms = _atoms(new_text)
    matcher = difflib.SequenceMatcher(
        None,
        [value for value, _a, _b in old_atoms],
        [value for value, _a, _b in new_atoms],
        autojunk=True,
    )
    intervals = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal" or j2 <= j1:
            continue
        intervals.append((new_offset + new_atoms[j1][1], new_offset + new_atoms[j2 - 1][2]))
    return intervals


def _merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(a, b) for a, b in merged]


def equal_intervals(old_text, new_text):
    """Return exact-equal spans in new text using hierarchical deterministic alignment.

    Paragraph-level matching quickly anchors unchanged regions. Small unmatched regions get
    character-level alignment; large unmatched regions use exact whitespace/non-whitespace
    atoms. The latter is conservative and may under-count unchanged characters, which is why
    this remains a development diagnostic rather than formal alignment truth.
    """
    old_parts = old_text.splitlines(keepends=True)
    new_parts = new_text.splitlines(keepends=True)
    old_offsets = [0]
    new_offsets = [0]
    for value in old_parts:
        old_offsets.append(old_offsets[-1] + len(value))
    for value in new_parts:
        new_offsets.append(new_offsets[-1] + len(value))

    matcher = difflib.SequenceMatcher(None, old_parts, new_parts, autojunk=False)
    intervals = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_start, old_end = old_offsets[i1], old_offsets[i2]
        new_start, new_end = new_offsets[j1], new_offsets[j2]
        if tag == "equal":
            if new_end > new_start:
                intervals.append((new_start, new_end))
            continue
        old_region = old_text[old_start:old_end]
        new_region = new_text[new_start:new_end]
        if not old_region or not new_region:
            continue
        if len(old_region) + len(new_region) <= SMALL_DIFF_LIMIT:
            intervals.extend(_char_equal_intervals(old_region, new_region, new_start))
        else:
            intervals.extend(_token_equal_intervals(old_region, new_region, new_start))

    merged = _merge(intervals)
    return merged, sum(end - start for start, end in merged)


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
        "本报告对 canonical 文本做分层确定性对齐：先匹配完整行，再在小变化区逐字符匹配，",
        "大变化区只匹配完全相同的空白/非空白 token。它用于解释开发样本，不是协议 G2 的人工审计真值，",
        "也不替代正式 ER/UAF 指标。",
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
            "\* 实际改动比例是诊断性对齐：旧版未匹配字符 + 新版未匹配字符，占新旧字符总量的比例。",
            "`未改字符落入重算块` 表示新版中被自动对齐判定为未改的字符，有多少仍位于无法完整复用的 chunk 中。",
            "`未改/新改放大倍数` 表示这些被牵连的未改字符，相对于新版真正新增/替换字符的倍数。",
            "",
            "大变化区的 token 对齐有意保守，可能低估未改字符。重复文本、多处移动和抽取错误也会产生歧义；正式结论必须先通过 G2。",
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
        "alignment": "hierarchical_exact_line_then_char_or_token_v1",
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
