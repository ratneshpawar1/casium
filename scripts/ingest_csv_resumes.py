import argparse, json, re
from pathlib import Path
import pandas as pd

def pick_text_col(df: pd.DataFrame) -> str:
    cand = []
    for c in df.columns:
        if df[c].dtype == "object":
            s = df[c].astype(str)
            avg = s.dropna().map(len).mean()
            cand.append((avg or 0, c))
    cand.sort(reverse=True)
    return cand[0][1] if cand else df.columns[0]

def clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--text-col", default=None)
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--out", default="data/interim/resume_texts.jsonl")
    args = ap.parse_args()

    df = pd.read_csv(args.csv, encoding="utf-8", engine="python", on_bad_lines="skip")
    text_col = args.text_col or pick_text_col(df)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)

    n = 0
    with out.open("w", encoding="utf-8") as f:
        for i, row in df.iterrows():
            if n >= args.limit: break
            txt = clean(str(row.get(text_col, "")))
            if len(txt) < 120: continue
            f.write(json.dumps({"id": int(i), "source": args.csv, "text": txt})+"\n")
            n += 1
    print(f"Wrote {n} items to {out} (text_col={text_col})")

if __name__ == "__main__":
    main()
