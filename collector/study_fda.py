"""Retrospective study: when is the best time to buy/sell around an FDA decision? (2020 - Nov 2026)

Events
  - approvals: openFDA drugsfda, original NDA (new molecular entity) / BLA approvals 2020-2025
  - rejections: openFDA complete response letters (CRL) 2020-2025
Tickers: sponsor / company name matched to today's Nasdaq-listed companies (one unique match only).
Prices: Yahoo daily closes, with XBI (biotech ETF) as the benchmark.

For every event and every entry day (90, 60, 30, 14, 7, 3 trading days before) and exit
  pre  = close 1 trading day before the decision
  d1   = close 1 trading day after the decision (the reaction)
  d5   = 5 trading days after,  d20 = 20 trading days after
it computes the stock return and the return minus XBI. Results are split by outcome
(approval / CRL — which you cannot know in advance, so "all" is the investable number) and by
company size (median daily dollar volume in the 60 days before entry, a size proxy).

Usage: python3 collector/study_fda.py data/study
Writes events.csv, returns.csv and summary.json into that folder.
Known biases: companies that were delisted or acquired since are missing (survivorship); big
pharma events barely move the stock; decision dates are the letter / approval date.
"""
import csv, json, os, re, sys, time, statistics, datetime, urllib.request, urllib.parse

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
       "Accept": "application/json, text/plain, */*"}
ENTRY = [90, 60, 30, 14, 7, 3]
EXIT = {"pre": -1, "d1": 1, "d5": 5, "d20": 20}
STOP = {"inc", "corp", "corporation", "ltd", "limited", "plc", "llc", "lp", "co", "company", "holdings", "holding", "group", "the",
        "pharmaceuticals", "pharmaceutical", "pharma", "therapeutics", "biosciences", "bioscience", "biotherapeutics", "biopharma",
        "biopharmaceuticals", "biotech", "biotechnology", "sciences", "medicines", "usa", "us", "na", "ag", "sa", "nv", "se", "as", "and", "of",
        "common", "stock", "shares", "ordinary", "american", "depositary", "class", "a", "international", "global", "laboratories", "labs", "operations", "services", "manufacturing"}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def key(name):
    w = [x for x in re.split(r"[^a-z0-9]+", (name or "").lower()) if x and x not in STOP]
    return " ".join(w[:2]) if w else ""


def approvals():
    out, skip = [], 0
    q = 'submissions.submission_type:"ORIG"+AND+submissions.submission_status:"AP"+AND+submissions.submission_status_date:[20200101+TO+20261130]'
    while skip < 26000:
        j = get(f"https://api.fda.gov/drug/drugsfda.json?search={urllib.parse.quote(q, safe='+:[]')}&limit=1000&skip={skip}")
        if not j or not j.get("results"): break
        for r in j["results"]:
            app = r.get("application_number", "")
            if not app.startswith(("NDA", "BLA")): continue
            for s in r.get("submissions", []):
                if s.get("submission_type") != "ORIG" or s.get("submission_status") != "AP": continue
                d = s.get("submission_status_date", "")
                if not ("20200101" <= d <= "20261130"): continue
                cls = (s.get("submission_class_code_description") or s.get("submission_class_code") or "")
                if app.startswith("NDA") and "New Molecular Entity" not in cls and "TYPE 1" not in cls.upper(): continue
                prod = (r.get("products") or [{}])[0]
                out.append({"type": "approval", "date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "company": r.get("sponsor_name", ""),
                            "drug": prod.get("brand_name", ""), "app": app})
        skip += 1000
        if len(j["results"]) < 1000: break
    return out


def crls():
    out = []
    for y in range(2020, 2027):
        skip = 0
        while True:
            j = get(f"https://api.fda.gov/transparency/crl.json?search=letter_year:{y}&limit=1000&skip={skip}")
            if not j or not j.get("results"): break
            for r in j["results"]:
                d = str(r.get("letter_date") or "")
                if re.fullmatch(r"\d{8}", d): d = f"{d[:4]}-{d[4:6]}-{d[6:]}"
                m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d)
                if m: d = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d[:10]) or d[:10] > "2026-11-30": continue
                app = str(r.get("application_number") or "")
                if "ANDA" in app.upper(): continue
                out.append({"type": "crl", "date": d[:10], "company": r.get("company_name", ""), "drug": "", "app": app})
            skip += 1000
            if len(j["results"]) < 1000: break
    return out


def listed():
    j = get("https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true")
    rows = (j or {}).get("data", {}).get("rows", [])
    by = {}
    for x in rows:
        k = key(x.get("name"))
        if k: by.setdefault(k, []).append(x["symbol"].strip())
    return by


def prices(t):
    p1 = int(datetime.datetime(2019, 6, 1).timestamp()); p2 = int(time.time())
    j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t.replace('.', '-')}?period1={p1}&period2={p2}&interval=1d")
    try:
        r = j["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        d = [datetime.datetime.fromtimestamp(x, datetime.timezone.utc).strftime("%Y-%m-%d") for x in r["timestamp"]]
        return [(a, c, v) for a, c, v in zip(d, q["close"], q["volume"]) if c]
    except Exception:
        return None


def main(folder):
    os.makedirs(folder, exist_ok=True)
    ev = approvals(); print("approvals", len(ev))
    cr = crls(); print("crls", len(cr))
    by = listed(); print("listed names", len(by))
    events = []
    for e in ev + cr:
        k = key(e["company"])
        syms = by.get(k, [])
        if len(syms) != 1: continue
        e["t"] = syms[0]; events.append(e)
    # one event per ticker per day
    seen = set(); uniq = []
    for e in sorted(events, key=lambda e: (e["date"], e["t"], e["type"])):
        if (e["t"], e["date"]) in seen: continue
        seen.add((e["t"], e["date"])); uniq.append(e)
    print("matched events", len(uniq))
    cache = {"XBI": prices("XBI")}
    for t in sorted({e["t"] for e in uniq}):
        cache[t] = prices(t); time.sleep(0.25)
    xbi = cache["XBI"]; xd = {d: c for d, c, _ in xbi}
    rows = []
    for e in uniq:
        p = cache.get(e["t"])
        if not p or len(p) < 200: continue
        dates = [x[0] for x in p]
        i0 = next((i for i, d in enumerate(dates) if d >= e["date"]), None)  # first trading day on/after decision
        if i0 is None or i0 - max(ENTRY) - 60 < 0 or i0 + 1 >= len(p): continue
        pre_vol = sorted(c * v for _, c, v in p[i0 - max(ENTRY) - 60:i0 - max(ENTRY)] if v)
        dv = pre_vol[len(pre_vol) // 2] / 1e6 if pre_vol else 0
        size = "small" if dv < 5 else "mid" if dv < 50 else "large"
        base = {"t": e["t"], "date": e["date"], "type": e["type"], "drug": e["drug"], "company": e["company"], "size": size, "dollar_vol_m": round(dv, 1)}
        for n in ENTRY:
            a = i0 - n
            for ex, off in EXIT.items():
                b = i0 + off if off > 0 else i0 - 1
                if b <= a or b >= len(p): continue
                r = (p[b][1] / p[a][1] - 1) * 100
                xa, xb = xd.get(dates[a]), xd.get(dates[b])
                x = (xb / xa - 1) * 100 if xa and xb else None
                rows.append({**base, "entry": n, "exit": ex, "ret": round(r, 2), "xbi": None if x is None else round(x, 2),
                             "excess": None if x is None else round(r - x, 2)})
    with open(os.path.join(folder, "events.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "t", "type", "company", "drug", "app"]); w.writeheader()
        for e in uniq: w.writerow({k: e.get(k, "") for k in w.fieldnames})
    with open(os.path.join(folder, "returns.csv"), "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def summ(v):
        ex = [r["excess"] for r in v if r["excess"] is not None]
        if len(ex) < 5: return None
        ex.sort()
        return {"n": len(ex), "mean": round(statistics.mean(ex), 1), "median": round(statistics.median(ex), 1),
                "win": round(sum(1 for x in ex if x > 0) / len(ex) * 100), "p10": round(ex[len(ex) // 10], 1),
                "worst": round(ex[0], 1), "raw_mean": round(statistics.mean(r["ret"] for r in v), 1)}

    out = {"generated": datetime.date.today().isoformat(), "events": len({(r["t"], r["date"]) for r in rows}),
           "by_type": {t: len({(r["t"], r["date"]) for r in rows if r["type"] == t}) for t in ("approval", "crl")},
           "by_size": {s: len({(r["t"], r["date"]) for r in rows if r["size"] == s}) for s in ("small", "mid", "large")},
           "grid": []}
    for grp, f in [("all", lambda r: True), ("approval", lambda r: r["type"] == "approval"), ("crl", lambda r: r["type"] == "crl"),
                   ("small", lambda r: r["size"] == "small"), ("mid", lambda r: r["size"] == "mid"), ("large", lambda r: r["size"] == "large"),
                   ("small_approval", lambda r: r["size"] == "small" and r["type"] == "approval"),
                   ("small_crl", lambda r: r["size"] == "small" and r["type"] == "crl")]:
        for n in ENTRY:
            for ex in EXIT:
                v = [r for r in rows if f(r) and r["entry"] == n and r["exit"] == ex]
                s = summ(v)
                if s: out["grid"].append({"group": grp, "entry": n, "exit": ex, **s})
    json.dump(out, open(os.path.join(folder, "summary.json"), "w"), indent=1)
    print("rows", len(rows), "events used", out["events"], out["by_type"], out["by_size"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/study")
