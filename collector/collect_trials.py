"""Collect upcoming Phase 1-3 trial completions for every company in companies.json
from the ClinicalTrials.gov API v2, and write trials.json for the screener page.

Usage:  python3 collect_trials.py ../companies.json trials.json
Needs internet access to clinicaltrials.gov. Standard library only.
"""
import json, sys, time, re, urllib.parse, urllib.request
from datetime import date, timedelta

API = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = "NCTId,BriefTitle,Phase,OverallStatus,PrimaryCompletionDate,PrimaryCompletionDateType,Condition,InterventionName,LeadSponsorName,EnrollmentCount"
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

def main(src, out):
    rows = json.load(open(src, encoding="utf-8"))
    today = date.today(); lo = today - timedelta(days=60); hi = today + timedelta(days=548)
    result = {}
    for r in rows:
        ticker, name = r[0], r[1]
        sp = sponsor_name(name)
        params = {"query.spons": sp, "filter.overallStatus": STATUSES, "fields": FIELDS, "pageSize": 100,
                  "filter.advanced": f"AREA[PrimaryCompletionDate]RANGE[{lo.isoformat()},{hi.isoformat()}]"}
        try:
            data = fetch(params)
        except Exception as e:
            print(f"{ticker}: error {e}", file=sys.stderr); continue
        items = []
        for s in data.get("studies", []):
            p = s.get("protocolSection", {})
            idm, st, des = p.get("identificationModule", {}), p.get("statusModule", {}), p.get("designModule", {})
            spons = p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "")
            if sp.lower().split()[0] not in spons.lower():  # keep trials the company itself leads
                continue
            ty = phase_code(des.get("phases"))
            if not ty: continue
            pcd = st.get("primaryCompletionDateStruct", {})
            items.append({
                "nct": idm.get("nctId"), "title": idm.get("briefTitle"), "type": ty,
                "status": st.get("overallStatus"), "primary_completion": pcd.get("date"),
                "estimated": pcd.get("type") == "ESTIMATED",
                "conditions": p.get("conditionsModule", {}).get("conditions", [])[:3],
                "drugs": [i.get("name") for i in p.get("armsInterventionsModule", {}).get("interventions", [])][:3],
                "enrollment": des.get("enrollmentInfo", {}).get("count"),
            })
        items.sort(key=lambda x: (x["primary_completion"] or "9999", x["type"]), reverse=False)
        if items: result[ticker] = items
        print(f"{ticker}: {len(items)} trials", file=sys.stderr)
        time.sleep(0.4)  # be polite to the API
    json.dump({"generated": today.isoformat(), "source": "ClinicalTrials.gov API v2", "trials": result},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {out}: {sum(len(v) for v in result.values())} trials for {len(result)} companies")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../companies.json", sys.argv[2] if len(sys.argv) > 2 else "trials.json")
