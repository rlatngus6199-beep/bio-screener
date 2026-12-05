"""Daily closing prices for the detail-window chart and the track record.

Weekly (or when a file is missing): download 1 year of daily closes per ticker (Yahoo chart API,
Nasdaq historical API as fallback) into data/history/TICKER.json = {"d": [dates], "c": [closes]}.
Every other day: append the latest close from data/prices.json.

Usage: python3 collector/collect_history.py site/raw.txt data/prices.json data/history [--full]
"""
import json, os, sys, time, datetime, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
       "Accept": "application/json, text/plain, */*"}
KST = datetime.timezone(datetime.timedelta(hours=9))


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=30) as r:
        return json.load(r)


def yahoo(t):
    j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t.replace('.', '-')}?range=1y&interval=1d")
    r = j["chart"]["result"][0]
    ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
    d = [datetime.datetime.fromtimestamp(x, datetime.timezone.utc).strftime("%Y-%m-%d") for x in ts]
    return [(a, round(b, 4)) for a, b in zip(d, cl) if b is not None]


def nasdaq(t):
    frm = (datetime.date.today() - datetime.timedelta(days=370)).isoformat()
    j = get(f"https://api.nasdaq.com/api/quote/{t}/historical?assetclass=stocks&fromdate={frm}&limit=400")
    rows = j["data"]["tradesTable"]["rows"]
    out = []
    for x in rows:
        m, d, y = x["date"].split("/")
        out.append((f"{y}-{m}-{d}", float(x["close"].replace("$", "").replace(",", ""))))
    return sorted(out)


def main(raw, prices, folder, full=False):
    os.makedirs(folder, exist_ok=True)
    tick = [ln.split("|")[0] for ln in open(raw, encoding="utf-8") if ln.strip()]
    pr = json.load(open(prices, encoding="utf-8"))["q"] if os.path.exists(prices) else {}
    today = datetime.datetime.now(KST).date()
    us_day = today - datetime.timedelta(days=1)  # morning in Korea = yesterday's US close
    full = full or today.weekday() == 0  # Monday: full refresh
    ok = fail = 0
    for t in tick + ["XBI"]:  # XBI = biotech ETF benchmark, refreshed in full every day
        p = os.path.join(folder, f"{t}.json")
        pts = None
        if full or t == "XBI" or not os.path.exists(p):
            for src in (yahoo, nasdaq):
                try:
                    pts = src(t)
                    if pts: break
                except Exception:
                    pts = None
            time.sleep(0.25)
            if not pts:
                fail += 1
                if not os.path.exists(p):
                    continue
        if pts is None:
            h = json.load(open(p, encoding="utf-8"))
            pts = list(zip(h["d"], h["c"]))
        q = pr.get(t)
        if q and t != "XBI" and us_day.weekday() < 5:
            ds = us_day.isoformat()
            pts = [x for x in pts if x[0] != ds] + [(ds, q[0])]
        pts = sorted(dict(pts).items())[-400:]
        json.dump({"d": [a for a, _ in pts], "c": [b for _, b in pts]}, open(p, "w"), separators=(",", ":"))
        ok += 1
    print(f"history: {ok} tickers written, {fail} downloads failed (full={full})")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(*a[:3], full="--full" in sys.argv)
