"""Build site/index.html from tpl.html and the data/ folder.

Inputs (all optional except raw.txt):
  site/raw.txt          universe: TICKER|Name|mcap|area
  data/profile.json     ko name, note, site, partners, pipeline per ticker
  data/events.json      upcoming FDA dates / readouts
  data/scores.json      screener factor scores (ev / ho)
  data/prices.json      daily price, market cap, % change
  data/cash.json        cash, burn, runway (SEC filings)
  data/trials.json      ClinicalTrials.gov completions
  data/results.json     announced clinical results
  data/track.json       score / event track record
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data')


def load(name, default):
    p = os.path.join(DATA, name)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else default


def dumpjs(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')


rows = []
for ln in open(os.path.join(HERE, 'raw.txt'), encoding='utf-8'):
    if not ln.strip():
        continue
    t, n, c, a = ln.rstrip('\n').split('|')
    v = float(c[:-1]); u = c[-1]
    rows.append([t, n, round(v * {'T': 1e6, 'B': 1e3, 'M': 1}[u], 1), a])

PROF = load('profile.json', {'p': {}})['p']
EV = load('events.json', {'events': {}})['events']
SC = load('scores.json', {'ev': [], 'ho': []})
PR = load('prices.json', {'generated': '', 'q': {}})
CASH = load('cash.json', {'generated': '', 'c': {}})
RS = load('results.json', {'updated': '', 'results': []})
TRK = load('track.json', {})
PAP = load('paper.json', {})
if PAP: PAP = {k: PAP.get(k) for k in ('start', 'updated', 'stats', 'view', 'xbi')}

for r in rows:
    q = PR['q'].get(r[0])
    if q and q[1]:
        r[2] = q[1]
rows.sort(key=lambda r: -r[2])
tick = {r[0] for r in rows}

# drop anything that points at a ticker no longer in the universe (delisted)
EV = {k: v for k, v in EV.items() if k in tick}
evdates = {(k, e[0]) for k, v in EV.items() for e in v}
SE = [r for r in SC['ev'] if r[0] in tick and (r[0], r[1]) in evdates]
SH = [r for r in SC['ho'] if r[0] in tick]
RS = dict(RS, results=[r for r in RS['results'] if r['t'] in tick])

data = []
for r in rows:
    p = PROF.get(r[0], {})
    q = PR['q'].get(r[0])
    data.append(r + [p.get('ko', ''), p.get('note', ''), EV.get(r[0], []), p.get('site', ''), p.get('part', ''),
                     p.get('pipe', []), [q[0], q[2]] if q else [], CASH['c'].get(r[0], [])])

TR = {}
T = load('trials.json', None)
gen_date = ''
if T:
    gen_date = T.get('generated', '')
    for k, v in T['trials'].items():
        TR[k] = [[x['nct'], x['type'], x['primary_completion'] or '', 1 if x['estimated'] else 0, (x['title'] or '')[:90],
                  (x['conditions'] or [''])[0][:50], (x['drugs'] or [''])[0][:40] if x['drugs'] else ''] for x in v]

tpl = open(os.path.join(HERE, 'tpl.html'), encoding='utf-8').read()
out = (tpl.replace('__DATA__', dumpjs(data)).replace('__N__', str(len(rows)))
       .replace('__TRIALS__', dumpjs({'d': gen_date, 't': TR})).replace('__RESULTS__', dumpjs(RS))
       .replace('__PDATE__', PR.get('generated', '')).replace('__CDATE__', CASH.get('generated', ''))
       .replace('__SE__', dumpjs(SE)).replace('__SH__', dumpjs(SH)).replace('__TRACK__', dumpjs(TRK)).replace('__PAPER__', dumpjs(PAP))
       .replace('__TIMING__', open(os.path.join(DATA, 'timing.html'), encoding='utf-8').read() if os.path.exists(os.path.join(DATA, 'timing.html')) else '<h1>투자 시기 적절성</h1><p class="lede">2020~2025년 FDA 결정과 임상 발표 전후 주가를 분석하고 있어요. 곧 결과가 여기에 들어가요.</p>'))
open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8').write(out)
json.dump(data, open(os.path.join(DATA, 'companies.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(len(rows))
