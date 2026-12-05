"""Collect upcoming Phase 1-3 trial completions for every company in companies.json
from the ClinicalTrials.gov API v2, and write trials.json for the screener page.

Usage:  python3 collector/collect_trials.py data/companies.json data/trials.json data/sponsor_alias.json
Matches trials by sponsor name (plus aliases) and by the company's pipeline drug names.
Needs internet access to clinicaltrials.gov. Standard library only.
"""
import json, sys, time, re, urllib.parse, urllib.request
from datetime import date, timedelta

API = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = "NCTId,BriefTitle,Phase,OverallStatus,PrimaryCompletionDate,PrimaryCompletionDateType,Condition,InterventionName,InterventionOtherName,LeadSponsorName,CollaboratorName,EnrollmentCount"
STATUSES = "RECRUITING,ACTIVE_NOT_RECRUITING,ENROLLING_BY_INVITATION,NOT_YET_RECRUITING,COMPLETED"
SUFFIX = re.compile(r",?\s+(inc\.?|corp\.?|corporation|ltd\.?|limited|plc|n\.v\.|s\.a\.|se|ag|a/s|co\.?|holdings?|group)$", re.I)

def sponsor_name(n):
    n = n.strip()
    for _ in range(3):
        n = SUFFIX.sub("", n).strip()
    return n

def fetch(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "bio-screener/0.1"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            if i == 2: raise
            time.sleep(2 * (i + 1))

def phase_code(ph):
    ph = ph or []
    if "PHASE3" in ph: return "p3"
    if "PHASE2" in ph: return "p2"
    if "PHASE1" in ph: return "p1"
    return None

def drug_terms(pipe):
    """English drug names / codes from the pipeline list, e.g. 'tab-cel', 'ANX007', 'zipalertinib'."""
    out = set()
    for d in pipe or []:
        for tok in re.split(r"[\s(),+/·]+", d[0]):
            tok = tok.strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9\-]{4,}", tok) and not re.search(r"[가-힣]", tok):
                out.add(tok)
    return sorted(out)


def parse(s, ticker, via):
    p = s.get("protocolSection", {})
    idm, st, des = p.get("identificationModule", {}), p.get("statusModule", {}), p.get("designModule", {})
    sc = p.get("sponsorCollaboratorsModule", {})
    ty = phase_code(des.get("phases"))
    if not ty:
        return None
    pcd = st.get("primaryCompletionDateStruct", {})
    return {
        "nct": idm.get("nctId"), "title": idm.get("briefTitle"), "type": ty,
        "status": st.get("overallStatus"), "primary_completion": pcd.get("date"),
        "estimated": pcd.get("type") == "ESTIMATED",
        "conditions": p.get("conditionsModule", {}).get("conditions", [])[:3],
        "drugs": [i.get("name") for i in p.get("armsInterventionsModule", {}).get("interventions", [])][:3],
        "enrollment": des.get("enrollmentInfo", {}).get("count"),
        "sponsor": sc.get("leadSponsor", {}).get("name", ""), "via": via,
    }


def sponsors_of(s):
    sc = s.get("protocolSection", {}).get("sponsorCollaboratorsModule", {})
    return " | ".join([sc.get("leadSponsor", {}).get("name", "")] + [c.get("name", "") for c in sc.get("collaborators", [])]).lower()


def main(src, out, alias_path=None):
    rows = json.load(open(src, encoding="utf-8"))
    cfg = json.load(open(alias_path, encoding="utf-8")) if alias_path else {}
    alias, extra_drugs = cfg.get("alias", {}), cfg.get("drugs", {})
    today = date.today(); lo = today - timedelta(days=120); hi = today + timedelta(days=548)
    rng = f"AREA[PrimaryCompletionDate]RANGE[{lo.isoformat()},{hi.isoformat()}]"
    result = {}
    for r in rows:
        ticker, name = r[0], r[1]
        names = [sponsor_name(name)] + [a for a in alias.get(ticker, []) if a]
        keys = {n.lower().split()[0] for n in names if n.strip()}
        keys = {k for k in keys if len(k) >= 4} or {n.lower() for n in names}
        found = {}
        try:
            for sp in dict.fromkeys(names):
                data = fetch({"query.spons": sp, "filter.overallStatus": STATUSES, "fields": FIELDS, "pageSize": 100, "filter.advanced": rng})
                for s in data.get("studies", []):
                    if any(k in sponsors_of(s) for k in keys):  # company leads or collaborates
                        x = parse(s, ticker, "sponsor")
                        if x: found.setdefault(x["nct"], x)
                time.sleep(0.3)
            for d in dict.fromkeys(drug_terms(r[9] if len(r) > 9 else []) + extra_drugs.get(ticker, [])):  # partner-run trials of the company's own drugs
                data = fetch({"query.intr": d, "filter.overallStatus": STATUSES, "fields": FIELDS, "pageSize": 50, "filter.advanced": rng})
                for s in data.get("studies", []):
                    x = parse(s, ticker, "drug:" + d)
                    if x: found.setdefault(x["nct"], x)
                time.sleep(0.3)
        except Exception as e:
            print(f"{ticker}: error {e}", file=sys.stderr)
        items = sorted(found.values(), key=lambda x: (x["primary_completion"] or "9999", x["type"]))
        if items: result[ticker] = items
        print(f"{ticker}: {len(items)} trials", file=sys.stderr)
    json.dump({"generated": today.isoformat(), "source": "ClinicalTrials.gov API v2", "trials": result},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {out}: {sum(len(v) for v in result.values())} trials for {len(result)} companies")

if __name__ == "__main__":
    main(*sys.argv[1:4])
