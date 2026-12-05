"""Track record: does the screener's score actually pick winners?

Every day:
  1. scores every screener candidate with the DEFAULT weights (same formula as the page)
     and stores [ticker, event, score, price] plus the XBI close in data/score_log.json
  2. writes data/track.json for the page:
       groups: average return 7/30/60 days later by score group (top 5, 80+, 60-79, <60) vs XBI
       cands:  each candidate's first recorded score and price, and its return since vs XBI
       events: stock move around every announced clinical result (from data/history)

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


def period_end(s):
    """Last day an event can fall on: exact date -> that day; month/quarter/half/year -> end of that period."""
    p = s.split("-"); y = int(p[0])
    if len(p) == 3: return datetime.date(y, int(p[1]), int(p[2]))
    if len(p) == 1: return datetime.date(y, 12, 31)
    if p[1][0] == "Q": m = int(p[1][1]) * 3
    elif p[1][0] == "H": m = 6 if p[1][1] == "1" else 12
    else: m = int(p[1])
    nxt = datetime.date(y + (m == 12), m % 12 + 1, 1)
    return nxt - datetime.timedelta(days=1)


MODELS = (("80", 80, 101), ("70", 70, 80), ("60", 60, 70), ("D", 60, 101))  # D sells the day BEFORE the event


def period_start(s):
    """First day an event can fall on: exact date -> that day; month/quarter/half/year -> first day of the period."""
    p = s.split("-"); y = int(p[0])
    if len(p) == 3: return datetime.date(y, int(p[1]), int(p[2]))
    if len(p) == 1: return datetime.date(y, 1, 1)
    if p[1][0] == "Q": return datetime.date(y, (int(p[1][1]) - 1) * 3 + 1, 1)
    if p[1][0] == "H": return datetime.date(y, 1 if p[1][1] == "1" else 7, 1)
    return datetime.date(y, int(p[1]), 1)


def paper(ev, pr, xnow, today):
    """Score-band paper trading. Buy 10M won of a company the first day its score is in the band;
    sell on the close of the day after its event (result reflected). One trade per model/company/event."""
    st = load(D("paper.json"), {})
    if "models" not in st: st = {"start": today.isoformat(), "trades": []}  # old Bio A-D file: start over
    ds = today.isoformat()
    res = load(D("results.json"), {"results": []})["results"]
    have = {(t["m"], t["t"], t["e"]) for t in st["trades"]}
    for t, e, s, p in ev:
        for m, lo, hi in MODELS:
            last = period_start(e) if m == "D" else period_end(e)
            if lo <= s < hi and (m, t, e) not in have and (last - today).days >= (1 if m == "D" else 0):
                st["trades"].append({"m": m, "t": t, "e": e, "s": s, "in": ds, "p0": p, "x0": xnow, "out": None})
                have.add((m, t, e))
    for tr in st["trades"]:
        if tr["out"]: continue
        # the run at 06:xx KST on day D sees the US close of D-1, so D >= event+2 means the day after the event closed
        done = [r["date"] for r in res if r["t"] == tr["t"] and r["date"] >= tr["in"]]
        cur = (pr.get(tr["t"]) or [None])[0]
        if tr["m"] == "D":  # the run on KST day D sees the US close of D-1: D >= event start = sold at the close the day before
            end = min([datetime.date.fromisoformat(d) for d in done] + [period_start(tr["e"])]); lag = 0
        else:
            end = min([datetime.date.fromisoformat(d) for d in done] + [period_end(tr["e"])]); lag = 2
        if (today - end).days >= lag and cur:
            tr.update(out=ds, p1=cur, x1=xnow)
    st["models"] = [m for m, _, _ in MODELS]
    st["updated"] = ds
    json.dump(st, open(D("paper.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    def ret(a, b): return None if not a or not b else round((b / a - 1) * 100, 2)
    view = []
    for tr in st["trades"]:
        cur = tr.get("p1") if tr["out"] else (pr.get(tr["t"]) or [None])[0]
        x1 = tr.get("x1") if tr["out"] else xnow
        view.append([tr["m"], tr["t"], tr["e"], tr["s"], tr["in"], tr["p0"], cur, ret(tr["p0"], cur), ret(tr["x0"], x1), tr["out"]])
    return {"start": st["start"], "updated": ds, "view": view}





def paper_y(pr, xnow, today, cur_ev):
    """Bio Y: Claude's own discretionary trades. The daily Claude task appends orders to data/paper_y.json
    after the US close; they fill at the NEXT US close (the next run of this script), so no peeking."""
    st = load(D("paper_y.json"), {"start": today.isoformat(), "orders": [], "trades": []})
    ds = today.isoformat()
    fresh = 1 <= today.weekday() <= 5  # KST Tue-Sat runs see a new US close (Mon-Fri); weekend runs repeat Friday's
    for o in st["orders"]:
        if o.get("done") or o["d"] >= ds or not fresh: continue
        cur = (pr.get(o["t"]) or [None])[0]
        if not cur: continue
        op = [t for t in st["trades"] if t["t"] == o["t"] and not t["out"]]
        if o["side"] == "buy" and not op and sum(1 for t in st["trades"] if not t["out"]) < 10:
            st["trades"].append({"t": o["t"], "in": ds, "p0": cur, "x0": xnow, "why": o.get("why", ""), "out": None})
            o["done"] = ds
        elif o["side"] == "sell" and op:
            op[0].update(out=ds, p1=cur, x1=xnow, why_out=o.get("why", ""))
            o["done"] = ds
        else:
            o["done"] = "skip"
    st["updated"] = ds
    json.dump(st, open(D("paper_y.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def ret(a, b): return None if not a or not b else round((b / a - 1) * 100, 2)
    view = []
    for tr in st["trades"]:
        cur = tr.get("p1") if tr["out"] else (pr.get(tr["t"]) or [None])[0]
        x1 = tr.get("x1") if tr["out"] else xnow
        e = cur_ev.get(tr["t"], ["", None])
        view.append(["Y", tr["t"], e[0], e[1], tr["in"], tr["p0"], cur, ret(tr["p0"], cur), ret(tr["x0"], x1), tr["out"], tr.get("why", ""), tr.get("why_out", "")])
    pend = [[o["d"], o["t"], o["side"], o.get("why", "")] for o in st["orders"] if not o.get("done")]
    return view, pend, st["start"]


def band(sc):
    return "80+" if sc >= 80 else "60-79" if sc >= 60 else "<60"


def main():
    today = datetime.datetime.now(KST).date()
    sc, pr = load(D("scores.json"), {"ev": [], "ho": []}), load(D("prices.json"), {"q": {}})["q"]
    cash = load(D("cash.json"), {"c": {}})["c"]
    mcap = {k: v[1] for k, v in pr.items() if v[1]}
    log = load(D("score_log.json"), {"snaps": []})
    xh = load(D("history", "XBI.json"), {"d": [], "c": []})

    def xbi_on(d):
        k = [c for x, c in zip(xh["d"], xh["c"]) if x <= d]
        return k[-1] if k else None

    # 1. today's score (default weights, "balanced" rules like the page) and price of EVERY candidate
    ev = []
    for r in sc["ev"]:
        c = cash.get(r[0]); ca = ca_score(c, today)
        f = {"im": imm(r[1], today), "da": r[2], "si": r[3], "up": r[4], "ca": ca if ca is not None else r[5]}
        if mcap.get(r[0], 1e9) < 300 or (c and c[2] is not None and 0 <= c[2] < 12): continue
        if (pdate(r[1]) - today).days < -20: continue
        if r[0] not in pr or not pr[r[0]][0]: continue
        ev.append([r[0], r[1], score(f, FE), pr[r[0]][0]])
    ev.sort(key=lambda x: -x[2])
    seen = set(); ev = [x for x in ev if not (x[0] in seen or seen.add(x[0]))]  # one row per company (its best event)
    ds = today.isoformat()
    snap = {"d": ds, "xbi": xbi_on(ds), "ev": ev}
    log = {"snaps": [s for s in log.get("snaps", []) if s["d"] != ds and "xbi" in s] + [snap]}
    log["snaps"].sort(key=lambda s: s["d"])
    json.dump(log, open(D("score_log.json"), "w"), separators=(",", ":"))

    # 2. returns by score group, 7/30/60 days later, vs XBI over the same days
    snaps = log["snaps"]; dates = [s["d"] for s in snaps]
    picked, last = [], None  # snapshots at least 7 days apart, so periods don't overlap too much
    for s in snaps:
        if last is None or (datetime.date.fromisoformat(s["d"]) - last).days >= 7:
            picked.append(s); last = datetime.date.fromisoformat(s["d"])

    def ret(a, b): return None if not a or not b else (b / a - 1) * 100

    groups = []
    for h in (7, 30, 60):
        acc = {g: [] for g in ("top5", "80+", "60-79", "<60")}
        for s0 in picked:
            d1 = (datetime.date.fromisoformat(s0["d"]) + datetime.timedelta(days=h)).isoformat()
            later = [s for s in snaps if s["d"] >= d1]
            if not later: continue
            s1 = later[0]; p1 = {x[0]: x[3] for x in s1["ev"]}
            xr = ret(s0["xbi"], s1["xbi"])
            for i, x in enumerate(s0["ev"]):
                r = ret(x[3], p1.get(x[0]) or ((pr.get(x[0]) or [None])[0] if s1 is snaps[-1] else None))
                if r is None or xr is None: continue
                acc[band(x[2])].append((r, r - xr))
                if i < 5: acc["top5"].append((r, r - xr))
        for g, v in acc.items():
            groups.append({"h": h, "g": g, "n": len(v),
                           "avg": round(statistics.mean(a for a, _ in v), 1) if v else None,
                           "ex": round(statistics.mean(b for _, b in v), 1) if v else None,
                           "win": round(sum(1 for _, b in v if b > 0) / len(v) * 100) if v else None})

    # 3. every candidate: first recorded score & price -> now, vs XBI over the same days
    first, now_sc = {}, {x[0]: x[2] for x in ev}
    for s in snaps:
        for x in s["ev"]:
            if x[0] not in first: first[x[0]] = (s["d"], x[1], x[2], x[3], s["xbi"])
    xnow = xbi_on(ds)
    cands = []
    for t, (d0, e, s0, p0, x0) in first.items():
        cur = (pr.get(t) or [None])[0]
        r, xr = ret(p0, cur), ret(x0, xnow)
        cands.append([t, d0, e, s0, now_sc.get(t), p0, cur,
                      None if r is None else round(r, 1), None if xr is None else round(xr, 1)])
    cands.sort(key=lambda c: -c[3])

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
    pp = paper(ev, pr, xnow, today)
    pp["xbi"] = xnow  # for Bio X (the visitor's own trades, kept in their browser)
    pp["y"], pp["ypend"], pp["ystart"] = paper_y(pr, xnow, today, {x[0]: [x[1], x[2]] for x in ev})
    json.dump({"updated": ds, "start": dates[0], "days": len(dates), "groups": groups, "cands": cands, "events": events, "paper": pp},
              open(D("track.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"track: {len(dates)} snapshots, {len(cands)} candidates, {len(events)} events")


if __name__ == "__main__":
    main()
