"""Render data/study/summary.json into data/timing.html (the "투자 시기 적절성" guide section)."""
import csv, json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = json.load(open(os.path.join(ROOT, "data", "study", "summary.json")))
G = {(g["group"], g["entry"], g["exit"]): g for g in S["grid"]}
ENTRY = [(90, "약 4개월 전"), (60, "약 3개월 전"), (30, "약 6주 전"), (14, "약 3주 전"), (7, "1주 전"), (3, "3일 전")]
EXIT = [("pre", "결정 전날 매도"), ("d1", "결정 다음 날"), ("d5", "1주 뒤"), ("d20", "한 달 뒤")]


def pc(v):
    if v is None: return "–"
    c = "up" if v > 0 else "dn" if v < 0 else ""
    return f'<span class="mv {c}">{"+" if v > 0 else ""}{v:.1f}%</span>'


def grid(group, title, note=""):
    best = max((G[(group, n, e)]["mean"], n, e) for n, _ in ENTRY for e, _ in EXIT if (group, n, e) in G)
    h = f'<h3 style="font-size:17px;margin:22px 0 4px">{title}</h3>'
    h += '<div style="overflow-x:auto"><table class="trk tg"><thead><tr><th>언제 샀나 ↓ / 언제 팔았나 →</th>'
    h += "".join(f'<th class="n">{l}</th>' for _, l in EXIT) + "</tr></thead><tbody>"
    for n, l in ENTRY:
        h += f"<tr><td>결정 {l}</td>"
        for e, _ in EXIT:
            g = G.get((group, n, e))
            if not g: h += '<td class="n">–</td>'; continue
            star = ' style="outline:2px solid #f5b301;outline-offset:-2px"' if (n, e) == best[1:] else ""
            h += f'<td class="n"{star}>{pc(g["mean"])}<small style="display:block;color:var(--mute)">중간값 {g["median"]:+.1f}% · 이김 {g["win"]}%</small></td>'
        h += "</tr>"
    n0 = G.get((group, 60, "pre"), {}).get("n", 0)
    return h + f'</tbody></table></div><p class="note">숫자는 XBI(바이오 ETF)보다 얼마나 더 벌었는지의 평균이에요. 노란 칸이 가장 좋았던 조합이에요. 사건 {n0}건 기준. {note}</p>'


def row(group, label):
    a, b, c = G.get((group, 60, "pre")), G.get((group, 3, "d1")), G.get((group, 3, "d20"))
    return (f'<tr><td>{label}</td><td class="n">{a["n"] if a else "–"}</td><td class="n">{pc(a and a["mean"])}</td>'
            f'<td class="n">{pc(b and b["mean"])}</td><td class="n">{pc(c and c["mean"])}</td><td class="n">{pc(b and b["worst"])}</td></tr>')


R = {}
for r in csv.DictReader(open(os.path.join(ROOT, "data", "study", "returns.csv"))):
    if r["entry"] == "60": R.setdefault((r["t"], r["date"]), {})[r["exit"]] = r
J = []
for (t, d), v in R.items():
    if "pre" in v and "d1" in v:
        a, b = float(v["pre"]["ret"]), float(v["d1"]["ret"])
        J.append((((1 + b / 100) / (1 + a / 100) - 1) * 100, t, d, v["pre"]["type"], v["pre"]["drug"]))
J.sort()
NJ = len(J); UP20 = sum(1 for x in J if x[0] >= 20); UP10 = sum(1 for x in J if x[0] >= 10); DN20 = sum(1 for x in J if x[0] <= -20)
def jrow(x): return f'<tr><td><b>{x[1]}</b> {x[4].title() if x[4] else ""}</td><td>{x[2]}</td><td><span class="oc {'pos' if x[3]=='approval' else 'neg'}">{'승인' if x[3]=='approval' else '거절'}</span></td><td class="n">{pc(x[0])}</td></tr>'
JUMPS = "".join(jrow(x) for x in J[::-1][:6]); DROPS = "".join(jrow(x) for x in J[:6])
bt, bs = S["by_type"], S["by_size"]
html = f'''<h1>투자 시기 적절성</h1>
<p class="lede">2020년 1월~2026년 11월 실제 FDA 결정 <b>{S["events"]}건</b>(승인 {bt["approval"]}건, 거절(CRL) {bt["crl"]}건)을 모아, 결정일 전후 언제 사고팔았으면 수익이 가장 좋았는지 계산했어요. 모든 수익은 같은 기간 <b>XBI</b>(바이오 ETF)를 산 경우와 비교했어요.</p>

<div class="gcols" style="margin-top:18px">
<div><h3 style="font-size:17px;margin:0 0 6px">한 줄 결론</h3><ul class="tips">
<li><b>결정 약 3개월 전에 사서, 결정 전날 파는 게</b> 가장 좋았어요(XBI보다 평균 {pc(G[("all",60,"pre")]["mean"]).replace("<","&lt;") if False else ""}{G[("all",60,"pre")]["mean"]:+.1f}%, 이긴 비율 {G[("all",60,"pre")]["win"]}%). 기대감으로 오르는 구간(런업)만 먹는 방식이에요. 작은 회사는 평균 {G[("small",60,"pre")]["mean"]:+.1f}%였어요.</li>
<li><b>결정일까지 들고 가면</b> 결과가 동전 던지기가 돼요. 승인되면 더 벌지만, 거절되면 하루에 평균 {abs(G[("crl", 3, "d1")]["mean"]):.0f}% 넘게 잃었어요.</li>
<li><b>결정 뒤에 오래 들고 있으면</b> 불리했어요. 작은 회사는 승인 뒤에도 한 달 동안 XBI보다 떨어지는 경우가 많았어요("소문에 사서 뉴스에 팔아라").</li>
<li><b>결정 1주 전에 뒤늦게 사는 건</b> 가장 나빴어요. 이미 기대감이 가격에 들어가 있어요.</li></ul></div>
<div><h3 style="font-size:17px;margin:0 0 6px">우리 사이트에 쓰는 법</h3><ul class="tips">
<li>"주요 일정"에서 <b>날짜가 정확한 FDA 결정</b> 중 약 3개월 남은 회사를 찾으세요.</li>
<li>스크리너 점수로 후보를 좁히고, 결정 전날까지는 정리할 계획을 미리 세우세요.</li>
<li>결과까지 들고 갈 거라면 <b>전체 돈의 작은 부분만</b> 넣으세요. 최악의 경우는 하루 -80~-90%였어요.</li>
<li>"모의투자" 탭에서 ①(1~2개월 전 매수·전날 매도), ②(결과까지 보유), ③(3~4개월 전 매수·전날 매도)를 앞으로도 계속 비교해요.</li></ul></div>
</div>

{grid("all", "전체 FDA 결정 (어떤 결과가 나올지 모르는 상태에서 투자한 경우)")}
{grid("small", "작은 회사만 (하루 거래대금 500만 달러 미만)", "작은 회사는 폭이 훨씬 커요. 이 표본에는 거절이 승인보다 많아서, 결정 뒤 숫자는 실제보다 나쁘게 나왔을 수 있어요.")}

<h3 style="font-size:17px;margin:22px 0 4px">결과와 회사 크기별로 보면</h3>
<div style="overflow-x:auto"><table class="trk tg"><thead><tr><th>구분</th><th class="n">건수</th><th class="n">3개월 전 매수 → 전날 매도</th><th class="n">결정 반응(3일 전 → 다음 날)</th><th class="n">결정 뒤 한 달</th><th class="n">최악(반응)</th></tr></thead><tbody>
{row("approval", "승인된 경우")}{row("crl", "거절(CRL)된 경우")}{row("small_approval", "작은 회사 · 승인")}{row("small_crl", "작은 회사 · 거절")}{row("mid", "중간 회사 (거래대금 500만~5,000만 달러)")}{row("large", "큰 회사 (5,000만 달러 이상)")}
</tbody></table></div>
<p class="note">결정 전에 오르는 폭(런업)은 승인·거절과 상관없이 비슷했어요. 그래서 "결과를 모르고도" 전날 팔면 수익을 낼 수 있었던 거예요. 큰 회사는 결정이 주가에 거의 영향이 없어요.</p>

<h2 style="margin-top:36px">결정 당일 폭등한 경우도 있었을까?</h2>
<p class="lede">있었어요. 전날 팔면 이런 대박은 놓쳐요. 하지만 같은 수만큼 폭락도 있었어요. {NJ}건 중 결정 하루 만에 <b>+20% 넘게 오른 경우는 {UP20}건</b>, <b>-20% 넘게 떨어진 경우는 {DN20}건</b>이었어요.</p>
<div class="gcols"><div><h3 style="font-size:16px;margin:12px 0 4px">하루 상승 상위 (전날 종가 → 다음 날)</h3><table class="trk"><tbody>{JUMPS}</tbody></table></div>
<div><h3 style="font-size:16px;margin:12px 0 4px">하루 하락 상위</h3><table class="trk"><tbody>{DROPS}</tbody></table></div></div>
<p class="note">폭등은 대부분 시장이 승인을 의심하던 약(예: 아두헬름)이었고, 폭락은 모두 거절이었어요. 결과를 미리 알 수 없으니, 들고 간다면 잃어도 괜찮은 금액만 넣으세요.</p>

<h2 style="margin-top:36px">임상 결과 발표는 어떨까</h2>
<p class="lede">임상 발표는 날짜가 미리 정해지지 않아서 같은 방법으로 계산하기 어려워요. 그래서 기존 연구를 정리했어요.</p>
<ul class="tips">
<li><b>나쁜 결과가 좋은 결과보다 훨씬 크게 움직여요.</b> 2000~2020년 임상 결과 13,807건 연구에서, 실패 발표의 주가 충격이 성공 발표의 상승보다 컸고, 초기 단계 바이오 회사가 가장 크게 반응했어요. (<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC9439234/">PLOS ONE 2022</a>)</li>
<li><b>임상 발표 직전에는 뚜렷한 런업이 없었어요.</b> 같은 연구에서 발표 전날 움직임은 통계적으로 의미가 없었어요. FDA 결정과 달리 날짜를 몰라서 기대감이 모이기 어려운 거예요.</li>
<li><b>FDA 승인 연구도 우리 결과와 같아요.</b> 2015~2024년 승인 234건 분석에서 작은 회사는 승인 전 20일 동안 약 +7.6% 오르고, 승인 뒤 20일 동안 약 -6.5% 내렸어요. (<a href="https://github.com/lukahere007/biotech-fda-event-study">FDA 승인 이벤트 연구</a>)</li>
</ul>

<h2 style="margin-top:36px">이 연구의 한계</h2>
<ul class="tips">
<li><b>살아남은 회사만 들어갔어요.</b> 지금 상장된 회사 이름으로 찾아서, 망하거나 인수된 회사는 빠졌어요. 실제 위험은 이 표보다 커요.</li>
<li><b>표본이 크지 않아요.</b> 전체 {S["events"]}건, 작은 회사 {bs["small"]}건이에요. 방향은 참고할 만하지만 숫자를 그대로 믿으면 안 돼요.</li>
<li><b>결정일은 FDA 편지 날짜예요.</b> 회사 발표가 하루 늦은 경우도 있어서 "다음 날" 기준으로도 함께 봤어요.</li>
<li>FDA 공식 자료(승인 목록, 공개된 거절 편지)와 야후 주가로 계산했어요. 계산 파일은 GitHub 저장소의 data/study 폴더에 있어요. 투자 권유가 아니에요.</li>
</ul>
<p class="note">분석: {S["generated"]} · 출처: openFDA Drugs@FDA, openFDA Complete Response Letters, Yahoo Finance 일별 종가</p>'''
open(os.path.join(ROOT, "data", "timing.html"), "w", encoding="utf-8").write(html)
print("wrote data/timing.html")
