"""Forward paper trading of the screener (no backtest): the honest way to see if scores work.

Runs every morning after prices are collected. Rules (fixed in advance, weights never tuned here):

단타형 (event) trades, one per (ticker, drug, event type):
  entry  : the first morning the event is 30-60 days away and the company passes the balanced
           rules (market cap >= $300M, cash >= 1 year). Score with DEFAULT weights is frozen at entry.
  exit A "발표 전 매도"  : the morning 1 day before an exact event date (exact dates only)
  variant C: entry 85-130 days before an exact date, exit like A (added after the 2020-2025 timing study)
  exit B "결과까지 보유" : 3 days after the event date (exact), or 3 days after a result for the
           ticker appears in results.json, or 45 days after a vague date (Q1, H1 ...) if nothing came out
보유형 (hold) trades: on the first run of every month buy every scored hold company, sell on the
           first run of the next month.
Every trade is compared with XBI (SPDR S&P Biotech ETF) over the same days.
Bands: 80+ / 60-79 / below 60, plus "top 5" for hold.

Usage: python3 collector/paper.py     (reads data/, writes data/paper.json)
"""
import json, os, sys, datetime, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from track import load, D, pdate, imm, ca_score, score, FE, FH, KST

BANDS = [("80+", 80, 101), ("60-79", 60, 80), ("<60", 0, 60)]


def band(s):
    return next(b for b, lo, hi in BANDS if lo <= s < hi)


def xbi_close(day=None):
    h = load(D("history", "XBI.json"), None)
    if not h or not h["d"]:
        return None
    if day is None:
        return h["c"][-1]
    i = [k for k, d in enumerate(h["d"]) if d <= day]
    return h["c"][i[-1]] if i else h["c"][0]


def main():
    today = datetime.datetime.now(KST).date(); ds = today.isoformat()
    us_day = (today - datetime.timedelta(days=1)).isoformat()  # prices are yesterday's US close
    sc = load(D("scores.json"), {"ev": [], "ho": []})
    ev_all = load(D("events.json"), {"events": {}})["events"]
    pr = load(D("prices.json"), {"q": {}})["q"]
    cash = load(D("cash.json"), {"c": {}})["c"]
    results = load(D("results.json"), {"results": []})["results"]
    st = load(D("paper.json"), {"start": ds, "trades": [], "last_month": ""})
    st.setdefault("start", ds)
    x_now = xbi_close()
    px = lambda t: (pr.get(t) or [None])[0]

    def balanced(t):
        c = cash.get(t)
        m = (pr.get(t) or [None, None])[1]
        return (m is None or m >= 300) and not (c and c[2] is not None and 0 <= c[2] < 12 and ca_score(c, today) is not None)

    # ---------- 단타형 entries
    events = {(t, e[0]): e for t, v in ev_all.items() for e in v}
    open_keys = {tr["key"] for tr in st["trades"] if tr["kind"] == "ev" and tr["strat"] in ("A", "B")}
    for r in sc["ev"]:
        t, date = r[0], r[1]
        e = events.get((t, date))
        if not e:
            continue
        days = (pdate(date) - today).days
        key = f"{t}|{e[1]}|{e[4] if len(e) > 4 else 'fda'}"
        if key in open_keys or not (30 <= days <= 60) or not balanced(t) or px(t) is None:
            continue
        ca = ca_score(cash.get(t), today)
        s = score({"im": imm(date, today), "da": r[2], "si": r[3], "up": r[4], "ca": ca if ca is not None else r[5]}, FE)
        exact = len(date.split("-")) == 3
        for strat in (["A", "B"] if exact else ["B"]):
            st["trades"].append({"kind": "ev", "strat": strat, "key": key, "t": t, "drug": e[1], "type": e[4] if len(e) > 4 else "fda",
                                 "event": date, "score": s, "band": band(s), "in": ds, "p0": px(t), "x0": x_now,
                                 "out": None, "p1": None, "x1": None})
        open_keys.add(key)

    # ---------- 단타형 variant C (from the 2020-2025 timing study): buy 85-130 days before an exact date, sell the day before
    open_c = {tr["key"] for tr in st["trades"] if tr["kind"] == "ev" and tr["strat"] == "C"}
    for r in sc["ev"]:
        t, date = r[0], r[1]
        e = events.get((t, date))
        if not e or len(date.split("-")) != 3:
            continue
        key = f"{t}|{e[1]}|{e[4] if len(e) > 4 else 'fda'}"
        if key in open_c or not (85 <= (pdate(date) - today).days <= 130) or not balanced(t) or px(t) is None:
            continue
        ca = ca_score(cash.get(t), today)
        s = score({"im": imm(date, today), "da": r[2], "si": r[3], "up": r[4], "ca": ca if ca is not None else r[5]}, FE)
        st["trades"].append({"kind": "ev", "strat": "C", "key": key, "t": t, "drug": e[1], "type": e[4] if len(e) > 4 else "fda",
                             "event": date, "score": s, "band": band(s), "in": ds, "p0": px(t), "x0": x_now,
                             "out": None, "p1": None, "x1": None})
        open_c.add(key)

    # ---------- 단타형 exits (and follow event date changes)
    cur_dates = {}
    for (t, d), e in events.items():
        cur_dates[f"{t}|{e[1]}|{e[4] if len(e) > 4 else 'fda'}"] = d
    for tr in st["trades"]:
        if tr["kind"] != "ev" or tr["out"]:
            continue
        if tr["key"] in cur_dates and cur_dates[tr["key"]] != tr["event"]:
            tr.setdefault("moved", []).append([ds, tr["event"], cur_dates[tr["key"]]]); tr["event"] = cur_dates[tr["key"]]
        ev_day = pdate(tr["event"]); exact = len(tr["event"].split("-")) == 3
        done = False
        if tr["strat"] in ("A", "C"):
            done = exact and (ev_day - today).days <= 1
        else:
            res = [r for r in results if r["t"] == tr["t"] and r["date"] >= tr["in"]]
            if exact:
                done = (today - ev_day).days >= 3
            if res and (today - datetime.date.fromisoformat(min(r["date"] for r in res))).days >= 3:
                done = True
            if not exact and (today - ev_day).days >= 45:
                done = True
        if done and px(tr["t"]) is not None:
            tr.update(out=ds, p1=px(tr["t"]), x1=x_now)

    # ---------- 보유형 monthly portfolio
    month = ds[:7]
    if st.get("last_month") != month:
        for tr in st["trades"]:
            if tr["kind"] == "ho" and not tr["out"] and px(tr["t"]) is not None:
                tr.update(out=ds, p1=px(tr["t"]), x1=x_now)
        rows = []
        for r in sc["ho"]:
            ca = ca_score(cash.get(r[0]), today)
            s = score({"ca": ca if ca is not None else r[1], "rv": r[2], "pi": r[3], "va": r[4], "ma": r[5], "di": r[6]}, FH)
            if px(r[0]) is not None:
                rows.append((r[0], s))
        rows.sort(key=lambda x: -x[1])
        for i, (t, s) in enumerate(rows):
            st["trades"].append({"kind": "ho", "strat": "M", "key": f"{t}|{month}", "t": t, "score": s, "band": band(s),
                                 "top5": i < 5, "in": ds, "p0": px(t), "x0": x_now, "out": None, "p1": None, "x1": None})
        st["last_month"] = month

    # ---------- statistics
    def ret(tr):
        p1 = tr["p1"] if tr["out"] else px(tr["t"])
        x1 = tr["x1"] if tr["out"] else x_now
        r = None if not (tr["p0"] and p1) else (p1 / tr["p0"] - 1) * 100
        x = None if not (tr["x0"] and x1) else (x1 / tr["x0"] - 1) * 100
        return r, x

    def stats(group):
        rr = [(ret(tr), tr) for tr in group]
        rr = [((r, x), tr) for (r, x), tr in rr if r is not None]
        closed = [(r, x) for (r, x), tr in rr if tr["out"]]
        opened = [(r, x) for (r, x), tr in rr if not tr["out"]]
        def summ(v):
            if not v: return None
            ex = [r - x for r, x in v if x is not None]
            return {"n": len(v), "avg": round(statistics.mean(r for r, _ in v), 1),
                    "xbi": round(statistics.mean(x for _, x in v if x is not None), 1) if ex else None,
                    "excess": round(statistics.mean(ex), 1) if ex else None,
                    "win": sum(1 for e in ex if e > 0), "pos": sum(1 for r, _ in v if r > 0),
                    "worst": round(min(r for r, _ in v), 1), "best": round(max(r for r, _ in v), 1)}
        return {"closed": summ(closed), "open": summ(opened)}

    tbl = []
    for kind, strat, label in (("ev", "A", "단타형 ① 1~2개월 전 매수 · 발표 전날 매도"), ("ev", "B", "단타형 ② 1~2개월 전 매수 · 결과까지 보유"), ("ev", "C", "단타형 ③ 3~4개월 전 매수 · 발표 전날 매도 (연구 결과 반영)"), ("ho", "M", "보유형 · 한 달 보유")):
        g = [tr for tr in st["trades"] if tr["kind"] == kind and tr["strat"] == strat]
        rows = [{"band": "전체", **stats(g)}] + [{"band": b, **stats([tr for tr in g if tr["band"] == b])} for b, _, _ in BANDS]
        if kind == "ho":
            rows.insert(1, {"band": "상위 5곳", **stats([tr for tr in g if tr.get("top5")])})
        tbl.append({"kind": kind, "strat": strat, "label": label, "rows": rows})

    view = []
    for tr in st["trades"]:
        r, x = ret(tr)
        view.append([tr["kind"], tr["strat"], tr["t"], tr.get("drug", ""), tr.get("event", ""), tr["score"], tr["band"], tr["in"],
                     tr["out"] or "", None if r is None else round(r, 2), None if x is None else round(x, 2),
                     tr["p0"], tr["p1"] if tr["out"] else px(tr["t"])])
    st["stats"] = tbl; st["view"] = view; st["updated"] = ds; st["xbi"] = x_now
    json.dump(st, open(D("paper.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"paper: {len(st['trades'])} trades ({sum(1 for t in st['trades'] if t['out'])} closed), XBI={x_now}")


if __name__ == "__main__":
    main()
