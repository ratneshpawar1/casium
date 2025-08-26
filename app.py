import os, re, json, html
from pathlib import Path
from typing import List, Dict, Any, Optional

import streamlit as st
import pdfplumber
from docx import Document
import pandas as pd
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()
ALLOW_EXTERNAL = os.getenv("ALLOW_EXTERNAL_LLM", "false").lower() == "true"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

try:
    from openai import OpenAI
    _openai_available = True
except Exception:
    _openai_available = False

VISA_CONFIG = {
  "EB1A": {
    "min_criteria_to_meet": 3,
    "allow_major_award_alternative": True,
    "allow_comparable_evidence": True,
    "criteria": [
      {"code":"MAJOR_AWARD","label":"One-time major award","desc":"e.g., Nobel, Pulitzer, Oscar, Olympic medal"},
      {"code":"LESSER_AWARDS","label":"Lesser nationally/internationally recognized prizes or awards","desc":"Awards short of the Nobel-tier but nationally/internationally recognized"},
      {"code":"SELECTIVE_MEMBERSHIP","label":"Membership in associations with outstanding-achievement criteria","desc":"Admission requires judged outstanding achievements"},
      {"code":"PRESS_ABOUT_YOU","label":"Published material about you in major media/pro journals","desc":"Articles or profiles primarily about the beneficiary"},
      {"code":"JUDGING","label":"Judge of the work of others","desc":"Peer review, program committees, juries, external examiner"},
      {"code":"ORIGINAL_CONTRIB","label":"Original contributions of major significance","desc":"Patents, OSS, inventions, widely adopted methods"},
      {"code":"AUTHORSHIP","label":"Authorship of scholarly articles","desc":"Peer-reviewed journals or leading conferences"},
      {"code":"EXHIBITIONS","label":"Display of work at artistic exhibitions/showcases","desc":"Primarily for arts/design; museum or curated shows"},
      {"code":"LEADING_CRITICAL_ROLE","label":"Leading or critical role for distinguished orgs","desc":"Key impact in well-known companies/research orgs"},
      {"code":"HIGH_SALARY","label":"High salary or remuneration","desc":"Top percentile vs. market; LCAs/benchmarks"},
      {"code":"COMMERCIAL_SUCCESS","label":"Commercial successes (performing arts)","desc":"Box office, sales, chart rankings (if applicable)"}
    ]
  },
  "O1A": {
    "min_criteria_to_meet": 3,
    "allow_major_award_alternative": True,
    "allow_comparable_evidence": True,
    "criteria": [
      {"code":"MAJOR_AWARD","label":"Major internationally recognized award","desc":"e.g., Nobel-type awards"},
      {"code":"LESSER_AWARDS","label":"Lesser nationally/internationally recognized prizes or awards","desc":""},
      {"code":"SELECTIVE_MEMBERSHIP","label":"Membership in associations with outstanding-achievement criteria","desc":""},
      {"code":"PRESS_ABOUT_YOU","label":"Published material about you in major media/pro journals","desc":""},
      {"code":"JUDGING","label":"Judge of the work of others","desc":""},
      {"code":"ORIGINAL_CONTRIB","label":"Original scientific/scholarly/business contributions of major significance","desc":""},
      {"code":"AUTHORSHIP","label":"Authorship of scholarly articles","desc":""},
      {"code":"LEADING_CRITICAL_ROLE","label":"Critical/essential capacity for distinguished orgs","desc":""},
      {"code":"HIGH_SALARY","label":"High salary or remuneration","desc":""}
    ]
  }
}


def get_visa_criteria_codes(visa_type: str) -> List[str]:
    cfg = VISA_CONFIG.get(visa_type, VISA_CONFIG["O1A"])
    return [c["code"] for c in cfg["criteria"]]


def get_visa_criteria_meta(visa_type: str) -> Dict[str, Dict[str, str]]:
    cfg = VISA_CONFIG.get(visa_type, VISA_CONFIG["O1A"])
    return {c["code"]: {"label": c.get("label", c["code"]), "desc": c.get("desc", "")} for c in cfg["criteria"]}


EVIDENCE_TYPES = ["AWARD","PRESS","PUB","PATENT","JUDGING","MEMBERSHIP","ORIGINAL_CONTRIB","CRITICAL_ROLE","HIGH_SALARY","OTHER"]

MAJOR_AWARD_RX = re.compile(r"\b(Nobel|Pulitzer|Oscar|Academy Award|Grammy|Emmy|Olympic|Fields Medal|Turing Award)\b", re.I)

=
def evidence_to_criteria_codes(visa_type: str, evidence: "Evidence") -> List[str]:
    codes: List[str] = []
    et = evidence.evidence_type
    text = f"{evidence.title} {evidence.raw_excerpt}"
    if et == "AWARD":
        if MAJOR_AWARD_RX.search(text or ""):
            codes.append("MAJOR_AWARD")
        else:
            codes.append("LESSER_AWARDS")
    elif et == "PRESS":
        codes.append("PRESS_ABOUT_YOU")
    elif et == "PUB":
        codes.append("AUTHORSHIP")
    elif et == "PATENT":
        codes.append("ORIGINAL_CONTRIB")
    elif et == "JUDGING":
        codes.append("JUDGING")
    elif et == "MEMBERSHIP":
        codes.append("SELECTIVE_MEMBERSHIP")
    elif et == "ORIGINAL_CONTRIB":
        codes.append("ORIGINAL_CONTRIB")
    elif et == "CRITICAL_ROLE":
        codes.append("LEADING_CRITICAL_ROLE")
    elif et == "HIGH_SALARY":
        codes.append("HIGH_SALARY")

    valid = set(get_visa_criteria_codes(visa_type))
    return [c for c in codes if c in valid]


SUGGESTIONS = {
    "LESSER_AWARDS": ["Gather docs for recognized awards (photos, links, official letters)."],
    "PRESS_ABOUT_YOU": ["Collect credible press mentions with links."],
    "AUTHORSHIP": ["List peer-reviewed papers (DOI/arXiv)."],
    "JUDGING": ["Document program committee/reviewer/jury roles."],
    "SELECTIVE_MEMBERSHIP": ["Membership in selective associations with admission criteria."],
    "ORIGINAL_CONTRIB": ["Highlight patents/OSS with adoption/impact."],
    "LEADING_CRITICAL_ROLE": ["Letters from execs confirming impact/leadership."],
    "HIGH_SALARY": ["Provide pay stubs, LCAs, or benchmarks."]
}

class Evidence(BaseModel):
    evidence_type: str
    title: str
    description: str = ""
    date: Optional[str] = None
    url: Optional[str] = None
    raw_excerpt: str

RX = {
  "AWARD": re.compile(r"\b(award|prize|fellow(ship)?|winner|finalist|best paper)\b", re.I),
  "PRESS": re.compile(r"\b(featured in|profiled by|interviewed|coverage|Forbes|TechCrunch|NYTimes|WSJ|Bloomberg)\b", re.I),
  "PUB": re.compile(r"\b(doi\.org/|arXiv:\\S+|Proceedings of|ACM|IEEE|Nature|Science)\b", re.I),
  "PATENT": re.compile(r"\b(?:US|WO)\\d{7,}\b|\bpatent\b", re.I),
  "JUDGING": re.compile(r"\b(program committee|reviewer|jury|judge|TPC)\b", re.I),
  "MEMBERSHIP": re.compile(r"\b(member of|fellow of|association|society|IEEE|ACM)\b", re.I),
  "ORIGINAL_CONTRIB": re.compile(r"\b(open[- ]source|invented|pioneered|designed|authored library|contributed)\b", re.I),
  "CRITICAL_ROLE": re.compile(r"\b(head|lead|director|principal|owner)\b.*\b(team|org|program|product)\b|\bmillions of users\b", re.I),
  "HIGH_SALARY": re.compile(r"\$\s?\\d{2,}[,\\d]*", re.I),
}

EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RX = re.compile(r"\+?\d[\d\s().-]{7,}\d")
LINKEDIN_RX = re.compile(r"https?://(?:www\.)?linkedin\.com/[^\s)]+", re.I)
GITHUB_RX = re.compile(r"https?://(?:www\.)?github\.com/[^\s)]+", re.I)
URL_RX = re.compile(r"https?://[^\s)]+", re.I)


def strip_html_and_normalize(s: str) -> str:
    if not s:
        return ""
    s = html.unescape(str(s))
    s = re.sub(r"<\s*(script|style)[^>]*>[\s\S]*?<\s*/\s*\1\s*>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&nbsp;", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def redact_private(text: str) -> str:
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
    text = re.sub(r"\+?\d[\d\s().-]{7,}\d", "[PHONE]", text)
    text = re.sub(r"\b\d{1,5}\s+\w+(?:\s+\w+){1,3}\b", "[ADDR]", text)
    text = re.sub(r"\$\s?\d[0-9,\.]*", "[COMP]", text)
    return text


def extract_person_details(text: str) -> Dict[str, Any]:
    clean_text = strip_html_and_normalize(text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in clean_text.splitlines()]
    lines = [ln for ln in lines if ln]

    emails = EMAIL_RX.findall(clean_text)
    phones = PHONE_RX.findall(clean_text)
    linkedin = LINKEDIN_RX.findall(clean_text)
    github = GITHUB_RX.findall(clean_text)
    urls = [u for u in URL_RX.findall(clean_text)]

    urls_filtered = []
    for u in urls:
        lo = u.lower()
        if any(x in lo for x in ["linkedin.com", "github.com", "schema.org", "w3.org"]):
            continue
        if any(lo.endswith(ext) for ext in [".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".gif"]):
            continue
        urls_filtered.append(u)

    name = None
    head = lines[:12]
    for ln in head:
        low = ln.lower()
        if any(k in low for k in ["resume", "curriculum vitae", "cv", "email", "linkedin", "github", "phone", "contact", "section", "paragraph", "id=", "class=", "style="]):
            continue
        if EMAIL_RX.search(ln) or PHONE_RX.search(ln) or URL_RX.search(ln):
            continue
        if len(ln) > 60 or len(ln.split()) > 6:
            continue
        if re.fullmatch(r"[A-Z][a-z]+(?:[-' ][A-Z][a-z]+){1,3}", ln):
            name = ln
            break
        tokens = [t for t in ln.split() if len(t) >= 2 and t.isalpha()]
        if tokens and all(t.isupper() for t in tokens) and 2 <= len(tokens) <= 4:
            name = ln.title()
            break
    if not name and emails:
        local = emails[0].split("@", 1)[0]
        parts = re.split(r"[._-]+", local)
        parts = [p for p in parts if p and p.isalpha()]
        if 1 <= len(parts) <= 3:
            name = " ".join(p.capitalize() for p in parts)
    if not name and head:
        name = head[0][:60]

    return {
        "name": name or "",
        "email": emails[0] if emails else "",
        "phone": phones[0] if phones else "",
        "linkedin": linkedin[0] if linkedin else "",
        "github": github[0] if github else "",
        "website": urls_filtered[0] if urls_filtered else "",
    }


def extract_heuristics(text: str) -> List[Evidence]:
    found = []
    for et, pat in RX.items():
        for m in pat.finditer(text):
            snip = text[max(0, m.start()-80): m.end()+80]
            found.append(Evidence(
                evidence_type=et,
                title=et.title(),
                raw_excerpt=snip.strip()
            ))
    uniq, seen = [], set()
    for e in found:
        key = (e.evidence_type, e.raw_excerpt)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(e)
    return uniq


def extract_llm(text: str) -> List[Evidence]:
    if not (ALLOW_EXTERNAL and OPENAI_API_KEY and _openai_available):
        return []
    client = OpenAI(api_key=OPENAI_API_KEY)
    prompt = (
        "You are an immigration evidence classifier.\n"
        "From the text below, extract a JSON array of evidence with fields:\n"
        '{"evidence_type":"AWARD|PRESS|PUB|PATENT|JUDGING|MEMBERSHIP|ORIGINAL_CONTRIB|CRITICAL_ROLE|HIGH_SALARY|OTHER",'
        '"title":"short", "description":"1-2 sentences", "date":"YYYY or null", "url":"http(s) or null", "raw_excerpt":"verbatim"}\n'
        "Return JSON only. Text:\n"
    )
    red = redact_private(text)
    try:
        resp = client.chat.completions.create(
            model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": "Output valid JSON only, no prose."},
                {"role": "user", "content": prompt + red},
            ],
            temperature=0.2,
        )
        raw = resp.choices[0].message.content.strip()
        data = json.loads(raw)
        out = []
        for d in data:
            if d.get("evidence_type") not in EVIDENCE_TYPES:
                d["evidence_type"] = "OTHER"
            out.append(
                Evidence(
                    **{
                        "evidence_type": d.get("evidence_type", "OTHER"),
                        "title": d.get("title", ""),
                        "description": d.get("description", ""),
                        "date": d.get("date"),
                        "url": d.get("url"),
                        "raw_excerpt": d.get("raw_excerpt", ""),
                    }
                )
            )
        return out
    except Exception:
        return []


def map_and_score(items: List[Evidence], visa_type: str) -> Dict[str, Any]:
    codes = get_visa_criteria_codes(visa_type)
    meta = get_visa_criteria_meta(visa_type)
    per = {c: {"met": False, "count": 0, "confidence": 0.4, "notes": "", "label": meta[c]["label"]} for c in codes}

    has_major_award = False
    for e in items:
        mapped = evidence_to_criteria_codes(visa_type, e)
        if "MAJOR_AWARD" in mapped:
            has_major_award = True
        for c in mapped:
            if c in per:
                per[c]["count"] += 1

    thresholds = {c: 1 for c in codes}
    met_total = 0
    for c, v in per.items():
        v["met"] = v["count"] >= thresholds[c]
        if v["met"]:
            met_total += 1
        v["confidence"] = min(0.95, 0.4 + 0.15 * v["count"])
        v["notes"] = f"{v['count']} supporting items"

    cfg = VISA_CONFIG.get(visa_type, VISA_CONFIG["O1A"])
    minimum = int(cfg.get("min_criteria_to_meet", 3))
    meets_minimum = met_total >= minimum or (cfg.get("allow_major_award_alternative", True) and has_major_award)

    return {
        "visa_type": visa_type,
        "total_criteria_met": met_total,
        "minimum_required": minimum,
        "meets_minimum": meets_minimum,
        "has_major_award": has_major_award,
        "criteria": [{"code": k, **v} for k, v in per.items()],
    }


def read_pdf(fp) -> str:
    text = []
    with pdfplumber.open(fp) as pdf:
        for p in pdf.pages:
            text.append(p.extract_text() or "")
    return "\n".join(text)


def read_docx(fp) -> str:
    d = Document(fp)
    return "\n".join(p.text for p in d.paragraphs)


def pick_text_col(df: pd.DataFrame) -> str:
    cand = []
    for c in df.columns:
        if df[c].dtype == "object":
            avg = df[c].astype(str).dropna().map(len).mean()
            cand.append((avg or 0, c))
    cand.sort(reverse=True)
    return cand[0][1] if cand else df.columns[0]


def _prf_counts(pred: set, gold: set) -> Dict[str, int]:
    tp = len(pred & gold)
    fp = len(pred - gold)
    fn = len(gold - pred)
    return {"tp": tp, "fp": fp, "fn": fn}


def _prf_from_counts(tp: int, fp: int, fn: int) -> Dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def evaluate_dataset(lines: List[str], use_llm: bool, visa_type: str, limit: int = 200) -> Dict[str, Any]:
    t_tp = t_fp = t_fn = 0
    c_tp = c_fp = c_fn = 0
    num = 0
    for line in lines[:limit]:
        try:
            obj = json.loads(line)
        except Exception:
            continue
        text = obj.get("text", "")
        if not text:
            continue
        text = strip_html_and_normalize(text)
        heur = extract_heuristics(text)
        items = list(heur)
        if use_llm:
            items += extract_llm(text)
            # dedupe
            dedup, seen = [], set()
            for e in items:
                k = (e.evidence_type, e.title or "", e.raw_excerpt[:80])
                if k not in seen:
                    seen.add(k)
                    dedup.append(e)
            items = dedup
        pred_types = {e.evidence_type for e in items}
        sc = map_and_score(items, visa_type)
        pred_criteria = {c["code"] for c in sc["criteria"] if c["met"]}

        gold_block = obj.get("gold", {}) if isinstance(obj.get("gold"), dict) else {}
        gold_types = set(obj.get("gold_evidence_types") or gold_block.get("evidence_types") or [])
        gold_criteria = set(obj.get("gold_criteria") or gold_block.get("criteria") or [])

        cc_t = _prf_counts(pred_types, gold_types)
        cc_c = _prf_counts(pred_criteria, gold_criteria)
        t_tp += cc_t["tp"]; t_fp += cc_t["fp"]; t_fn += cc_t["fn"]
        c_tp += cc_c["tp"]; c_fp += cc_c["fp"]; c_fn += cc_c["fn"]
        num += 1

    type_scores = {**_prf_from_counts(t_tp, t_fp, t_fn), "tp": t_tp, "fp": t_fp, "fn": t_fn, "support": t_tp + t_fn}
    crit_scores = {**_prf_from_counts(c_tp, c_fp, c_fn), "tp": c_tp, "fp": c_fp, "fn": c_fn, "support": c_tp + c_fn}
    return {"items_evaluated": num, "evidence_types": type_scores, "criteria": crit_scores}


st.set_page_config(page_title="Evidence Scorecard Prototype", layout="wide")
st.title("Evidence Extractor & Eligibility Scorecard (Prototype)")

if "visa" not in st.session_state:
    st.session_state["visa"] = "O1A"


def _on_change_visa():
    st.session_state["visa_changed"] = True

with st.sidebar:
    visa = st.selectbox("Visa Type", ["O1A", "EB1A"], index=(0 if st.session_state.get("visa","O1A")=="O1A" else 1), key="visa_select", on_change=_on_change_visa)
    st.session_state["visa"] = visa
    use_llm = st.toggle("Use OpenAI enhancement", value=False, help="Requires OPENAI_API_KEY + ALLOW_EXTERNAL_LLM=true")
    st.caption("Tip: Place a Kaggle CSV in project root as `resumes.csv` to auto-load.")

    with st.expander("📄 Load from CSV"):
        root_csv = Path("resumes.csv")
        if root_csv.exists():
            st.success("Found ./resumes.csv")
            df = pd.read_csv(root_csv, encoding="utf-8", engine="python", on_bad_lines="skip")
            tcol = pick_text_col(df)
            st.caption(f"Detected text column: **{tcol}**")
            idx = st.number_input("Row index", min_value=0, max_value=len(df) - 1, value=0, step=1)
            if st.button("Load row into editor"):
                raw = str(df.iloc[int(idx)][tcol])
                txt = strip_html_and_normalize(raw)
                st.session_state["resume_text"] = txt
        else:
            csv_file = st.file_uploader("Or upload a CSV", type=["csv"], key="csv_upl")
            if csv_file is not None:
                df = pd.read_csv(csv_file, encoding="utf-8", engine="python", on_bad_lines="skip")
                tcol = pick_text_col(df)
                st.caption(f"Detected text column: **{tcol}**")
                idx = st.number_input("Row index", min_value=0, max_value=len(df) - 1, value=0, step=1)
                if st.button("Load uploaded row"):
                    raw = str(df.iloc[int(idx)][tcol])
                    txt = strip_html_and_normalize(raw)
                    st.session_state["resume_text"] = txt

    with st.expander("🧪 Evaluation"):
        eval_file = st.file_uploader("Upload JSONL with gold", type=["jsonl"], key="eval_jsonl")
        eval_limit = st.number_input("Limit items", min_value=1, max_value=5000, value=200, step=1)
        run_eval = st.button("Run Evaluation", key="run_eval")
        if run_eval and eval_file is not None:
            lines = eval_file.getvalue().decode("utf-8", errors="ignore").splitlines()
            metrics = evaluate_dataset(lines, use_llm=use_llm, visa_type=st.session_state["visa"], limit=int(eval_limit))
            st.markdown("**Micro-averaged metrics (across items)**")
            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Evidence F1", f"{metrics['evidence_types']['f1']:.3f}")
            with c2:
                st.metric("Criteria F1", f"{metrics['criteria']['f1']:.3f}")
            with c3:
                st.metric("Items", f"{metrics['items_evaluated']}")
            st.caption("Details:")
            st.json(metrics)

colL, colR = st.columns([2, 1])

with colL:
    uploaded = st.file_uploader("Upload PDF/DOCX/TXT (optional)", type=["pdf", "docx", "txt"], key="file_upl")
    default_txt = st.session_state.get("resume_text", "")
    text = st.text_area("Paste text or load from CSV", default_txt, height=240)

with colR:
    st.markdown("### Run")
    run_extract = st.button("Run Extraction")
    run_score = st.button("Score")

full_text = ""
if uploaded is not None:
    suffix = Path(uploaded.name).suffix.lower()
    if suffix == ".pdf":
        full_text = read_pdf(uploaded)
    elif suffix == ".docx":
        full_text = read_docx(uploaded)
    else:
        full_text = uploaded.read().decode("utf-8", errors="ignore")
elif text:
    full_text = text

full_text = strip_html_and_normalize(full_text)

if st.session_state.get("visa_changed"):
    if full_text.strip():
        heur = extract_heuristics(full_text)
        items = list(heur)
        if use_llm:
            items += extract_llm(full_text)
            dedup, seen = [], set()
            for e in items:
                k = (e.evidence_type, e.title or "", e.raw_excerpt[:80])
                if k not in seen:
                    seen.add(k)
                    dedup.append(e)
            items = dedup
        st.session_state["evidence"] = items
        st.session_state["person"] = extract_person_details(full_text)
        st.session_state["scorecard"] = map_and_score(items, st.session_state["visa"])
    st.session_state["visa_changed"] = False

if run_extract and not full_text.strip():
    st.warning("Please paste text or upload a file/CSV row first.")

if run_extract and full_text.strip():
    heur = extract_heuristics(full_text)
    items = list(heur)
    if use_llm:
        items += extract_llm(full_text)
        # dedupe after merge
        dedup, seen = [], set()
        for e in items:
            k = (e.evidence_type, e.title or "", e.raw_excerpt[:80])
            if k not in seen:
                seen.add(k)
                dedup.append(e)
        items = dedup
    st.session_state["evidence"] = items
    st.session_state["person"] = extract_person_details(full_text)

if run_score:
    items = st.session_state.get("evidence", [])
    sc = map_and_score(items, st.session_state["visa"])
    st.session_state["scorecard"] = sc

st.divider()


st.subheader("Person")
if full_text.strip():
    person = st.session_state.get("person") or extract_person_details(full_text)
    if person:
        cols = st.columns(3)
        with cols[0]:
            st.markdown(f"**Name:** {person.get('name','')}")
            st.markdown(f"**Email:** {person.get('email','')}")
        with cols[1]:
            st.markdown(f"**Phone:** {person.get('phone','')}")
            st.markdown(f"**LinkedIn:** {person.get('linkedin','')}")
        with cols[2]:
            st.markdown(f"**GitHub:** {person.get('github','')}")
            st.markdown(f"**Website:** {person.get('website','')}")
else:
    st.caption("Provide text or upload a file to extract person details.")

st.subheader("Extracted Evidence")
items = st.session_state.get("evidence", [])
if not items:
    st.info("Run Extraction to see evidence.")
else:
    for e in items[:200]:
        st.markdown(f"- **{e.evidence_type}** — {e.title or ''}  \\n  `{e.raw_excerpt[:220]}...`")

st.subheader("Scorecard")
sc = st.session_state.get("scorecard")
if not sc:
    st.info("Click **Score** to compute per-criterion status.")
else:
    codes = get_visa_criteria_codes(st.session_state["visa"])
    meta = get_visa_criteria_meta(st.session_state["visa"])
    met = sc["total_criteria_met"]
    min_need = sc.get("minimum_required", 3)
    summary_note = "✅ Meets minimum" if sc.get("meets_minimum") else "❌ Below minimum"
    st.success(f"Criteria met: **{met}** / {len(codes)}  ({st.session_state['visa']}) — {summary_note}")
    cols = st.columns(4)
    for i, c in enumerate(sc["criteria"]):
        with cols[i % 4]:
            badge = "✅ Met" if c["met"] else "❌ Not Met"
            label = meta.get(c["code"], {}).get("label", c["code"]) or c["code"]
            st.markdown(f"**{label}** ({c['code']}) — {badge}")
            st.progress(min(1.0, c["confidence"]))
            if not c["met"]:
                for s in SUGGESTIONS.get(c["code"], [])[:2]:
                    st.caption(f"• {s}")
