import os
import sys
import requests
from playwright.sync_api import sync_playwright

PID = "60177147"
COLOR = "47"
TARGET = "9600"   # XL
COMPARE = "9500"  # L, used only in the manual test
PAGE = (
    "https://www.aeropostale.com/chicago-bears-tattoo-mesh-top/"
    + PID + ".html?dwvar_" + PID + "_color=" + COLOR
)

topic = os.environ["NTFY_TOPIC"]
manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

BAD_WORDS = [
    "unselectable", "disabled", "soldout", "sold-out", "sold_out",
    "out-of-stock", "outofstock", "unavailable", "not-available",
]


def ping(msg, title="Aero restock"):
    requests.post(
        "https://ntfy.sh/" + topic,
        data=msg.encode("utf-8"),
        headers={"Title": title, "Click": PAGE},
    )


def get_size(page, size_code):
    selector = (
        '[href*="size=' + size_code + '"], '
        '[data-value="' + size_code + '"], '
        '[data-attr-value="' + size_code + '"]'
    )
    el = page.locator(selector).first
    if el.count() == 0:
        return False, "", False
    html = el.evaluate("e => e.outerHTML")[:400]
    info = html.lower()
    aria = (el.get_attribute("aria-disabled") or "").lower()
    ok = (not any(w in info for w in BAD_WORDS)) and aria != "true"
    return True, html, ok


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        viewport={"width": 1280, "height": 900},
        locale="en-US",
    )
    page = context.new_page()

    try:
        resp = page.goto(PAGE, wait_until="domcontentloaded", timeout=60000)
        status = resp.status if resp else 0
        page.wait_for_timeout(6000)
        title = page.title()
    except Exception as e:
        print("Load error:", e)
        if manual:
            ping("Page failed to load: " + str(e)[:200], "Aero problem")
        browser.close()
        sys.exit(0)

    print("status", status, "title", title)

    blocked = status != 200 or "access denied" in title.lower()
    if blocked:
        if manual:
            ping(
                "Blocked. HTTP " + str(status) + ", title: " + title[:80],
                "Aero problem",
            )
        browser.close()
        sys.exit(0)

    xl_found, xl_html, xl_ok = get_size(page, TARGET)
    print("XL", xl_found, xl_ok, xl_html)

    if manual:
        l_found, l_html, l_ok = get_size(page, COMPARE)
        print("L", l_found, l_ok, l_html)
        ping(
            "HTTP " + str(status) + " (page loaded OK)\n"
            + "XL found=" + str(xl_found) + " in_stock=" + str(xl_ok)
            + "\nXL html: " + xl_html[:350]
            + "\n\nL found=" + str(l_found) + " in_stock=" + str(l_ok)
            + "\nL html: " + l_html[:350],
            "Aero test",
        )

    if xl_found and xl_ok:
        ping("XL is back in stock! Tap to open.")
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write("found=true\n")

    browser.close()
