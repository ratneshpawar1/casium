import argparse, json, re
from pathlib import Path

EVIDENCE_TYPES = ["AWARD","PRESS","PUB","PATENT","JUDGING","MEMBERSHIP","ORIGINAL_CONTRIB","CRITICAL_ROLE","HIGH_SALARY","OTHER"]

rx = {
  "AWARD": re.compile(r"\b(award|prize|fellow(ship)?|winner|finalist|best paper)\b", re.I),
  "PRESS": re.compile(r"\b(featured in|profiled by|interviewed|coverage|Forbes|TechCrunch|NYTimes|WSJ|Bloomberg)\b", re.I),
  "PUB": re.compile(r"\b(doi\.org/|arXiv:\S+|Proceedings of|ACM|IEEE|Nature|Science)\b", re.I),
  "PATENT": re.compile(r"\b(?:US|WO)\d{7,}\b|\bpatent\b", re.I),
  "JUDGING": re.compile(r"\b(program committee|reviewer|jury|judge|TPC)\b", re.I),
  "MEMBERSHIP": re.compile(r"\b(member of|fellow of|association|society|IEEE|ACM)\b", re.I),
  "ORIGINAL_CONTRIB": re.compile(r"\b(open[- ]source|invented|pioneered|designed|authored library|contributed)\b", re.I),
  "CRITICAL_ROLE": re.compile(r"\b(head|lead|director|principal|owner)\b.*\b(team|org|program|product)\b|\bmillions of users\b", re.I),
  "HIGH_SALARY": re.compile(r"\$\s?\d{2,}[,\d]*", re.I),
}

MAP = {
  "AWARD": ["AWARDS"],
  "PRESS": ["PRESS"],
  "PUB": ["AUTHORSHIP"],
  "PATENT": ["ORIGINAL_CONTRIB"],
  "JUDGING": ["JUDGING"],
  "MEMBERSHIP": ["MEMBERSHIP"],
  "ORIGINAL_CONTRIB": ["ORIGINAL_CONTRIB"],
  "CRITICAL_ROLE": ["CRITICAL_ROLE"],
  "HIGH_SALARY": ["HIGH_SALARY"],
}

CRITERIA = ["AWARDS","PRESS","AUTHORSHIP","JUDGING","MEMBERSHIP","ORIGINAL_CONTRIB","CRITICAL_ROLE","HIGH_SALARY"]

def extract(text: str):
    found = []
    for et, pat in rx.items():
        for m in pat.finditer(text):
            snip = text[max(0, m.start()-80): m.end()+80]
            found.append({"evidence_type": et, "title": et.title(), "description": "", "date": None, "url": None, "raw_excerpt": snip})
    seen=set(); uniq=[]
    for e in found:
        k=(e["evidence_type"], e["raw_excerpt"])
        if k in seen: continue
        seen.add(k); uniq.append(e)
    return uniq

def score(evidence, visa_type="O1A"):
    per = {c: {"met": False, "count":0, "confidence":0.4, "notes":""} for c in CRITERIA}
    for e in evidence:
        for c in MAP.get(e["evidence_type"], []):
            per[c]["count"] += 1
    met_total = 0
    thresholds = {"AWARDS":1,"PRESS":1,"AUTHORSHIP":1,"JUDGING":1,"MEMBERSHIP":1,"ORIGINAL_CONTRIB":1,"CRITICAL_ROLE":1,"HIGH_SALARY":1}
    for c, v in per.items():
        v["met"] = v["count"] >= thresholds[c]
        if v["met"]: met_total += 1
        v["confidence"] = min(0.95, 0.4 + 0.15 * v["count"])
        v["notes"] = f"{v['count']} supporting items"
    return {"visa_type": visa_type, "total_criteria_met": met_total, "criteria":[{"code":k, **v} for k,v in per.items()]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default="data/interim/resume_texts.jsonl")
    ap.add_argument("--visa", default="O1A")
    ap.add_argument("--out", default="data/processed/scorecards.jsonl")
    args = ap.parse_args()

    inp_lines = Path(args.jsonl).read_text().splitlines()
    outp = Path(args.out); outp.parent.mkdir(parents=True, exist_ok=True)
    with outp.open("w", encoding="utf-8") as f:
        for line in inp_lines:
            obj = json.loads(line)
            ev = extract(obj["text"])
            sc = score(ev, args.visa)
            f.write(json.dumps({"id": obj["id"], "scorecard": sc, "evidence_count": len(ev)})+"\n")
    print(f"Wrote {outp}")

if __name__ == "__main__":
    main()
