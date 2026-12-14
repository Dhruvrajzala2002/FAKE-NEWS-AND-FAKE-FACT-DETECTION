# FactMatch India – Multilingual Fact & Fake News Detection System

FactMatch India is a full-stack multilingual fact-checking and claim-matching web application supporting **English, Hindi, Gujarati, and Hinglish**. It combines a FastAPI + SQLite3 backend, a hybrid ML pipeline powered by `paraphrase-multilingual-MiniLM-L12-v2`, TF-IDF, Logistic Regression, and NumPy cosine similarity, and a clean SaaS-style HTML5/CSS3/Vanilla JS analytics dashboard powered by Chart.js.

## Key Features

- **Analytics Dashboard (`/`):**
  - Six live SQLite summary metric cards: Total Searches, Total Verifications, Verified Matches, No Matches Found, Average Processing Time, and Today's Searches.
  - Interactive **Chart.js** visualizations: Daily Search Activity (with Last 7 / 30 / 90 Days filters), News Verification Distribution (Verified True, Verified False, Misleading, Unverified), Language-Wise Search Analysis, Verification Performance, and Search Activity Distribution by language.
- **Check News (`/check.html`):** Verify claims from pasted text, uploaded images (via Windows WinRT OCR / PNG metadata), or public news article URLs across English, Hindi, Gujarati, and Hinglish.
- **Check Fact (`/check-fact.html`):** Verify factual statements directly and browse/filter indexed fact-check records by keyword, language, and original verdict.
- **Search History (`/history.html`) & Results (`/result.html`):** View all searches submitted from **Check News** and **Check Fact** with `Source` badges, language/status/source filters, detailed match breakdowns, and record deletion.
- **Hybrid ML Retrieval Pipeline:**
  1. Text Extraction (direct text, HTML article parser, or Windows WinRT OCR / PNG metadata)
  2. Language Detection (script + Hinglish lexical markers, with manual override)
  3. Text Cleaning & Unicode Normalization
  4. Supporting Claim / Not-a-Claim Classifier (`scikit-learn` TF-IDF + Logistic Regression — never decides true/false independently)
  5. TF-IDF + `paraphrase-multilingual-MiniLM-L12-v2` Sentence Embeddings
  6. Brute-force NumPy Cosine Similarity & Hybrid Ranking
  7. Source-backed fact-check output or explicit no-match disclaimer (`"No published fact-check found. This does not mean the claim is true or false."`)
- **Demo & API Fact-Check Collection:** Uses `Requests` + `Pandas` to clean, deduplicate, and load `data/sample_factchecks.csv` (clearly flagged as `is_demo = true`) and optionally fetch live records from the Google Fact Check Tools API when `GOOGLE_FACT_CHECK_API_KEY` is configured.

## Technology Stack

- **Backend:** Python 3, FastAPI, Uvicorn, Requests, Pandas, built-in `sqlite3`
- **Machine Learning:** Scikit-learn (TF-IDF, Logistic Regression, evaluation metrics), Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`), NumPy (cosine similarity)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Fetch API), Chart.js (local UMD bundle)
- **Testing:** Pytest

## Project Structure

```text
FAKE NEWS/
├── main.py
├── database.py
├── collector.py
├── requirements.txt
├── Dockerfile
├── render.yaml
├── .env.example
├── README.md
├── .gitignore
├── frontend/
│   ├── index.html
│   ├── check.html
│   ├── check-fact.html
│   ├── result.html
│   ├── history.html
│   ├── statistics.html
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   ├── main.js
│   │   ├── analytics.js
│   │   ├── verify-workspace.js
│   │   ├── check.js
│   │   ├── check-fact.js
│   │   ├── result.js
│   │   ├── history.js
│   │   ├── statistics.js
│   │   ├── dashboard.js
│   │   └── vendor/
│   │       └── chart.umd.min.js
│   └── assets/
│       └── logo.svg
├── ml/
│   ├── __init__.py
│   ├── preprocessing.py
│   ├── language_detection.py
│   ├── claim_classifier.py
│   ├── embeddings.py
│   ├── similarity.py
│   ├── evaluation.py
│   └── pipeline.py
├── data/
│   └── sample_factchecks.csv
└── tests/
    ├── __init__.py
    ├── test_api.py
    ├── test_ml.py
    └── test_database.py
```

## API Endpoints

- `GET /api/health` — Backend, SQLite, dataset, OCR, and ML model status
- `POST /api/check` — Verify claim text, URL, or uploaded image (`search_source`: `Check News` / `Check Fact`)
- `GET /api/history` / `GET /api/history/{id}` / `DELETE /api/history/{id}` — Search history management (filterable by `source`, `language`, `status`)
- `GET /api/fact-checks` — Indexed fact-check records (filterable by `q`, `language`, `verdict`)
- `GET /api/statistics` / `GET /api/activities` — Aggregated stats and pipeline activity logs
- `GET /api/analytics/summary` — Six dashboard summary metrics
- `GET /api/analytics/daily-activity?days=7|30|90` — Daily search and verification time series
- `GET /api/analytics/language-distribution` — Search counts across English, Hindi, Gujarati, Hinglish
- `GET /api/analytics/verification-distribution` — Verdict breakdown (Verified True, Verified False, Misleading, Unverified)
- `GET /api/analytics/verification-performance` — Retrieval outcomes (Successful Retrievals, No-Match Results, Failed Requests)
- `GET /api/analytics/recent-searches` — Paginated and filterable recent searches

## Setup & Running Locally (Windows)

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Optional environment configuration:**
   Copy `.env.example` to `.env` if you want to customize `DATABASE_PATH`, `SIMILARITY_THRESHOLD`, or add a `GOOGLE_FACT_CHECK_API_KEY`.

4. **Start the FastAPI server:**
   ```powershell
   uvicorn main:app --host 127.0.0.1 --port 8000
   ```

5. **Open the application:**
   - Analytics Dashboard: `http://127.0.0.1:8000/`
   - Check News: `http://127.0.0.1:8000/check.html`
   - Check Fact: `http://127.0.0.1:8000/check-fact.html`
   - Search History: `http://127.0.0.1:8000/history.html`
   - Interactive Swagger API Docs: `http://127.0.0.1:8000/docs`

## Deploying Live from GitHub

> **Important:** GitHub Pages (`github.io`) only serves static HTML/CSS/JS files and cannot run Python, FastAPI, SQLite, or `paraphrase-multilingual-MiniLM-L12-v2`. To host the full application live, deploy this repository using the included `Dockerfile` or `render.yaml`:

- **Hugging Face Spaces (Free Docker Space — recommended for ML models):**
  1. Create a new Space on https://huggingface.co/spaces using the **Docker** SDK.
  2. Connect or push this GitHub repository; it uses the included `Dockerfile` automatically on port `7860` (`PORT` env).
- **Render (`render.yaml`):**
  1. Create a new **Blueprint** or **Web Service** on https://render.com connected to your GitHub repository.
  2. Render automatically reads `render.yaml` (or `Dockerfile`) to build and serve FastAPI live.
- **Vercel Serverless Deployment (`main.py` + `pyproject.toml` + `requirements.txt`):**
  1. Connect your GitHub repository in the Vercel dashboard (Framework Preset: **Other** / FastAPI zero-config, Python `3.12` via `.python-version` and `pyproject.toml`).
  2. `requirements.txt` excludes PyTorch/CUDA (~217 MB unpacked vs. Vercel's 500 MB function limit). Set `HF_API_TOKEN` in Vercel Environment Variables to use `paraphrase-multilingual-MiniLM-L12-v2` via Hugging Face Inference API; otherwise the app automatically uses TF-IDF + Logistic Regression + NumPy cosine similarity fallback.
  3. On Vercel, SQLite automatically uses `/tmp/factmatch.db` (ephemeral across cold starts) and `Windows.Media.Ocr` is unavailable on Linux (PNG `tEXt` metadata fallback remains active).
  4. **Demo Authentication Note:** `/login.html` uses temporary demo credentials (`admin@factmatch.in` / `FactMatch@2026`) with HMAC-SHA256 tokens signed by `APP_SESSION_SECRET`. Override `APP_SESSION_SECRET`, `DEMO_ADMIN_PASSWORD`, and `DEMO_ANALYST_PASSWORD` in production.

### Persistent Production Database (PostgreSQL Migration Guide)
Because Vercel `/tmp` SQLite storage is ephemeral across serverless cold starts, migrate to a managed PostgreSQL database (e.g., Neon, Supabase, or Vercel Postgres) for permanent storage using these equivalent tables:
- `fact_checks (id SERIAL PRIMARY KEY, claim_text TEXT UNIQUE NOT NULL, publisher_name TEXT NOT NULL, original_verdict TEXT NOT NULL, review_date TEXT, source_url TEXT, language TEXT NOT NULL, explanation TEXT, is_demo BOOLEAN DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL)`
- `search_history (id SERIAL PRIMARY KEY, search_code TEXT NOT NULL, search_source TEXT NOT NULL DEFAULT 'Check News', input_type TEXT NOT NULL, submitted_claim TEXT, consent_saved BOOLEAN DEFAULT FALSE, language TEXT NOT NULL, is_claim BOOLEAN, claim_confidence DOUBLE PRECISION, match_status TEXT NOT NULL, matched_fact_check_id INTEGER REFERENCES fact_checks(id) ON DELETE SET NULL, matched_verdict TEXT, matched_publisher TEXT, similarity_score DOUBLE PRECISION, processing_time_ms DOUBLE PRECISION, created_at TIMESTAMPTZ NOT NULL)`
- `activity_logs (id SERIAL PRIMARY KEY, search_id INTEGER REFERENCES search_history(id) ON DELETE CASCADE, search_code TEXT, event_type TEXT NOT NULL, title TEXT NOT NULL, details TEXT, created_at TIMESTAMPTZ NOT NULL)`
- `feedback (id SERIAL PRIMARY KEY, name TEXT, email TEXT, category TEXT NOT NULL, rating INTEGER CHECK (rating BETWEEN 1 AND 5), message TEXT NOT NULL, consent_given BOOLEAN DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL)`

## Running Tests

```powershell
python -m pytest tests -v
```
