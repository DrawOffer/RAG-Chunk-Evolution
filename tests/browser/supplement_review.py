"""Exercise absence and conjunctive evidence in an isolated ui_test collection."""

import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    base, directory = sys.argv[1:]
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=False)
    result = {"status": "running", "human_records_created": 0}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        url = base + "/supplement/batch-001/"
        try:
            assert page.request.get(url + "api/session").json()["mode"] == "ui_test"
            assert page.request.get(url + "api/export").json()["reviews"] == []
            page.goto(base + "/supplement/", wait_until="networkidle")
            expect(page.get_by_role("heading", level=1)).to_contain_text("先看 AI 疑点")
            page.locator(".batch").first.click()
            page.wait_for_load_state("networkidle")
            expect(page.get_by_role("radio", checked=True)).to_have_count(0)
            expect(page.get_by_role("checkbox", checked=True)).to_have_count(0)
            expect(page.locator(".active-version mark.evidence")).to_have_count(0)
            for link in page.get_by_role("link", name="本地正文", exact=True).all():
                assert page.request.get(base + link.get_attribute("href")).ok
            for group in page.get_by_role("radiogroup").all():
                group.get_by_role("radio").first.click()
            page.get_by_role("checkbox").check()
            page.get_by_role("button", name="仅保存", exact=True).click()
            expect(page.get_by_role("status")).to_contain_text("展开全文")
            assert page.request.get(url + "api/export").json()["reviews"] == []
            page.get_by_role("button", name="展开全文", exact=True).click()
            page.get_by_role("button", name="仅保存", exact=True).click()
            expect(page.locator(".header-progress")).to_contain_text("1")
            saved = page.request.get(url + "api/export").json()["reviews"][0]
            assert saved["answerable"] is False and saved["evidence_sets"] == [] and saved["evidence"] is None
            assert saved["actor_type"] == "agent_ui_test"
            other = browser.new_page()
            other.goto(url, wait_until="networkidle")
            expect(other.locator(".header-progress")).to_contain_text("1")
            other.close()
            page.get_by_role("button", name="下一项", exact=True).click()
            page.get_by_role("button", name="下一项", exact=True).click()
            expect(page.get_by_role("button", name="依据 2", exact=True)).to_be_visible()
            page.get_by_role("button", name="依据 2", exact=True).click()
            expect(page.locator(".active-version mark.evidence")).to_have_text("Visitors need a ticket.")
            page.get_by_role("button", name="依据 1", exact=True).click()
            expect(page.locator(".active-version mark.evidence")).to_have_text("The entry fee is five.")
            for group in page.get_by_role("radiogroup").all():
                group.get_by_role("radio").first.click()
            page.get_by_role("checkbox").check()
            page.get_by_role("button", name="仅保存", exact=True).click()
            expect(page.locator(".header-progress")).to_contain_text("2")
            reviews = page.request.get(url + "api/export").json()["reviews"]
            assert any(r["answerable"] and len(r["evidence_sets"][0]) == 2 for r in reviews)
            page.screenshot(path=str(output / "multi-desktop.png"), full_page=True)
            page.get_by_role("button", name="下一项", exact=True).click()
            page.get_by_role("button", name="下一项", exact=True).click()
            page.get_by_label("证据组", exact=True).select_option("1")
            expect(page.locator(".active-version mark.evidence")).to_have_text("The roof is blue.")
            expect(page.get_by_role("radio", checked=True)).to_have_count(0)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            page.screenshot(path=str(output / "review-mobile.png"), full_page=True)
            assert not errors, errors
            result.update(status="passed", ui_test_records=len(reviews), checks=[
                "nested routes and local sources", "no prefilled AI judgments", "absence full-scope gate",
                "null evidence export", "shared readback", "conjunctive multi-part highlighting and export",
                "alternative evidence selection", "mobile width", "no page errors"])
        except BaseException as exc:
            result.update(status="failed", error=str(exc))
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            (output / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
            browser.close()


if __name__ == "__main__":
    main()
