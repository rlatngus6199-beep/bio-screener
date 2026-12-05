"""Fetch last price, market cap and daily % change for every ticker in site/raw.txt.

Source: Nasdaq stock screener (covers NASDAQ, NYSE and AMEX listings) in one request.
Usage:  python3 collector/collect_prices.py site/raw.txt data/prices.json [data/universe.json]
On any failure the old prices.json is kept, so the site never loses data.

With a universe file it also keeps site/raw.txt current:
  - adds newly listed drug developers (IPO this or last year, Nasdaq industry
    "Pharmaceutical Preparations" or "Biological Products", market cap >= $20M), area "x" (unclassified)
  - removes tickers that have been missing from the Nasdaq list for 10 runs in a row (delisted / renamed)
"""
import json, re, sys, urllib.request, datetime

URL = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
       "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}


def num(s):
    s = (s or "").replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


IND = ("Pharmaceutical Preparations", "Biological Products")


def fmt_cap(m):
    return f"{m/1e6:.2f}T" if m >= 1e6 else f"{m/1e3:.2f}B" if m >= 1e3 else f"{m:.1f}M"


def universe(raw, by, path, today):
    u = json.load(open(path, encoding="utf-8")) if __import__("os").path.exists(path) else {"missing": {}, "log": []}
    lines = [ln.rstrip("\n") for ln in open(raw, encoding="utf-8") if ln.strip()]
    have = {ln.split("|")[0] for ln in lines}
    keep = []
    for ln in lines:
        t = ln.split("|")[0]
        if t in by or t.replace(".", "/") in by:
            u["missing"].pop(t, None); keep.append(ln); continue
        n = u["missing"].get(t, 0) + 1
        if n >= 10:
            u["log"].append([today, "remove", t, ln.split("|")[1]]); u["missing"].pop(t, None)
            print("removed (missing 10 runs):", t)
        else:
            u["missing"][t] = n; keep.append(ln)
            print(f"not in Nasdaq list ({n}/10):", t)
    year = int(today[:4]); added = 0
    for sym, x in sorted(by.items()):
        if sym in have or "^" in sym or "/" in sym or added >= 10:
            continue
        ipo = str(x.get("ipoyear") or "")
        cap = num(x.get("marketCap")) or 0
        if any(k in (x.get("industry") or "") for k in IND) and ipo.isdigit() and int(ipo) >= year - 1 and cap >= 20e6:
            name = (x.get("name") or sym).replace("|", " ")
            name = re.split(r"\s+(common|ordinary|american depositary|class [a-z]\b|units?\b)", name, flags=re.I)[0]
            keep.append(f"{sym}|{name.strip()}|{fmt_cap(cap/1e6)}|x")
            u["log"].append([today, "add", sym, name.strip()]); added += 1
            print("added new listing:", sym, name)
    u["log"] = u["log"][-200:]
    open(raw, "w", encoding="utf-8").write("\n".join(keep) + "\n")
    json.dump(u, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(raw, out, upath=None):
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
    if upath:
        universe(raw, by, upath, now)
    at = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    json.dump({"generated": now, "at": at, "source": "Nasdaq screener", "q": q}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: {len(q)}/{len(tick)} tickers")


if __name__ == "__main__":
    main(*sys.argv[1:4])
