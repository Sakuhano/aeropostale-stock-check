import os
import re
import sys
import requests
from playwright.sync_api import sync_playwright

PID = "60177147"
COLOR = "47"
SIZES = [("XL", "9600"), ("L", "9500")]
PAGE = (
    "https://www.aeropostale.com/chicago-bears-tattoo-mesh-top/"
    + PID + ".html?dwvar_" + PID + "_color=" + COLOR
)

topic = os.environ["NTFY_TOPIC"]
manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

if not manual:
    print("Discovery mode: scheduled runs do nothing.")
    sys.exit(0)

SKIP = ["href", "data-lgimg", "src", "srcset", "style"]
STOCK_RE = re.compile(
    r"stock|few left|sold out|unavailable|notify me|out of|only \d|low stock",
    re.I,
)

JS = """
(e, skip) => {
  const get = n => {
    if (!n) return null;
    const attrs = {};
    for (const a of Array.from(n.attributes)) {
      if (!skip.includes(a.name)) attrs[a.name] = a.value.slice(0, 80);
    }
    return {tag: n.tagName, attrs: attrs};
  };
  return {el: get(e), parent: get(e.parentElement)};
}
"""


def ping(msg, title="Aero test"):
    requests.post(
        "https://ntfy.sh/" + topic,
        data=msg.encode("utf-8"),
        headers={"Title": title, "Click": PAGE},
    )


def flatten(d):
    flat = {}
    for level in ("el", "parent"):
        node = d.get(level)
        if not node:
            continue
        flat[level + ".tag"] = node["tag"]
        for k, v in node["attrs"].items():
            flat[level + "." + k] = v
    return flat


def collect(page, code):
    page.goto(PAGE, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(5000)
    selector = (
        '[href*="size=' + code + '"], '
        '[data-value="' + code + '"], '
        '[data-attr-value="' + code + '"]'
    )
    el = page.locator(selector).first
    if el.count() == 0:
        return None
    flat = flatten(el.evaluate(JS, SKIP))
    clicked = "yes"
    try:
        el.click(timeout=8000)
        page.wait_for_timeout(4000)
    except Exception as e:
        clicked = "no: " + str(e)[:60]

    bags = page.locator(
        "button:has-text('Add To Bag'), button:has-text('Add to Bag')"
    )
    n = bags.count()
    states = []
    for i in range(min(n, 3)):
        try:
            states.append("disabled=" + str(bags.nth(i).is_disabled()))
        except Exception:
            states.append("?")
    bag_info = "buttons=" + str(n) + " " + ",".join(states)

    body = page.inner_text("body")
    lines = []
    for line in body.splitlines():
        line = line.strip()
        if line and len(line) < 120 and STOCK_RE.search(line):
            if line not in lines:
                lines.append(line)
    return {
        "flat": flat,
        "clicked": clicked,
        "bag": bag_info,
        "lines": lines[:8],
    }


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
        results = {}
        for name, code in SIZES:
            results[name] = collect(page, code)
    except Exception as e:
        ping("Failed: " + str(e)[:300], "Aero problem")
        browser.close()
        sys.exit(0)

    browser.close()

xl = results.get("XL")
l_ = results.get("L")
msg = []

if not xl or not l_:
    msg.append("A size button was not found. XL=" + str(bool(xl)) + " L=" + str(bool(l_)))
else:
    a, b = xl["flat"], l_["flat"]
    diffs = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            diffs.append(k + ": XL=" + str(a.get(k)) + " | L=" + str(b.get(k)))
    msg.append("DIFFERENCES XL vs L:")
    msg.extend(diffs if diffs else ["(none)"])
    for name in ("XL", "L"):
        r = results[name]
        msg.append("")
        msg.append(name + " clicked=" + r["clicked"])
        msg.append(name + " bag: " + r["bag"])
        for line in r["lines"]:
            msg.append(name + " text: " + line)

text = "\n".join(msg)
print(text)
ping(text[:3500])
