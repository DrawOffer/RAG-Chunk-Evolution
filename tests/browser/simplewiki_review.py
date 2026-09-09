"""Optional Playwright check; refuse to write to a human review server."""

import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    base, output = sys.argv[1:]
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"status": "running", "human_reviews_created": 0, "checks": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            session = page.request.get(base + "/api/session").json()
            assert session["mode"] == "ui_test", "Refuse human-mode browser writes"
            packet = page.request.get(base + "/packet.json").json()
            report["packet_id"] = packet["packet_id"]
            total = len(packet["tasks"])
            first = packet["document_order"][0]
            records = {r["id"]: r for r in packet["records"]}
            old_first = records[first + ":v1"]
            new_first = records[first + ":v2"]
            page.goto(base, wait_until="networkidle")
            assert session["progress_scope"] == "shared"
            expect(page.get_by_label("你的称呼", exact=True)).to_have_count(0)
            expect(page.get_by_text("共享进度", exact=True)).to_be_visible()
            expect(page.get_by_role("dialog")).to_be_hidden()
            expect(page.locator(".header-progress")).to_contain_text(f"0 / {total}")
            expect(page.get_by_role("radio", checked=True)).to_have_count(0)
            expect(page.get_by_role("checkbox")).not_to_be_checked()
            expect(page.get_by_label("旧版正文")).to_be_visible()
            expect(page.get_by_label("新版正文")).to_be_visible()
            assert "\\n" not in page.get_by_label("旧版正文").inner_text()
            # A pure insertion has no removed text to highlight on the old side.
            assert (
                page.get_by_label("旧版正文").locator("mark").count()
                + page.get_by_label("新版正文").locator("mark").count()
            ) > 0
            if len(new_first["change_groups"]) > 1:
                page.get_by_role("button", name="下一处改动", exact=True).click()
                expect(page.locator(".change-nav")).to_contain_text(
                    f"2 / {len(new_first['change_groups'])}"
                )
            page.get_by_role("button", name="展开全文", exact=True).click()
            records = {r["id"]: r for r in packet["records"]}
            assert page.get_by_label("旧版正文").inner_text() == old_first["text"]
            assert page.get_by_label("新版正文").inner_text() == new_first["text"]
            page.get_by_role("button", name="只看修改", exact=True).click()
            if len(new_first["change_groups"]) > 1:
                page.get_by_role("button", name="上一处改动", exact=True).click()
            page.screenshot(path=str(output / "desktop.png"), full_page=True)
            report["checks"].append(
                "No preselected judgments; all changes and exact full-text code points are accessible"
            )
            page.get_by_role("button", name="保存并下一项", exact=True).click()
            expect(page.get_by_role("status")).to_contain_text("还有判断未填写")
            for i, choice in enumerate(("是", "不确定", "有问题")):
                page.get_by_role("radiogroup").nth(i).get_by_role(
                    "radio", name=choice, exact=True
                ).check()
            page.get_by_label("补充说明", exact=False).fill("QA ONLY: preserve uncertainty")
            page.get_by_role("button", name="保存并下一项", exact=True).click()
            expect(page.get_by_role("status")).to_contain_text("请勾选")
            page.get_by_role("checkbox").check()
            page.get_by_role("button", name="保存并下一项", exact=True).click()
            expect(page.locator(".header-progress")).to_contain_text(f"1 / {total}")
            expect(page.locator(".task-nav")).to_contain_text(f"2 / {total}")
            expect(page.get_by_role("radio", checked=True)).to_have_count(0)
            old = old_first
            ev = old["evidence"]
            assert (
                "".join(page.get_by_label("旧版正文").locator("mark").all_text_contents())
                == old["text"][ev["start"] : ev["end"]]
            )
            page.screenshot(path=str(output / "evidence.png"), full_page=True)
            page.get_by_label("补充说明", exact=False).fill("UNSAVED DRAFT")
            page.reload(wait_until="networkidle")
            expect(page.get_by_label("补充说明", exact=False)).to_have_value("UNSAVED DRAFT")
            page.get_by_role("button", name="上一项", exact=True).click()
            expect(
                page.get_by_role("radiogroup")
                .nth(1)
                .get_by_role("radio", name="不确定", exact=True)
            ).to_be_checked()
            report["checks"].append(
                "Explicit choices and confirmation required; save-next works; evidence offsets, saved issues and drafts survive reload"
            )
            page.get_by_role("button", name="文章目录", exact=True).click()
            expect(page.get_by_role("dialog")).to_be_visible()
            expect(page.locator(".directory-doc")).to_have_count(len(packet["document_order"]))
            if {r.get("language") for r in packet["records"]} == {"en", "zh"}:
                page.get_by_role("tab", name="中文", exact=True).click()
                expect(page.locator(".directory-doc")).to_have_count(3)
                page.get_by_role("tab", name="English", exact=True).click()
                expect(page.locator(".directory-doc")).to_have_count(3)
                page.get_by_role("tab", name="所有语言", exact=True).click()
                report["checks"].append("Language filter shows three articles in each cohort")
            with page.expect_download() as info:
                page.get_by_role("button", name="导出记录", exact=True).click()
            backup = output / "qa-backup.json"
            info.value.save_as(str(backup))
            bundle = json.loads(backup.read_text())
            assert bundle["mode"] == "ui_test" and len(bundle["reviews"]) == 1
            row = bundle["reviews"][0]
            assert row["actor_type"] == "agent_ui_test" and not row["G2_alignment_audit"]
            assert row["counterpart_canonical_sha256"] == old["canonical_sha256"]
            page.locator('input[type="file"]').set_input_files(str(backup))
            expect(page.get_by_role("status")).to_contain_text("相同 1 项")
            expect(page.get_by_role("dialog")).to_be_hidden()
            # Visit every task, verifying the two source URLs match the selected article.
            for index, task in enumerate(packet["tasks"]):
                if index:
                    page.get_by_role("button", name="下一项", exact=True).click()
                r = records[task["record_id"]]
                expect(page.locator(".task-heading h1")).to_have_text(r["topic"])
                if r.get("language"):
                    expect(page.locator(".task-heading")).to_contain_text(
                        "中文" if r["language"] == "zh" else "English"
                    )
                if task["kind"] == "evidence":
                    expect(page.locator(".text-answer")).to_contain_text(r["answer_zh"])
                    source_side = page.get_by_label(
                        "旧版正文" if r["version_id"] == "1" else "新版正文"
                    )
                    assert (
                        "".join(source_side.locator("mark").all_text_contents())
                        == r["text"][r["evidence"]["start"] : r["evidence"]["end"]]
                    )
                if task["kind"] == "revision":
                    for group_index in range(1, len(r["change_groups"])):
                        page.get_by_role("button", name="下一处改动", exact=True).click()
                        expect(page.locator(".change-nav")).to_contain_text(
                            f"{group_index + 1} / {len(r['change_groups'])}"
                        )
                links = page.locator(".source-links a").evaluate_all("els => els.map(x => x.href)")
                assert r["source_url"] in links
            expect(page.get_by_role("button", name="下一项", exact=True)).to_be_disabled()
            expect(page.get_by_role("button", name="保存本项", exact=True)).to_be_visible()
            report["checks"].append(
                "All-document/task navigation, version-specific answers, final boundary, export/import and paired source hashes are correct"
            )
            page.get_by_role("button", name="怎么核对", exact=True).click()
            expect(page.get_by_role("dialog")).to_contain_text("先做第一篇的 3 项")
            page.get_by_role("button", name="Close", exact=True).click()
            expect(page.get_by_role("dialog")).to_be_hidden()
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(output / "mobile.png"), full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.evaluate(
                "document.querySelector('.save-dock').getBoundingClientRect().top >= document.querySelector('.confirmation').getBoundingClientRect().bottom"
            )
            for r in packet["records"]:
                response = page.request.get(base + "/" + r["source_file"])
                assert response.status == 200 and response.text() == r["text"]
            assert errors == []
            report["checks"].append(
                "Help, 390px layout, all source files and browser error check passed"
            )
            report["status"] = "passed"
        except BaseException as exc:
            report.update(status="failed", error=repr(exc))
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            report["browser_errors"] = errors
            (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
            browser.close()
    print(json.dumps(report))


if __name__ == "__main__":
    main()
