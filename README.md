Quickstart

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# (optional) add your OpenAI key + set ALLOW_EXTERNAL_LLM=true
streamlit run app.py


Using your Kaggle CSV

Save it as ./resumes.csv

Use the sidebar “Load from CSV” to pick a row and inject text

Or run batch:

python scripts/ingest_csv_resumes.py --csv ./resumes.csv --out data/interim/resume_texts.jsonl
python scripts/run_batch_extract.py --jsonl data/interim/resume_texts.jsonl --visa O1A


Notes

No Docker, no DB. All local, in-memory.

Heuristics work without any API key.


What this is (evidence extractor + scorecard for O-1A / EB-1A).

How to run:

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # leave key empty to run heuristics-only
streamlit run app.py


Optional batch usage:

python scripts/ingest_csv_resumes.py --csv ./resumes.csv --out data/interim/resume_texts.jsonl
python scripts/run_batch_extract.py --jsonl data/interim/resume_texts.jsonl --visa O1A
