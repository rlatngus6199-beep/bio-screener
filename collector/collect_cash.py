"""Cash runway for every ticker, from SEC XBRL company facts (10-Q / 10-K / 20-F).

cash   = cash & equivalents + short-term investments / marketable securities (latest balance sheet)
burn   = operating cash flow per month, from the latest reported period (quarter, half or year)
runway = cash / monthly burn, in months (-1 means operating cash flow is positive)

Usage: python3 collector/collect_cash.py site/raw.txt data/cash.json
Writes {"generated", "source", "c": {TICKER: [cash (millions), monthly burn (millions), runway months, as-of date, currency]}}.
Tickers without SEC XBRL data (some foreign filers) are left out. On a total failure the old file is kept.
"""
import json, sys, time, gzip, urllib.request, urllib.error, datetime

UA = {"User-Agent": "Bioscreener bioscreener-bot@users.noreply.github.com", "Accept-Encoding": "gzip, deflate", "Accept": "application/json"}

CASH_TAGS = [("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
             ("us-gaap", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
             ("us-gaap", "Cash"),
             ("ifrs-full", "CashAndCashEquivalents")]
INV_TAGS = [("us-gaap", "ShortTermInvestments"), ("us-gaap", "MarketableSecuritiesCurrent"),
            ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"),
            ("us-gaap", "HeldToMaturitySecuritiesCurrent"), ("ifrs-full", "CurrentInvestments"),
            ("ifrs-full", "ShorttermDepositsNotClassifiedAsCashEquivalents")]
OCF_TAGS = [("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
            ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
            ("ifrs-full", "CashFlowsFromUsedInOperatingActivities")]


def get(url):
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip" or b[:2] == b"\x1f\x8b":
                    b = gzip.decompress(b)
                return json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = f"HTTP {e.code}"
        except Exception as e:
            err = repr(e)
        time.sleep(2 * (i + 1))
    print("SEC request failed:", url, err)
    return None


def units(facts, ns, tag):
    u = facts.get(ns, {}).get(tag, {}).get("units", {})
    if "USD" in u:
        return [dict(x, cur="USD") for x in u["USD"]]
    for k, v in u.items():  # foreign filers may report in EUR/DKK etc.
        return [dict(x, cur=k) for x in v]
    return []


def latest_instant(facts, tags):
    best = None
    for ns, tag in tags:
        for x in units(facts, ns, tag):
            if x.get("form", "").startswith(("10-Q", "10-K", "20-F", "40-F", "6-K")) and "end" in x:
                if best is None or x["end"] > best["end"]:
                    best = x
        if best:
            break
    return best


def value_at(facts, tags, end):
    for ns, tag in tags:
        for x in units(facts, ns, tag):
            if x.get("end") == end:
                return x["val"]
    return 0


def months(a, b):
    d = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days
    return round(d / 30.44)


def latest_ocf(facts):
    for ns, tag in OCF_TAGS:
        best = None
        for x in units(facts, ns, tag):
            if "start" not in x:
                continue
            m = months(x["start"], x["end"])
            if m not in (3, 6, 9, 12):
                continue
            key = (x["end"], m)  # latest end first, then the longest period ending then
            if best is None or key > best[0]:
                best = (key, x["val"], m)
        if best:
            return best[1], best[2]
    return None


YH = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def yahoo_cash(t):
    """Fallback when SEC blocks the request: Yahoo fundamentals timeseries (quarterly, else annual)."""
    now = int(time.time())
    for per, months_per in (("quarterly", 3), ("annual", 12)):
        types = f"{per}CashCashEquivalentsAndShortTermInvestments,{per}CashAndCashEquivalents,{per}OperatingCashFlow"
        url = (f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{t.replace('.', '-')}"
               f"?type={types}&period1={now - 3 * 365 * 86400}&period2={now}")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=YH), timeout=30) as r:
                res = json.load(r)["timeseries"]["result"]
        except Exception:
            return None
        ser = {}
        for x in res:
            k = x.get("meta", {}).get("type", [""])[0]
            v = [y for y in (x.get(k) or []) if y and y.get("reportedValue")]
            if v:
                ser[k] = sorted(v, key=lambda y: y["asOfDate"])
        cash = ser.get(f"{per}CashCashEquivalentsAndShortTermInvestments") or ser.get(f"{per}CashAndCashEquivalents")
        if not cash:
            continue
        c = cash[-1]
        total, end, cur = c["reportedValue"]["raw"], c["asOfDate"], c.get("currencyCode", "USD")
        ocf = ser.get(f"{per}OperatingCashFlow")
        if not ocf:
            return [round(total / 1e6, 1), None, None, end, cur]
        last = [y["reportedValue"]["raw"] for y in ocf[-2:]] if per == "quarterly" else [ocf[-1]["reportedValue"]["raw"]]
        burn = -sum(last) / (len(last) * months_per)
        run = -1 if burn <= 0 else round(total / burn, 1)
        return [round(total / 1e6, 1), round(burn / 1e6, 2), run, end, cur]
    return None


def main(raw, out):
    tick = [ln.split("|")[0] for ln in open(raw, encoding="utf-8") if ln.strip()]
    m = get("https://www.sec.gov/files/company_tickers.json")
    res, miss = {}, []
    if not m:
        print("SEC unavailable, using Yahoo fundamentals instead")
        for t in tick:
            v = yahoo_cash(t)
            time.sleep(0.2)
            if v: res[t] = v
            else: miss.append(t)
        tick_done = True
    else:
        tick_done = False
    cik = {v["ticker"].upper(): v["cik_str"] for v in m.values()} if m else {}
    for t in ([] if tick_done else tick):
        c = cik.get(t) or cik.get(t.replace(".", "-"))
        if not c:
            v = yahoo_cash(t)
            if v: res[t] = v
            else: miss.append(t)
            continue
        f = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(c):010d}.json")
        time.sleep(0.15)  # SEC allows 10 requests a second
        if not f:
            miss.append(t); continue
        facts = f.get("facts", {})
        cash = latest_instant(facts, CASH_TAGS)
        if not cash:
            miss.append(t); continue
        total = cash["val"] + value_at(facts, INV_TAGS, cash["end"])
        o = latest_ocf(facts)
        if not o:
            res[t] = [round(total / 1e6, 1), None, None, cash["end"], cash["cur"]]; continue
        burn = -o[0] / o[1]
        run = -1 if burn <= 0 else round(total / burn, 1)
        res[t] = [round(total / 1e6, 1), round(burn / 1e6, 2), run, cash["end"], cash["cur"]]
    if len(res) < len(tick) * 0.3:
        print(f"only {len(res)} tickers, keeping old data"); return
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    json.dump({"generated": now, "source": "SEC XBRL company facts" if m else "Yahoo fundamentals", "c": res},
              open(out, "w", encoding="utf-8"), separators=(",", ":"))
    print(f"wrote {out}: {len(res)}/{len(tick)} tickers; no data for {len(miss)}: {' '.join(miss[:60])}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
