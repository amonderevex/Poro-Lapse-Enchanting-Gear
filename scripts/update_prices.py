#!/usr/bin/env python3
"""Cache one daily US Normal Alliance snapshot for learned enchant material estimates."""
import json
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
MARKET = "us-2-111"
API = "https://auctionhouse.tk.gg/api/m/" + MARKET
PRICE_FILE = ROOT / "prices.json"


def positive_int(x):
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def build_snapshot(market, data, now):
    h = market.get("house", {})
    if h.get("key") != MARKET or h.get("region") != "us" or h.get("grp") != 2 or h.get("house") != 111 or h.get("faction") != "alliance":
        raise ValueError("Unexpected market; refusing to publish prices for the wrong house")
    timestamp = market.get("t")
    if not positive_int(timestamp) or not -300000 <= now - timestamp <= 36 * 60 * 60 * 1000:
        raise ValueError("Market snapshot is absent or outdated")
    columns = market.get("f", [])
    if not all(k in columns for k in ("ask", "listed")) or not isinstance(market.get("items"), list):
        raise ValueError("Market response has unexpected schema")
    ask_idx, listed_idx = columns.index("ask"), columns.index("listed")
    needed = {choice["id"] for r in data["recipes"] if r.get("isEnchant")
              for mat in r.get("materials", [])
              for choice in mat.get("choices", []) if positive_int(choice.get("id"))}
    if not needed:
        raise ValueError("No learned enchant reagents were found")
    items = {}
    for item in market["items"]:
        item_id = item.get("id")
        if item_id not in needed:
            continue
        o = item.get("o", [])
        if len(o) <= max(ask_idx, listed_idx):
            continue
        ask, listed = o[ask_idx], o[listed_idx]
        if not positive_int(ask) or not positive_int(listed):
            continue
        samples = [p for p in item.get("s", [])[-24:] if positive_int(p)]
        price = round(statistics.median(samples)) if samples else ask
        items[str(item_id)] = {"unitCopper": price, "listed": listed}
    if not items:
        raise ValueError("No material prices returned; keeping previous cache")
    return {"schemaVersion": 1, "market": MARKET, "snapshotAt": timestamp,
            "method": "median of hourly lowest buyouts over 24h, or latest ask if no history",
            "items": items}


def main():
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    req = Request(API, headers={"Accept": "application/json", "User-Agent": "PoroLapseEnchanting/1.0 (daily material cost estimates; github.com/amonderevex/Poro-Lapse-Enchanting-Gear)"})
    with urlopen(req, timeout=60) as res:
        market = json.load(res)
    snapshot = build_snapshot(market, data, int(time.time() * 1000))
    tmp = PRICE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(PRICE_FILE)
    print("Saved", len(snapshot["items"]), "reagent prices from", snapshot["market"])


if __name__ == "__main__":
    main()
