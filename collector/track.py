"""Track record: does the screener's score actually pick winners?

Every day:
  1. computes the screener scores with the DEFAULT weights (same formula as the page)
     and stores them, with the price of every scored ticker, in data/score_log.json
  2. keeps an equal-weight "all biotech" index from the daily % changes (benchmark)
  3. writes data/track.json for the page:
       horizons: average return of the top 5 picks 7/30/90 days after each snapshot vs the index
       recent:   the oldest snapshot's top 5 and how they did since
       events:   stock move around every announced clinical result (from data/history)

Usage: python3 collector/track.py
"""
import json, os, datetime, statistics

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
D = lambda *p: os.path.join(ROOT, "data", *p)
KST = datetime.timezone(datetime.timedelta(hours=9))
FE = {"im": 30, "da": 25, "si": 20, "up": 15, "ca": 10}
FH = {"ca": 25, "rv": 20, "pi": 15, "va": 15, "ma": 15, "di": 10}


def load(p, d):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def pdate(s):
    p = s.split("-"); y = int(p[0])
    if len(p) == 1: return datetime.date(y, 7, 1)
    if p[1][0] == "Q": return datetime.date(y, (int(p[1][1]) - 1) * 3 + 2, 15)
    if p[1][0] == "H": return datetime.date(y, 4 if p[1][1] == "1" else 10, 1)
    return datetime.date(y, int(p[1]), int(p[2])) if len(p) == 3 else datetime.date(y, int(p[1]), 15)


def imm(s, today):
    n = (pdate(s) - today).days
    b = 0 if n < -20 else 3 if n < 0 else 4 if n < 14 else 7 if n < 30 else 10 if n <= 120 else 6 if n <= 180 else 3
    return b if len(s.split("-")) == 3 else max(0, b - 2)


def ca_score(c, today):
    """Same rule as the page: cash runway months -> 0-10. None when there is no fresh SEC data."""
    if not c or c[2] is None or not c[3]: return None
    if (today - datetime.date.fromisoformat(c[3])).days > 400: return None
    r = c[2]
    return 10 if r == -1 else 9 if r >= 48 else 8 if r >= 36 else 7 if r >= 24 else 5 if r >= 18 else 4 if r >= 12 else 2 if r >= 6 else 1


def score(f, w):
    return round(sum(w[k] * f[k] for k in w) / sum(w.values()) * 10)


def main():
    today = datetime.datetime.now(KST).date()
    sc, pr = load(D("scores.json"), {"ev": [], "ho": []}), load(D("prices.json"), {"q": {}})["q"]
    cash = load(D("cash.json"), {"c": {}})["c"]
    mcap = {k: v[1] for k, v in pr.items() if v[1]}
    log = load(D("score_log.json"), {"index": [], "snaps": []})

    # 1. scores with default weights (only tickers that pass the "balanced" rules, like the page)
    ev, ho = [], []
    for r in sc["ev"]:
        c = cash.get(r[0]); ca = ca_score(c, today)
        f = {"im": imm(r[1], today), "da": r[2], "si": r[3], "up": r[4], "ca": ca if ca is not None else r[5]}
        if mcap.get(r[0], 1e9) < 300 or (c and c[2] is not None and 0 <= c[2] < 12): continue
        if (pdate(r[1]) - today).days < -20: continue
        ev.append([r[0], r[1], score(f, FE)])
    for r in sc["ho"]:
        ca = ca_score(cash.get(r[0]), today)
        f = {"ca": ca if ca is not None else r[1], "rv": r[2], "pi": r[3], "va": r[4], "ma": r[5], "di": r[6]}
        ho.append([r[0], score(f, FH)])
    ev.sort(key=lambda x: -x[2]); ho.sort(key=lambda x: -x[1])
    ds = today.isoformat()
    px = {t: pr[t][0] for t in {x[0] for x in ev} | {x[0] for x in ho} if t in pr}
    log["snaps"] = [s for s in log["snaps"] if s["d"] != ds] + [{"d": ds, "ev": ev[:10], "ho": ho[:10], "px": px}]

    # 2. equal-weight index of every ticker's daily % change (clip extreme moves)
    pct = [max(-50, min(50, v[2])) for v in pr.values() if v[2] is not None]
    if pct:
        prev = [x for x in log["index"] if x[0] != ds]
        last = prev[-1][1] if prev else 100
        log["index"] = prev + [[ds, round(last * (1 + statistics.mean(pct) / 100), 3)]]
    json.dump(log, open(D("score_log.json"), "w"), separators=(",", ":"))

    # 3. track record for the page
    idx = dict(log["index"])
    snaps = {s["d"]: s for s in log["snaps"]}
    dates = sorted(snaps)

    def ret(a, b): return None if not a or not b else (b / a - 1) * 100

    hz = []
    for h in (7, 30, 90):
        rows = []
        for d0 in dates:
            d1 = (datetime.date.fromisoformat(d0) + datetime.timedelta(days=h)).isoformat()
            later = [d for d in dates if d >= d1]
            if not later: continue
            s0, s1 = snaps[d0], snaps[later[0]]
            for kind in ("ev", "ho"):
                picks = [x[0] for x in s0[kind][:5]]
                rr = [ret(s0["px"].get(t), s1["px"].get(t) or (pr.get(t) or [None])[0]) for t in picks]
                rr = [x for x in rr if x is not None]
                if rr: rows.append((kind, statistics.mean(rr), ret(idx.get(d0), idx.get(later[0]))))
        for kind in ("ev", "ho"):
            k = [r for r in rows if r[0] == kind]
            if k:
                hz.append({"h": h, "kind": kind, "n": len(k), "top5": round(statistics.mean(r[1] for r in k), 1),
                           "index": round(statistics.mean(r[2] for r in k if r[2] is not None), 1) if any(r[2] is not None for r in k) else None,
                           "win": sum(1 for r in k if r[2] is not None and r[1] > r[2])})
    recent = None
    if dates:
        d0 = dates[0]; s0 = snaps[d0]
        recent = {"d": d0, "days": (today - datetime.date.fromisoformat(d0)).days,
                  "index": ret(idx.get(d0), idx.get(ds)),
                  "ev": [[x[0], x[1], x[2], ret(s0["px"].get(x[0]), (pr.get(x[0]) or [None])[0])] for x in s0["ev"][:5]],
                  "ho": [[x[0], x[1], ret(s0["px"].get(x[0]), (pr.get(x[0]) or [None])[0])] for x in s0["ho"][:5]]}
        for k in ("ev", "ho"):
            for x in recent[k]: x[-1] = None if x[-1] is None else round(x[-1], 1)
        if recent["index"] is not None: recent["index"] = round(recent["index"], 1)

    events = []
    for r in load(D("results.json"), {"results": []})["results"]:
        hp = D("history", r["t"] + ".json")
        if not os.path.exists(hp): continue
        h = json.load(open(hp)); d, c = h["d"], h["c"]
        before = [i for i, x in enumerate(d) if x < r["date"]]
        after = [i for i, x in enumerate(d) if x >= r["date"]]
        if not before: continue
        b = before[-1]; m30 = max(0, b - 21)
        a1 = after[1] if len(after) > 1 else (after[0] if after else None)  # the day after the news
        events.append({"t": r["t"], "date": r["date"], "out": r["out"], "drug": r["drug"],
                       "pre30": round(ret(c[m30], c[b]), 1),
                       "day": round(ret(c[b], c[a1]), 1) if a1 is not None else None,
                       "now": round(ret(c[b], c[-1]), 1)})
    json.dump({"updated": ds, "start": dates[0] if dates else ds, "horizons": hz, "recent": recent, "events": events},
              open(D("track.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"track: {len(dates)} snapshots, {len(events)} events")


if __name__ == "__main__":
    main()
