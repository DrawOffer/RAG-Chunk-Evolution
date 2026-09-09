"""Form workflow checks. Run only against a fresh, isolated --mode ui_test server."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(base, output):
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1080})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        batch = base + "/supplement/batch-001/"
        session = page.request.get(batch + "api/session").json()
        assert session["mode"] == "ui_test", "Never write browser test judgments into human progress"
        assert not page.request.get(batch + "api/reviews").json()["reviews"], "Use fresh test state"
        packet = page.request.get(batch + "packet.json").json()

        def open_page(target, url):
            target.goto(url)
            target.wait_for_load_state("networkidle")
            expect(target.get_by_role("heading", name="材料核对", exact=True)).to_be_visible()

        def select_all(target, choice="yes"):
            for name in ("source_match", "sufficiency", "answer_accuracy"):
                target.locator(f'input[name="{name}"][value="{choice}"]').check()

        open_page(page, base + "/supplement/")
        (output / "initial-dom.txt").write_text(page.locator("body").inner_text(), encoding="utf-8")
        page.screenshot(path=str(output / "desktop.png"), full_page=True)
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator("form")).to_have_count(1)
        expect(page.locator("details[open]")).to_have_count(0)
        assert "交通号志" in page.locator("body").inner_text()
        assert "交通號誌" not in page.locator("body").inner_text()
        page.get_by_role("button", name="保存并下一项").click()
        assert not page.request.get(batch + "api/reviews").json()["reviews"]

        # Drafts survive refresh, with simplified display and no automatic server writes.
        select_all(page)
        page.get_by_label("备注", exact=False).fill("界面測試：這段資料需要核對。")
        expect(page.locator("textarea")).to_have_value("界面测试：这段资料需要核对。")
        page.reload()
        page.wait_for_load_state("networkidle")
        expect(page.locator('input[type="radio"]:checked')).to_have_count(3)
        expect(page.locator("textarea")).to_have_value("界面测试：这段资料需要核对。")
        page.get_by_role("button", name="保存并下一项").click()
        expect(page.get_by_role("status")).to_contain_text("请先展开并核查本版全文")
        assert not page.request.get(batch + "api/reviews").json()["reviews"]
        page.get_by_text("展开本版全文（需核查）", exact=True).click()
        expect(page.locator(".rf-full-text").first).to_be_visible()
        assert "關於" not in page.locator(".rf-full-text").first.inner_text()
        page.get_by_role("button", name="保存并下一项").click()
        expect(page.locator(".rf-item-heading")).to_contain_text("第 2 / 6 项")
        rows = page.request.get(batch + "api/reviews").json()["reviews"]
        assert len(rows) == 1 and rows[0]["mode"] == "ui_test"
        assert rows[0]["actor_type"] == "agent_ui_test"
        assert rows[0]["confirmed"] and "full" in rows[0]["inspected_text_sections"]
        assert rows[0]["evidence_sets"] == [] and rows[0]["evidence"] is None
        assert not rows[0]["eligible_for_final_evaluation"] and not rows[0]["G2_alignment_audit"]

        # Both jointly needed quotes appear together; opening the prior task's full text does not carry over.
        expect(page.locator(".rf-evidence blockquote")).to_have_count(2)
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator("details[open]")).to_have_count(0)
        page.screenshot(path=str(output / "joint-evidence.png"), full_page=True)
        select_all(page, "unsure")
        page.locator("textarea").fill("本机未保存草稿")

        # A second browser saves first. The stale draft cannot silently replace it.
        other_context = browser.new_context()
        other = other_context.new_page()
        open_page(other, batch)
        expect(other.locator(".rf-item-heading")).to_contain_text("第 2 / 6 项")
        select_all(other, "issue")
        other.locator("textarea").fill("另一个浏览器的测试记录")
        other.get_by_role("button", name="保存并下一项").click()
        expect(other.locator(".rf-item-heading")).to_contain_text("第 3 / 6 项")
        expect(page.get_by_role("alert")).to_contain_text("已有新的共享记录", timeout=10000)
        expect(page.locator("textarea")).to_have_value("本机未保存草稿")
        expect(page.get_by_role("button", name="保存并下一项")).to_be_disabled()
        page.get_by_role("button", name="放下当前草稿，载入最新记录").click()
        expect(page.locator("textarea")).to_have_value("另一个浏览器的测试记录")
        page.get_by_role("button", name="保存并下一项").click()
        expect(page.locator(".rf-item-heading")).to_contain_text("第 3 / 6 项")
        rows = page.request.get(batch + "api/reviews").json()["reviews"]
        second = next(r for r in rows if r["task_id"] == packet["tasks"][1]["id"])
        source = next(r for r in packet["records"] if r["id"] == packet["tasks"][1]["record_id"])
        assert second["evidence_sets"] == source["evidence_sets"]
        assert "full" not in second["inspected_text_sections"]

        for item in range(3, 7):
            expect(page.locator(".rf-item-heading")).to_contain_text(f"第 {item} / 6 项")
            select_all(page, "unsure")
            page.get_by_role("button", name="保存并下一项").click()
        expect(page.get_by_role("heading", name="这一组已填完")).to_be_visible()
        expect(page.locator(".rf-count")).to_contain_text("已保存 6 / 6 项")
        page.get_by_role("button", name="查看本组记录").click()
        expect(page.locator(".rf-item-heading")).to_contain_text("第 1 / 6 项")
        expect(page.locator('input[type="radio"]:checked')).to_have_count(3)
        open_page(page, base + "/supplement/")
        expect(page.locator(".rf-eyebrow")).to_contain_text("第 2 组")
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=str(output / "mobile.png"), full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 320, "height": 740})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # Every group still opens directly, in the same simplified form.
        for number in range(2, 17):
            open_page(page, base + f"/supplement/batch-{number:03d}/")
            expect(page.locator(".rf-eyebrow")).to_contain_text(f"第 {number} 组")
            expect(page.locator("form")).to_have_count(1)
            expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        (output / "result.json").write_text(json.dumps({
            "status": "passed", "mode": session["mode"], "batch_routes": 16,
            "console_errors": errors, "human_reviews_generated": 0,
            "checks": ["required fields", "simplified display", "draft reload", "absence full-text gate",
                       "shared save", "joint evidence", "version scope reset", "stale draft protection",
                       "original evidence export", "six-item completion", "resume next batch", "mobile widths"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        other_context.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8892")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.base.rstrip("/"), args.output)
    print("Form browser checks passed; writes were confined to ui_test.")
