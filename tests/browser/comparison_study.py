"""Inspect the study handoff and all six source-bound tasks without writing decisions."""

import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    base, folder = sys.argv[1:]
    output = Path(folder)
    output.mkdir(parents=True, exist_ok=False)
    report = {"status": "running", "human_reviews_created": 0}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            before = {path: page.request.get(base + path + "/api/export").json() for path in ("", "/next")}
            assert all(page.request.get(base + path + "/api/session").json()["mode"] == "ui_test" for path in before)
            page.goto(base + "/?view=study", wait_until="networkidle")
            expect(page.get_by_role("heading", level=1)).to_contain_text("先核对 3 个问题")
            expect(page.get_by_role("status")).to_contain_text(f"{len(before['/next']['reviews'])} / 6")
            expect(page.locator(".study-cards article")).to_have_count(3)
            expect(page.locator(".study-details")).not_to_have_attribute("open", "")
            page.screenshot(path=str(output / "study-desktop.png"), full_page=True)
            page.locator(".study-details summary").click()
            expect(page.locator(".study-details tbody tr")).to_have_count(6)
            expect(page.locator(".study-details")).to_contain_text("25 篇共同子集")
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            page.screenshot(path=str(output / "study-mobile.png"), full_page=True)
            page.locator(".study-primary").click()
            expect(page.locator(".header-progress")).to_contain_text("/ 6")
            expect(page.get_by_label("你的称呼", exact=True)).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            page.screenshot(path=str(output / "review-mobile.png"), full_page=True)
            packet = page.request.get(base + "/next/packet.json").json()
            links = page.get_by_role("link", name="本地正文", exact=True)
            expect(links).to_have_count(2)
            for link in links.all():
                url = link.get_attribute("href")
                assert url.startswith("/next/") and page.request.get(base + url).ok
            page.set_viewport_size({"width": 1440, "height": 1000})
            page.get_by_role("button", name="文章目录", exact=False).click()
            expect(page.get_by_role("dialog")).to_be_visible()
            page.screenshot(path=str(output / "article-directory.png"), full_page=True)
            expect(page.get_by_role("dialog")).to_contain_text("鉛筆")
            expect(page.get_by_role("dialog")).to_contain_text("English")
            page.keyboard.press("Escape")
            while page.get_by_role("button", name="上一项", exact=True).is_enabled():
                page.get_by_role("button", name="上一项", exact=True).click()
            for i in range(6):
                expect(page.locator(".task-nav span")).to_have_text(f"{i + 1} / 6")
                expect(page.locator("mark").first).to_be_visible()
                for link in page.get_by_role("link", name="本地正文", exact=True).all():
                    assert page.request.get(base + link.get_attribute("href")).ok
                if i < 5:
                    page.get_by_role("button", name="下一项", exact=True).click()
            page.screenshot(path=str(output / "english-evidence.png"), full_page=True)
            assert len(packet["tasks"]) == 6
            assert {t["kind"] for t in packet["tasks"]} == {"evidence"}
            assert len(packet["document_order"]) == 3
            for path, bundle in before.items():
                assert page.request.get(base + path + "/api/export").json() == bundle
            assert errors == []
            report.update(status="passed", checks=[
                "Clear three-question handoff and shared six-item progress",
                "Results collapsed initially; full failure counts and common-subset limits visible on request",
                "390px overview and review have no page overflow",
                "New packet source links work under /next; directory exposes Chinese and English tasks",
                "Original and new progress unchanged; no human or test decisions written by this inspection",
            ])
        except BaseException as error:
            report.update(status="failed", error=repr(error))
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            report["browser_errors"] = errors
            (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            browser.close()
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
