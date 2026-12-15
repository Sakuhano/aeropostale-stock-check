import os
import sys
import datetime
import requests
from playwright.sync_api import sync_playwright

PID = "60177147"
COLOR = "47"
TARGET = "9600"   # XL
COMPARE = "9500"  # L, shown only in the manual test
PAGE = (
    "https://www.aeropostale.com/chicago-bears-tattoo-mesh-top/"
    + PID + ".html?dwvar_" + PID + "_color=" + COLOR
)

# Daily "still watching" message: sent by the run that starts during this
# UTC hour, in the first 15 minutes. 15 UTC is about 10-11 AM US Eastern.
HEARTBEAT_HOUR_UTC = 15

topic = os.environ["NTFY_TOPIC"]
manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

now = datetime.datetime.utcnow()
heartbeat = (now.hour == HEARTBEAT_HOUR_UTC and now.minute < 15) and not manual

# Classes the site puts on a size button that is sold out.
SOLD_OUT_CLASSES = ("unavailable", "notifymeenabled")


def ping(msg, title="Aero restock"):
    requests.post(
        "https://ntfy.sh/" + topic,
        data=msg.encode("utf-8"),
        headers={"Title": title, "Click": PAGE},
    )


def size_status(page, code):
    selector = (
        '[href*="size=' + code + '"], '
        '[data-value="' + code + '"], '
        '[data-attr-value="' + code + '"]'
    )
    el = page.locator(selector).first
    if el.count() == 0:
        return None, ""
    cls = el.get_attribute("class") or ""
    tokens = [t.lower() for t in cls.split()]
    sold_out = any(t in SOLD_OUT_CLASSES for t in tokens)
    return (not sold_out), cls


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
        if manual or heartbeat:
            ping("Page failed to load: " + str(e)[:200], "Aero problem")
        browser.close()
        sys.exit(0)

    print("status", status, "title", title)

    if status != 200 or "access denied" in title.lower():
        if manual or heartbeat:
            ping(
                "Blocked. HTTP " + str(status) + ", title: " + title[:80],
                "Aero problem",
            )
        browser.close()
        sys.exit(0)

    xl_ok, xl_cls = size_status(page, TARGET)
    print("XL in stock:", xl_ok, "| classes:", xl_cls)

    if manual:
        l_ok, l_cls = size_status(page, COMPARE)
        ping(
            "HTTP " + str(status) + " OK\n"
            + "XL in_stock=" + str(xl_ok) + " (classes: " + xl_cls + ")\n"
            + "L in_stock=" + str(l_ok) + " (classes: " + l_cls + ")",
            "Aero test",
        )

    if xl_ok is True:
        ping("XL is back in stock! Tap to open.")
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write("found=true\n")
    elif heartbeat:
        if xl_ok is False:
            ping("Still watching. XL is sold out.", "Aero status")
        else:
            ping(
                "Page loaded but the XL button was not found. "
                "The site layout may have changed.",
                "Aero problem",
            )

    browser.close()
