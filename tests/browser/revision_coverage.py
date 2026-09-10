"""Check coverage filters, source warnings, diffs and shared-review navigation (ui_test only)."""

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
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            assert page.request.get(base + "/api/session").json()["mode"] == "ui_test"
            before = page.request.get(base + "/api/reviews").json()
            calibrated = bool(page.request.get(base + "/coverage/coverage.json").json().get("calibration_note"))
            page.goto(base + "/?view=coverage", wait_until="networkidle")
            expect(page.locator(".coverage-list h2")).to_have_text("符合条件 12 例")
            expect(page.locator(".coverage-detail-title h2")).to_contain_text("冰箱")
            expect(page.locator(".coverage-results tbody tr")).to_have_count(3)
            expect(page.locator(".coverage-added").first).to_be_visible()
            page.screenshot(path=str(output / "desktop.png"), full_page=True)
            page.get_by_label("改动比例（粗算）", exact=True).select_option("extreme")
            expect(page.get_by_text("当前组合还没有案例", exact=True)).to_be_visible()
            expect(page.locator(".coverage-results")).to_have_count(0)
            page.get_by_role("button", name="清除筛选", exact=True).click()
            page.get_by_label("数据来源", exact=True).select_option("no_op")
            expect(page.locator(".coverage-list h2")).to_have_text("符合条件 6 例")
            expect(page.locator(".coverage-detail-title")).to_contain_text("完全不改")
            expect(page.locator(".coverage-results tbody tr").first).to_contain_text("0.0%")
            page.get_by_label("数据来源", exact=True).select_option("controlled")
            page.get_by_label("改动类型", exact=True).select_option("move")
            page.get_by_label("语言", exact=True).select_option("zh")
            page.get_by_label("操作位置（人为）", exact=True).select_option("middle")
            expect(page.locator(".coverage-list h2")).to_have_text("符合条件 12 例")
            expect(page.locator(".coverage-detail-title")).to_contain_text("移动文字块")
            expect(page.locator(".coverage-removed").first).to_be_visible()
            page.get_by_role("button", name="展开全文", exact=True).click()
            expect(page.get_by_role("button", name="收起全文", exact=True)).to_be_visible()
            page.get_by_role("button", name="清除筛选", exact=True).click()
            page.get_by_label("数据来源", exact=True).select_option("natural")
            page.get_by_label("语言", exact=True).select_option("en")
            page.get_by_label("改动比例（粗算）", exact=True).select_option("large")
            expect(page.get_by_text("已发现的来源问题：", exact=True)).to_be_visible()
            expect(page.locator(".coverage-detail")).to_contain_text("公式被压平成普通文字")
            page.get_by_role("button", name="清除筛选", exact=True).click()
            page.get_by_label("数据来源", exact=True).select_option("natural")
            page.get_by_label("文章", exact=True).fill("電梯" if calibrated else "自行车")
            expect(page.locator(".coverage-list h2")).to_have_text("符合条件 2 例")
            if calibrated:
                page.get_by_label("改动比例（粗算）", exact=True).select_option("small")
                expect(page.locator(".coverage-list h2")).to_have_text("符合条件 1 例")
            expect(page.locator(".coverage-failure")).to_be_visible()
            page.locator(".coverage-results summary").click()
            expect(page.locator(".coverage-results")).to_contain_text(
                "token count 411" if calibrated else "actual_tokens=513"
            )
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            page.screenshot(path=str(output / "mobile.png"), full_page=True)
            page.get_by_role("link", name="← 返回研究进度", exact=True).click()
            expect(page.get_by_role("heading", level=1)).to_contain_text("先核对 3 个问题")
            page.get_by_role("link", name="之前的核对记录", exact=True).click()
            expect(page.locator(".header-progress")).to_contain_text("/ 18")
            expect(page.get_by_label("你的称呼", exact=True)).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            page.screenshot(path=str(output / "shared-mobile.png"), full_page=True)
            assert page.request.get(base + "/api/reviews").json() == before
            assert not errors, errors
            report.update(status="passed", checks=[
                "12 natural and 6 separate no-op cases; Chinese large edit selected initially",
                "Natural >50% gap shown without stale results; operation/location/language filters",
                "Known movement highlights and full-text toggle; data-specific formula warning",
                "CDC limit failure visible with measured count; 390px page and shared review fit",
                "Shared packet progress unchanged; no identity prompt or review writes",
            ])
        except BaseException as error:
            report.update(status="failed", error=repr(error))
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()


if __name__ == "__main__":
    main()
