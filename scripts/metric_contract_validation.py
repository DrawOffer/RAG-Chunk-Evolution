"""Validate authored core metric contracts; write a new immutable run without model calls."""

import argparse
import importlib.metadata
import json
import platform
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

from chunking_pilot import TokenMeter, git_state
from core_metrics import evaluate_pair, source_chunks
from dataset_pilot import digest, read_json, verified_asset, write_json
from tokenizers import Tokenizer


class ToyMeter:
    def __init__(self, spec):
        self.kind = spec["kind"]
        self.special_tokens = spec["special_tokens"]
        if self.kind not in {"characters", "pairs", "nonspace"} or self.special_tokens < 0:
            raise ValueError("Unsupported authored toy meter")

    def encode(self, text, special=False):
        if self.kind == "pairs":
            offsets = [(i, min(i + 2, len(text))) for i in range(0, len(text), 2)]
        else:
            offsets = [
                (i, i + 1)
                for i, char in enumerate(text)
                if self.kind == "characters" or not char.isspace()
            ]
        return SimpleNamespace(ids=list(range(len(offsets))), offsets=offsets)

    def count(self, text, special=False):
        return len(self.encode(text).ids) + (self.special_tokens if special else 0)


def run_case(case, config, meter):
    return evaluate_pair(
        case["old_text"],
        case["new_text"],
        source_chunks(case["old_text"], case["old_chunks"]),
        source_chunks(case["new_text"], case["new_chunks"]),
        case["matches"],
        meter,
        config,
        {**config, **case.get("new_config", {})},
        document_id=case["id"],
        method_namespace="authored_output_layout",
        alignment_provenance=case["alignment_provenance"],
        moved_indices=case.get("moved_match_indices", []),
        source_offsets_override=case.get("source_offsets_override"),
    )


def compare_expected(actual, expected):
    mismatches = []
    for name, want in expected.items():
        if name == "na_reasons":
            continue
        if name in actual["counts"]:
            got = actual["counts"][name]
        else:
            record = actual["metrics"][name]
            got = record["exact"]
            want = None if want is None else str(Fraction(want))
            reason = expected.get("na_reasons", {}).get(name)
            if record["na_reason"] != reason:
                mismatches.append(
                    {
                        "field": name + ".na_reason",
                        "expected": reason,
                        "actual": record["na_reason"],
                    }
                )
        if got != want:
            mismatches.append({"field": name, "expected": want, "actual": got})
    return mismatches


def real_tokenizer_checks(root, fixture):
    meter = TokenMeter(Tokenizer.from_file(str(verified_asset(root, fixture["tokenizer"]))))
    results = []
    for probe in fixture["encoding_probes"]:
        plain, special = meter.encode(probe["text"]), meter.encode(probe["text"], True)
        actual = {
            "ids": plain.ids,
            "offsets": [list(p) for p in plain.offsets],
            "special_ids": special.ids,
        }
        expected = {k: probe[k] for k in actual}
        results.append(
            {
                "id": probe["id"],
                "kind": "pinned_tokenizer_encoding",
                "text": probe["text"],
                "expected": expected,
                "actual": actual,
                "status": "passed" if actual == expected else "failed",
            }
        )
    for case in fixture["cases"]:
        actual = run_case(case, fixture["embedding_config"], meter)
        mismatches = compare_expected(actual, case["expected"])
        results.append(
            {
                "id": case["id"],
                "kind": "real_tokenizer_metric_contract",
                "title": case["title"],
                "expected": case["expected"],
                "actual": actual,
                "mismatches": mismatches,
                "status": "failed" if mismatches else "passed",
            }
        )
    # A complete input of A has three tokens including BOS/EOS. Never silently truncate.
    try:
        evaluate_pair(
            "A",
            "B",
            source_chunks("A", ["A"]),
            source_chunks("B", ["B"]),
            [],
            meter,
            fixture["embedding_config"],
            fixture["embedding_config"],
            document_id="overflow-control",
            method_namespace="contract",
            alignment_provenance="authored_control",
            max_input_tokens=2,
        )
    except ValueError as exc:
        passed = "overflowing" in str(exc)
        results.append(
            {
                "id": "reject_special_token_overflow",
                "kind": "expected_rejection",
                "status": "passed" if passed else "failed",
                "observed_error": str(exc),
            }
        )
    else:
        results.append(
            {
                "id": "reject_special_token_overflow",
                "kind": "expected_rejection",
                "status": "failed",
                "observed_error": None,
            }
        )
    return results


def text_value(value):
    return "NA" if value is None else str(value)


def report(summary):
    lines = [
        "# 核心指标手算验证 001",
        "",
        "协议 v0.3；指标公式 v0.2。",
        "本报告只验证给定原文、切块和精确对应关系后的计算，不验证自然对齐算法或方法优劣。",
        "未运行向量模型、检索或真实论文扩样，人工审阅人数仍为 0。",
        "",
        f"手算案例：{summary['toy_passed']}/{len(summary['cases'])} 通过，"
        f"覆盖 {summary['family_count']} 类；真实 tokenizer 检查："
        f"{summary['tokenizer_passed']}/{len(summary['tokenizer_checks'])} 通过。",
        "",
        "下表期望值先保存在独立 fixture 中，程序逐项核对；精确分数同时保留在机器结果中。",
        "未改重算量按原文位置并集计算，输入量按唯一新块计，二者不是同一种量。",
        "",
        "| 案例 | 双侧编辑量 | 新输入量 | 未改原文重算量 | ER | RER_compute | UAF | 状态 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for case in summary["cases"]:
        m = case["actual"]["metrics"]
        vals = [
            text_value(m[k]["exact"])
            for k in (
                "changed_tokens",
                "miss_input_tokens",
                "unchanged_reprocessed",
                "er",
                "rer_compute",
                "uaf",
            )
        ]
        lines.append("| " + " | ".join([case["title"], *vals, case["status"]]) + " |")
    lines += [
        "",
        "## 三个容易算错的例子",
        "",
        "- `ABCD → ABD`：没有新增字，但新块不同；重算 3 个未改字，旧侧删除量为 1，UAF=3。",
        "- `ABCD|ABCD → ABCZ|ABCZ`：只编码一次 ABCZ，输入 4；两处原文共覆盖 8，其中 6 未改。",
        "- 只移动内容时，给定新布局也可能不能复用任何旧块；编辑量为 0，UAF 保留 NA，绝对重算量照报。",
        "",
        "## 真实 tokenizer 的限制",
        "",
        "固定 BGE-M3 tokenizer 检查包含特殊 token、中文、emoji、组合字符、连字、空白和空输入。",
        "中文示例存在重叠 offsets，组合字符示例缺少部分非空白字符映射。当前实现显式返回 NA；",
        "完整 payload 的输入 token 数和字符计数仍可计算。检查通过表示这些限制被正确识别，不表示已解决。",
        "无重叠且非空白字符覆盖完整时，按字符区间占 token 的比例计量；未覆盖空白单独记录。",
        "",
        "| 真实 tokenizer 检查 | 状态 |",
        "| --- | --- |",
    ]
    lines += [f"| {r['id']} | {r['status']} |" for r in summary["tokenizer_checks"]]
    lines += ["", "## 每个手算案例的依据", ""]
    for c in summary["cases"]:
        lines += [
            f"### {c['id']}：{c['title']}",
            "",
            "旧块：`"
            + " | ".join(c["old_chunks"])
            + "`；新块：`"
            + " | ".join(c["new_chunks"])
            + "`。",
            "",
            c["reasoning"],
            "",
        ]
        if c["mismatches"]:
            lines += ["核对失败：`" + json.dumps(c["mismatches"], ensure_ascii=False) + "`", ""]
    lines += [
        "## 完成与未完成",
        "",
        "已验证 source-only、无重叠分区、同文档上一版本缓存条件下的核心计算，以及显式失败/NA 处理。",
        "本轮没有验证自动对齐准确性、两人自然版本审计、真实语料上的全流程指标或检索质量。",
        "URBC、传播半径、索引写入、历史缓存、派生内容和质量指标仍未在此实现。",
        "不能把本报告视为 R1 全部通过或 G2 人工审计通过。",
        "",
        "复现：`uv run --locked python scripts/metric_contract_validation.py --output runs/core_metrics_local_001`。",
        "输出目录必须不存在；默认读取固定 fixture 和本地 hash 锁定的 tokenizer，不下载语料或调用模型。",
        "缺 tokenizer、期望值不符或其他失败均保留 manifest，使用新目录重跑。",
        "",
    ]
    return "\n".join(lines)


def build(root, fixture_path, tokenizer_fixture_path, output):
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "core_metric_contract_run_v1",
        "status": "running",
        "protocol_version": "v0.3",
        "metric_version": "v0.2",
        "embedding_executed": False,
        "human_reviewers": 0,
    }
    try:
        fixture = read_json(fixture_path)
        token_fixture = read_json(tokenizer_fixture_path)
        if fixture["schema"] != "core_metric_contracts_v1":
            raise ValueError("Unsupported fixture schema")
        if (fixture["metric_version"], fixture["protocol_version"]) != ("v0.2", "v0.3"):
            raise ValueError("Fixture metric/protocol version mismatch")
        if token_fixture["schema"] != "core_metric_tokenizer_contracts_v1":
            raise ValueError("Unsupported tokenizer fixture schema")
        ids = [c["id"] for c in fixture["cases"]]
        if len(ids) != len(set(ids)) or len({c["family"] for c in fixture["cases"]}) < 12:
            raise ValueError("Expected unique cases and at least twelve contract families")
        required_expected = {
            "n_old",
            "n_new",
            "changed_old",
            "changed_new",
            "miss_input_tokens",
            "reprocessed_source",
            "unchanged_reprocessed",
            "er",
            "rer_compute",
            "rer_coverage",
            "uaf",
            "reusable_occurrences",
            "miss_occurrences",
            "unique_misses",
        }
        for case in fixture["cases"]:
            if not required_expected <= case["expected"].keys():
                raise ValueError("Incomplete independent expected values")
        manifest.update(
            {
                **git_state(root),
                "python": platform.python_version(),
                "tokenizers": importlib.metadata.version("tokenizers"),
                "fixture_sha256": digest(fixture_path.read_bytes()),
                "tokenizer_fixture_sha256": digest(tokenizer_fixture_path.read_bytes()),
                "tokenizer_asset": token_fixture["tokenizer"],
                "protocol_sha256": digest((root / "docs/research_protocol.md").read_bytes()),
                "metric_spec_sha256": digest((root / "docs/metric_definitions.md").read_bytes()),
                "dependency_lock_sha256": digest((root / "uv.lock").read_bytes()),
                "code_sha256": {
                    p: digest((root / p).read_bytes())
                    for p in (
                        "scripts/core_metrics.py",
                        "scripts/metric_contract_validation.py",
                        "scripts/chunking_pilot.py",
                        "scripts/dataset_pilot.py",
                    )
                },
            }
        )
        # Preserve the exact planning and expected-value inputs even if current docs change later.
        for source, name in (
            (fixture_path, "contracts.snapshot.json"),
            (tokenizer_fixture_path, "tokenizer_contracts.snapshot.json"),
            (root / "docs/research_protocol.md", "protocol.snapshot.md"),
            (root / "docs/metric_definitions.md", "metric_spec.snapshot.md"),
        ):
            (output / name).write_bytes(source.read_bytes())
        rows = []
        for case in fixture["cases"]:
            actual = run_case(case, fixture["embedding_config"], ToyMeter(case["meter"]))
            errors = compare_expected(actual, case["expected"])
            rows.append(
                {
                    **case,
                    "actual": actual,
                    "mismatches": errors,
                    "status": "failed" if errors else "passed",
                }
            )
        checks = real_tokenizer_checks(root, token_fixture)
        summary = {
            "schema": "core_metric_contract_summary_v1",
            "cases": rows,
            "family_count": len({c["family"] for c in rows}),
            "toy_passed": sum(c["status"] == "passed" for c in rows),
            "tokenizer_checks": checks,
            "tokenizer_passed": sum(c["status"] == "passed" for c in checks),
        }
        write_json(output / "summary.json", summary)
        (output / "report.md").write_text(report(summary))
        if summary["toy_passed"] != len(rows) or summary["tokenizer_passed"] != len(checks):
            raise ValueError("Contract expectations did not all pass; see retained summary")
        manifest["status"] = "success"
        return summary
    except BaseException as exc:
        manifest.update(status="failed", error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {
            str(p.relative_to(output)): digest(p.read_bytes())
            for p in sorted(output.rglob("*"))
            if p.is_file() and p.name != "manifest.json"
        }
        write_json(output / "manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixtures", type=Path, default=Path("tests/fixtures/core_metric_contracts_v1.json")
    )
    parser.add_argument(
        "--tokenizer-fixtures",
        type=Path,
        default=Path("tests/fixtures/core_metric_tokenizer_v1.json"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(
        Path(__file__).resolve().parents[1], args.fixtures, args.tokenizer_fixtures, args.output
    )
    print(
        json.dumps(
            {
                "toy_passed": result["toy_passed"],
                "families": result["family_count"],
                "tokenizer_passed": result["tokenizer_passed"],
                "output": str(args.output),
            }
        )
    )


if __name__ == "__main__":
    main()
