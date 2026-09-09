"""Verify shared progress and stale-draft protection across isolated browser contexts."""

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
        contexts = [browser.new_context(viewport={"width": 1440, "height": 1000}) for _ in range(2)]
        pages = [context.new_page() for context in contexts]
        a, b = pages
        errors = []
        for page in pages:
            page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            session = a.request.get(base + "/api/session").json()
            assert session["mode"] == "ui_test" and session["progress_scope"] == "shared"
            packet = a.request.get(base + "/packet.json").json()
            total = len(packet["tasks"])
            assert a.request.get(base + "/api/reviews").json()["reviews"] == [], (
                "Use a fresh ui_test state"
            )
            for page in pages:
                page.goto(base.rstrip("/") + "/", wait_until="networkidle")
                expect(page.locator(".header-progress")).to_contain_text(f"0 / {total}")
                expect(page.get_by_role("dialog")).to_be_hidden()
                expect(page.get_by_label("你的称呼", exact=True)).to_have_count(0)
                expect(page.get_by_role("button", name="保存并下一项", exact=True)).to_be_enabled()
                for i in range(3):
                    page.get_by_role("radiogroup").nth(i).get_by_role(
                        "radio", name="是", exact=True
                    ).check()
                page.get_by_role("checkbox").check()
            a.get_by_label("补充说明", exact=False).fill("client A saved opinion")
            b.get_by_label("补充说明", exact=False).fill("client B unsaved draft")
            a.get_by_role("button", name="仅保存", exact=True).click()
            expect(a.locator(".header-progress")).to_contain_text(f"1 / {total}")
            expect(b.locator(".header-progress")).to_contain_text(f"1 / {total}", timeout=10000)
            expect(b.get_by_role("alert")).to_contain_text("这项已有新的保存记录")
            expect(b.get_by_label("补充说明", exact=False)).to_have_value("client B unsaved draft")
            b.get_by_role("button", name="仅保存", exact=True).click()
            expect(b.get_by_role("status")).to_contain_text("未保存")
            assert (
                a.request.get(base + "/api/reviews").json()["reviews"][0]["note"]
                == "client A saved opinion"
            )
            b.screenshot(path=str(output / "conflict.png"), full_page=True)
            b.get_by_role("button", name="载入最新记录", exact=True).click()
            expect(b.get_by_label("补充说明", exact=False)).to_have_value("client A saved opinion")
            expect(b.get_by_role("alert")).to_have_count(0)
            b.get_by_label("补充说明", exact=False).fill("client B after loading latest")
            b.get_by_role("button", name="仅保存", exact=True).click()
            expect(b.get_by_role("status")).to_contain_text("已保存")
            expect(a.get_by_label("补充说明", exact=False)).to_have_value(
                "client B after loading latest", timeout=10000
            )
            b.reload(wait_until="networkidle")
            expect(b.get_by_label("补充说明", exact=False)).to_have_value(
                "client B after loading latest"
            )
            a.screenshot(path=str(output / "shared-desktop.png"), full_page=True)
            report["checks"].extend(
                [
                    "No identity dialog or name field; both browsers load automatically",
                    "Saved progress synchronizes across isolated contexts without reloading",
                    "A stale draft survives polling; its save receives a conflict and cannot replace newer data",
                    "Explicit reload permits editing the newest record; the other browser updates automatically",
                    "Reload does not resurrect a stale local draft",
                ]
            )
            bundle = a.request.get(base + "/api/export").json()
            assert bundle["schema"] == "local_review_export_v2"
            assert "reviewer" not in bundle and len(bundle["reviews"]) == 1
            assert all(
                row["actor_type"] == "agent_ui_test" and not row["G2_alignment_audit"]
                for row in bundle["reviews"]
            )
            assert errors == []
            report.update(status="passed", packet_id=packet["packet_id"])
        except BaseException as error:
            report.update(status="failed", error=repr(error))
            b.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            report["browser_errors"] = errors
            (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
            browser.close()
    print(json.dumps(report))


if __name__ == "__main__":
    main()
