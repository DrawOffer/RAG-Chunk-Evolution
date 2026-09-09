"""Guided single-verdict form. Requires fresh isolated --mode ui_test state."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(base, output):
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1360, "height": 1024})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
        batch = base + "/supplement/batch-001/"
        session = page.request.get(batch + "api/session").json()
        assert session["mode"] == "ui_test", "Never test writes against human state"
        assert "answer_check_v1" in session["review_formats"]
        assert not page.request.get(batch + "api/reviews").json()["reviews"], "Use fresh test state"
        packet = page.request.get(batch + "packet.json").json()

        def open_page(target, url):
            target.goto(url)
            target.wait_for_load_state("networkidle")
            expect(target.get_by_role("heading", name="检查回答有没有依据", exact=True)).to_be_visible()

        def choose(target, value):
            target.locator(f'input[name="answer_verdict"][value="{value}"]').check()

        def save(target):
            target.get_by_role("button", name="保存，", exact=False).click()

        open_page(page, base + "/supplement/")
        (output / "initial-dom.txt").write_text(page.locator("body").inner_text(), encoding="utf-8")
        page.screenshot(path=str(output / "desktop.png"), full_page=True)
        expect(page.locator("fieldset")).to_have_count(1)
        expect(page.locator('input[type="radio"]')).to_have_count(3)
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator("textarea")).to_have_count(0)
        expect(page.locator('input[name="source_match"],input[name="sufficiency"],input[name="answer_accuracy"]')).to_have_count(0)
        expect(page.locator("select")).to_have_count(0)
        for step in ("先看问题和回答", "打开全文，找一找", "选一个结果"):
            expect(page.get_by_role("heading", name=step, exact=False)).to_be_visible()
        assert "交通号志" in page.locator("body").inner_text()
        assert "交通號誌" not in page.locator("body").inner_text()
        assert "AI 对" not in page.locator("body").inner_text()
        expect(page.locator('input[value="yes"]')).to_be_disabled()
        save(page)
        assert not page.request.get(batch + "api/reviews").json()["reviews"]
        # Only a concern opens the optional note field; the draft survives reload.
        choose(page, "unsure")
        page.locator("textarea").fill("界面測試：這段資料需要核對。")
        expect(page.locator("textarea")).to_have_value("界面测试：这段资料需要核对。")
        page.reload()
        page.wait_for_load_state("networkidle")
        expect(page.locator('input[value="unsure"]')).to_be_checked()
        expect(page.locator("textarea")).to_have_value("界面测试：这段资料需要核对。")
        expect(page.locator('input[value="yes"]')).to_be_disabled()
        page.get_by_text("打开本版全文", exact=True).click()
        expect(page.locator('input[value="yes"]')).to_be_enabled()
        assert "關於" not in page.locator(".rf-full-text").inner_text()
        page.locator("textarea").fill("")
        choose(page, "yes")
        expect(page.locator("textarea")).to_have_count(0)
        save(page)
        expect(page.locator(".rf-item-heading")).to_contain_text("第 2 / 6 项")
        rows = page.request.get(batch + "api/reviews").json()["reviews"]
        assert len(rows) == 1
        assert rows[0]["schema"] == "local_review_event_v3"
        assert rows[0]["review_format"] == "answer_check_v1"
        assert rows[0]["decisions"] == {"answer_verdict": "yes"}
        assert rows[0]["actor_type"] == "agent_ui_test"
        assert rows[0]["review_scope"] == "overall_answer_grounding_review"
        assert "full" in rows[0]["inspected_text_sections"]
        assert not rows[0]["eligible_for_final_evaluation"] and not rows[0]["G2_alignment_audit"]
        # The positive task has concrete labels, both required quotes, and a fresh selection.
        expect(page.locator(".rf-evidence blockquote")).to_have_count(2)
        expect(page.get_by_text("回答有依据", exact=True)).to_be_visible()
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator("details[open]")).to_have_count(0)
        expect(page.locator("textarea")).to_have_count(0)
        page.screenshot(path=str(output / "positive.png"), full_page=True)
        choose(page, "unsure")
        page.locator("textarea").fill("未保存草稿")
        other_context = browser.new_context()
        other = other_context.new_page()
        open_page(other, batch)
        expect(other.locator(".rf-item-heading")).to_contain_text("第 2 / 6 项")
        choose(other, "issue")
        other.locator("textarea").fill("另一浏览器的测试记录")
        save(other)
        expect(other.locator(".rf-item-heading")).to_contain_text("第 3 / 6 项")
        expect(page.get_by_role("alert")).to_contain_text("已有新的共享记录", timeout=10000)
        expect(page.locator("textarea")).to_have_value("未保存草稿")
        expect(page.get_by_role("button", name="保存，", exact=False)).to_be_disabled()
        page.get_by_role("button", name="放下当前草稿，载入最新记录").click()
        expect(page.locator("textarea")).to_have_value("另一浏览器的测试记录")
        save(page)
        expect(page.locator(".rf-item-heading")).to_contain_text("第 3 / 6 项")
        rows = page.request.get(batch + "api/reviews").json()["reviews"]
        row = next(r for r in rows if r["task_id"] == packet["tasks"][1]["id"])
        source = next(r for r in packet["records"] if r["id"] == packet["tasks"][1]["record_id"])
        assert row["evidence_sets"] == source["evidence_sets"]
        assert "full" not in row["inspected_text_sections"]
        for item in range(3, 7):
            expect(page.locator(".rf-item-heading")).to_contain_text(f"第 {item} / 6 项")
            choose(page, "unsure")
            save(page)
        expect(page.get_by_role("heading", name="这一组已填完")).to_be_visible()
        expect(page.locator(".rf-count")).to_contain_text("本组已填 6 / 6")
        page.get_by_role("button", name="查看本组记录").click()
        expect(page.locator('input[value="yes"]')).to_be_checked()
        open_page(page, base + "/supplement/")
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator(".rf-count")).to_contain_text("本组已填 0 / 6")
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(output / f"mobile-{width}.png"), full_page=True)

        # Legacy drafts and saved records keep their original meaning and version.
        legacy_url = base + "/supplement/batch-016/"
        info = page.request.get(legacy_url + "api/session").json()
        legacy_packet = page.request.get(legacy_url + "packet.json").json()
        task_id = legacy_packet["tasks"][0]["id"]
        old_body = {"packet_id": info["packet_id"], "mode": "ui_test", "task_id": task_id,
                    "base_record_id": None, "decisions": {key: "yes" for key in ("source_match", "sufficiency", "answer_accuracy")},
                    "confirmed": True, "inspected_text_sections": ["full"], "note": "保留旧备注"}
        response = page.request.post(legacy_url + "api/reviews", data=old_body,
                                     headers={"X-Review-Token": info["token"]})
        assert response.status == 201
        old_row = response.json()
        key = f'review-shared-v1:ui_test:{info["packet_id"]}:{task_id}'
        page.evaluate("([key, row]) => localStorage.setItem(key, JSON.stringify({draft:row,dirty:true,base_record_id:row.record_id}))", [key, old_row])
        open_page(page, legacy_url)
        expect(page.locator(".rf-item-heading")).to_contain_text("第 1 / 6 项")
        expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
        expect(page.locator("textarea")).to_have_value("保留旧备注")
        expect(page.get_by_text("之前的三项填写已保留", exact=True)).to_be_visible()
        archive_key = f'review-legacy-draft-archive-v1:ui_test:{info["packet_id"]}:{task_id}'
        archived = page.evaluate("key => JSON.parse(localStorage.getItem(key))", archive_key)
        assert archived["draft"]["decisions"] == old_body["decisions"]
        choose(page, "unsure")
        save(page)
        expect(page.locator(".rf-item-heading")).to_contain_text("第 2 / 6 项")
        archived_after = page.evaluate("key => JSON.parse(localStorage.getItem(key))", archive_key)
        assert archived_after == archived
        new_row = next(r for r in page.request.get(legacy_url + "api/reviews").json()["reviews"] if r["task_id"] == task_id)
        assert new_row["decisions"] == {"answer_verdict": "unsure"}
        assert new_row["note"] == "保留旧备注"
        assert new_row["record_id"] != old_row["record_id"]
        assert old_row["schema"] == "local_review_event_v2"
        assert "review_format" not in old_row
        for number in range(2, 17):
            open_page(page, base + f"/supplement/batch-{number:03d}/")
            expect(page.locator("fieldset")).to_have_count(1)
            expect(page.locator('input[type="radio"]:checked')).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        (output / "result.json").write_text(json.dumps({
            "status": "passed", "mode": "ui_test", "human_reviews_generated": 0,
            "batch_routes": 16, "console_errors": errors,
            "checks": ["three explicit steps", "one required choice", "conditional optional note", "simplified Chinese",
                       "absence full-text gate", "draft reload", "shared save and stale conflict", "original evidence sets",
                       "six-item completion", "resume unfinished batch", "legacy draft archive without inferred votes",
                       "legacy and current records coexist", "mobile widths 320 and 390"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        other_context.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8892")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.base.rstrip("/"), args.output)
    print("Guided review browser checks passed; only ui_test records were written.")
