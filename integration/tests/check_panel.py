#!/usr/bin/env python3
"""Checks the panel of the verifier page in a real browser, with answers that the ML service gave (integration/examples).

    cp integration/tests/panel_page.tsx frontend/src/app/panel-test/page.tsx
    cd frontend && npx next dev &
    python integration/tests/check_panel.py http://localhost:3000/panel-test pictures      (needs: pip install playwright)
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL, PICTURES = sys.argv[1], Path(sys.argv[2])
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
sent, asked = [], []


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))["answer"]


def view(cid, state="DONE", result=None, error=None, decision=None):
    return {"campaignId": cid, "state": state, "changedAt": "2026-12-28T10:00:00Z", "error": error, "result": result, "decision": decision}


ANSWERS = {"none": view("none", "NONE"), "running": view("running", "RUNNING"), "failed": view("failed", "FAILED", error="The campaign was not found."),
           "low": view("low", result=example("1-honest")), "high": view("high", result=example("2-false-claims")),
           "linked": view("linked", result=example("4-shared-payment-number"))}
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}


def backend(route):
    """Stands for Spring Boot."""
    r = route.request
    if r.method == "OPTIONS":
        return route.fulfill(status=204, headers=CORS)
    cid = r.url.split("/campaigns/")[1].split("/")[0]
    asked.append((r.method, cid, r.headers.get("authorization")))
    if cid not in ANSWERS:
        return route.abort()
    if r.method == "PUT":
        body = json.loads(r.post_data)
        sent.append(body)
        ANSWERS[cid] = ANSWERS[cid] | {"decision": {"outcome": body["outcome"], "wrongSignals": body["wrong_signals"], "decidedBy": "v", "decidedAt": "2026-12-28T10:00:00Z"}}
    elif r.method == "POST":
        ANSWERS[cid] = view(cid, "WAITING")
    route.fulfill(status=200, headers=CORS, json=ANSWERS[cid])


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1000, "height": 900})
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.route("**/api/v1/campaigns/**", backend)
    page.goto(URL, timeout=120_000)
    box = page.get_by_test_id
    PICTURES.mkdir(parents=True, exist_ok=True)

    expect(box("low").get_by_text("Low concern", exact=True)).to_be_visible(timeout=60_000)
    expect(box("high").get_by_text("High concern", exact=True)).to_be_visible()
    expect(box("failed").get_by_text("The campaign was not found.")).to_be_visible()
    expect(box("running").get_by_text("The documents are being checked")).to_be_visible()
    expect(box("offline").get_by_text("Unable to reach the Aastha server")).to_be_visible()
    expect(box("linked").get_by_text("Dialysis for Rafiqul")).to_be_visible()
    expect(box("high").get_by_text(ANSWERS["high"]["result"]["disclaimer"])).to_be_visible()
    assert all(a[2] == "Bearer test" for a in asked), asked
    page.screenshot(path=PICTURES / "panel.png", full_page=True)

    # Bangla
    box("high").get_by_role("button", name="বাংলায় দেখুন").click()
    expect(box("high").get_by_text(ANSWERS["high"]["result"]["signals"][0]["message_bn"])).to_be_visible()
    box("high").screenshot(path=PICTURES / "panel-bangla.png")

    # the finding of the verifier, with the keyboard
    save = box("high").get_by_role("button", name="Save finding")
    expect(save).to_be_disabled()
    box("high").get_by_label("This is wrong").first.check()
    box("high").get_by_role("radio", name="Genuine", exact=True).focus()
    page.keyboard.press("ArrowRight")
    save.click()
    expect(box("high").get_by_text("Your finding is saved: Not genuine")).to_be_visible()
    expect(box("high").get_by_text("Marked as wrong").first).to_be_visible()
    assert sent == [{"outcome": "faulty", "wrong_signals": [ANSWERS["high"]["result"]["signals"][0]["code"]]}], sent
    box("high").screenshot(path=PICTURES / "panel-saved.png")
    box("high").get_by_role("button", name="Change").click()
    expect(box("high").get_by_role("radio", name="Not genuine")).to_be_checked()

    # a check that is started here appears without a reload
    box("none").get_by_role("button", name="Check now").click()
    expect(box("none").get_by_text("The documents are being checked")).to_be_visible()
    ANSWERS["none"] = view("none", result=example("1-honest"))
    expect(box("none").get_by_text("Low concern", exact=True)).to_be_visible(timeout=10_000)

    # a phone
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= 375"), "the page is wider than the phone"
    page.screenshot(path=PICTURES / "panel-phone.png", full_page=True)
    assert not problems, problems
    browser.close()
print("all checks of the panel passed")
