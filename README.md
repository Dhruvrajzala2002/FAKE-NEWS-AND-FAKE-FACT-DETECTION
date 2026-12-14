# FactMatch India – Multilingual Fact & Fake News Detection System

FactMatch India is a full-stack multilingual fact-checking and claim-matching web application supporting **English, Hindi, Gujarati, and Hinglish**. It combines a FastAPI + SQLite3 backend, a hybrid ML pipeline powered by `paraphrase-multilingual-MiniLM-L12-v2`, TF-IDF, Logistic Regression, and NumPy cosine similarity, and a clean SaaS-style HTML5/CSS3/Vanilla JS frontend.

## Key Features

- **Multilingual Claim Verification:** Supports English, Hindi (Devanagari), Gujarati, and Hinglish inputs via pasted text, public article URL extraction, or uploaded image OCR.
- **Hybrid ML Retrieval Pipeline:**
  1. Text Extraction (direct text, HTML article parser, or Windows WinRT OCR / PNG metadata)
  2. Language Detection (script + Hinglish lexical markers, with manual override)
  3. Text Cleaning & Unicode Normalization
  4. Supporting Claim / Not-a-Claim Classifier (`scikit-learn` TF-IDF + Logistic Regression — never decides true/false independently)
  5. TF-IDF + `paraphrase-multilingual-MiniLM-L12-v2` Sentence Embeddings
  6. Brute-force NumPy Cosine Similarity & Hybrid Ranking
  7. Source-backed fact-check output or explicit no-match disclaimer (`"No published fact-check found. This does not mean the claim is true or false."`)
- **Privacy by Default:** Submitted claim messages are **not** stored in SQLite unless the user explicitly checks the consent checkbox. Anonymous aggregate metrics power the Dashboard and Statistics pages.
- **Demo & API Fact-Check Collection:** Uses `Requests` + `Pandas` to clean, deduplicate, and load `data/sample_factchecks.csv` (clearly flagged as `is_demo = true`) and optionally fetch live records from the Google Fact Check Tools API when `GOOGLE_FACT_CHECK_API_KEY` is configured.

## Technology Stack

- **Backend:** Python 3, FastAPI, Uvicorn, Requests, Pandas, SQLite3
- **Machine Learning:** Scikit-learn (TF-IDF, Logistic Regression, evaluation metrics), Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`), NumPy (cosine similarity)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Fetch API)
- **Testing:** Pytest

## Project Structure

```text
factmatch-india/
├── main.py
├── database.py
├── collector.py
├── requirements.txt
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
│   ├── css/style.css
│   ├── js/
│   │   ├── main.js
│   │   ├── dashboard.js
│   │   ├── check.js
│   │   ├── result.js
│   │   ├── history.js
│   │   └── statistics.js
│   └── assets/logo.svg
├── ml/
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
    ├── test_api.py
    ├── test_ml.py
    └── test_database.py
```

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
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

5. **Open the application:**
   - Web App Dashboard: `http://127.0.0.1:8000/`
   - Interactive Swagger API Docs: `http://127.0.0.1:8000/docs`

## Running Tests

```powershell
pytest -v
```
