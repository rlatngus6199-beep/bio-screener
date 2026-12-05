"""Fetch last price, market cap and daily % change for every ticker in site/raw.txt.

Source: Nasdaq stock screener (covers NASDAQ, NYSE and AMEX listings) in one request.
Usage:  python3 collector/collect_prices.py site/raw.txt data/prices.json
On any failure the old prices.json is kept, so the site never loses data.
"""
import json, sys, urllib.request, datetime

URL = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
       "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}


def num(s):
    s = (s or "").replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def main(raw, out):
    tick = [ln.split("|")[0] for ln in open(raw, encoding="utf-8") if ln.strip()]
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers=HDR), timeout=60) as r:
            rows = json.load(r)["data"]["rows"]
    except Exception as e:  # keep the previous file
        print("price fetch failed, keeping old data:", e)
        return
    by = {x["symbol"].strip().upper(): x for x in rows}
    q = {}
    for t in tick:
        x = by.get(t) or by.get(t.replace(".", "/"))
        if not x:
            continue
        price, cap, pct = num(x.get("lastsale")), num(x.get("marketCap")), num(x.get("pctchange"))
        if price is None:
            continue
        q[t] = [round(price, 2), round(cap / 1e6, 1) if cap else None, round(pct, 2) if pct is not None else None]
    if len(q) < len(tick) * 0.5:  # something is off with the source; do not overwrite
        print(f"only {len(q)}/{len(tick)} tickers matched, keeping old data")
        return
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    json.dump({"generated": now, "source": "Nasdaq screener", "q": q}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: {len(q)}/{len(tick)} tickers")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
