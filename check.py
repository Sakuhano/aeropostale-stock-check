import os
import sys
import requests

PID = "60177147"
SIZE = "9600"
COLOR = "47"
PAGE = "https://www.aeropostale.com/chicago-bears-tattoo-mesh-top/60177147.html"
URL = (
    "https://www.aeropostale.com/on/demandware.store/Sites-aeropostale-Site/"
    "default/Product-Variation?pid=" + PID
    + "&dwvar_" + PID + "_size=" + SIZE
    + "&dwvar_" + PID + "_color=" + COLOR
    + "&detail"
)

topic = os.environ["NTFY_TOPIC"]
manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"


def ping(msg, title="Aero restock"):
    requests.post(
        "https://ntfy.sh/" + topic,
        data=msg.encode("utf-8"),
        headers={"Title": title, "Click": PAGE},
    )


headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

r = requests.get(URL, timeout=30, headers=headers)

if r.status_code != 200:
    print("HTTP", r.status_code)
    if manual:
        ping("Site returned HTTP " + str(r.status_code) + " (may be blocking GitHub)", "Aero problem")
    sys.exit(0)

t = r.text.lower()
sold_out = any(k in t for k in ["out of stock", "sold out", "notify me", "unavailable"])
can_buy = "add to bag" in t
in_stock = can_buy and not sold_out
print("can_buy", can_buy, "sold_out", sold_out)

if manual:
    ping(
        "Test: add_to_bag=" + str(can_buy)
        + ", sold_out_text=" + str(sold_out)
        + ", in_stock=" + str(in_stock),
        "Aero test",
    )

if in_stock:
    ping("XL is back in stock! Tap to open.")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write("found=true\n")
