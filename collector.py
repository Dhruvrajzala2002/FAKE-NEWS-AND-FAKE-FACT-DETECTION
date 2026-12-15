"""Fact-check data collection and Pandas cleaning pipeline for FactMatch India."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional, Sequence, cast

import pandas as pd
import requests

import database

DEFAULT_SAMPLE_CSV = Path(__file__).resolve().parent / "data" / "sample_factchecks.csv"
GOOGLE_FACT_CHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"

SUPPORTED_LANGUAGES = {"English", "Hindi", "Gujarati", "Hinglish"}


def clean_factcheck_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean and standardize fact-check DataFrame using Pandas:
    - Handle missing values
    - Normalize whitespace and text fields
    - Remove duplicate claims
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "claim_text",
                "publisher_name",
                "original_verdict",
                "review_date",
                "source_url",
                "language",
                "explanation",
                "is_demo",
            ]
        )

    cleaned = df.copy()
    for col in ["claim_text", "publisher_name", "original_verdict", "review_date", "source_url", "language", "explanation"]:
        if col not in cleaned.columns:
            cleaned[col] = ""

    cleaned["claim_text"] = cleaned["claim_text"].astype("string").str.strip()
    cleaned = cleaned.dropna(subset=["claim_text"])
    cleaned = cast(pd.DataFrame, cleaned[cleaned["claim_text"].str.len() > 5]).copy()

    cleaned["publisher_name"] = cleaned["publisher_name"].fillna("Unknown Publisher").astype(str).str.strip()
    cleaned["publisher_name"] = cleaned["publisher_name"].replace({"": "Unknown Publisher"})

    cleaned["original_verdict"] = cleaned["original_verdict"].fillna("Unverified").astype(str).str.strip()
    cleaned["original_verdict"] = cleaned["original_verdict"].replace({"": "Unverified"})

    cleaned["review_date"] = cleaned["review_date"].fillna("").astype(str).str.strip()
    cleaned["source_url"] = cleaned["source_url"].fillna("").astype(str).str.strip()
    cleaned["explanation"] = cleaned["explanation"].fillna("").astype(str).str.strip()

    cleaned["language"] = cleaned["language"].fillna("English").astype(str).str.strip()
    cleaned["language"] = cleaned["language"].apply(
        lambda val: val if val in SUPPORTED_LANGUAGES else "English"
    )

    if "is_demo" not in cleaned.columns:
        cleaned["is_demo"] = True
    else:
        cleaned["is_demo"] = cleaned["is_demo"].apply(
            lambda v: str(v).strip().lower() in {"true", "1", "yes"}
        )

    # Deduplicate on normalized lowercase claim text
    cleaned["_dedup_key"] = cleaned["claim_text"].str.lower().str.replace(r"\s+", " ", regex=True)
    cleaned = cleaned.drop_duplicates(subset=["_dedup_key"], keep="first").drop(columns=["_dedup_key"])

    return cleaned.reset_index(drop=True)


def fetch_google_fact_checks(
    query: str,
    api_key: Optional[str] = None,
    language_code: Optional[str] = None,
    page_size: int = 20,
    timeout: int = 10,
) -> list[dict[str, Any]]:
    """
    Query Google Fact Check Tools API if an API key is configured.
    Returns normalized list of records or empty list if unavailable/unconfigured.
    """
    key = api_key or os.getenv("GOOGLE_FACT_CHECK_API_KEY", "").strip()
    if not key:
        return []

    params: dict[str, Any] = {
        "query": query,
        "key": key,
        "pageSize": page_size,
    }
    if language_code:
        params["languageCode"] = language_code

    try:
        resp = requests.get(GOOGLE_FACT_CHECK_ENDPOINT, params=params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException:
        return []

    records: list[dict[str, Any]] = []
    lang_map = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}

    for item in payload.get("claims", []):
        claim_text = (item.get("text") or "").strip()
        if not claim_text:
            continue
        reviews = item.get("claimReview") or []
        if not reviews:
            continue
        rev = reviews[0]
        publisher = (rev.get("publisher") or {}).get("name") or "Fact-Check Publisher"
        verdict = (rev.get("textualRating") or "Unverified").strip()
        review_date = (rev.get("reviewDate") or "")[:10]
        url = rev.get("url") or ""
        raw_lang = (rev.get("languageCode") or "en").lower()[:2]
        language = lang_map.get(raw_lang, "English")

        records.append(
            {
                "claim_text": claim_text,
                "publisher_name": publisher,
                "original_verdict": verdict,
                "review_date": review_date,
                "source_url": url,
                "language": language,
                "explanation": f"Reviewed by {publisher} ({verdict}).",
                "is_demo": False,
            }
        )
    return records


def load_local_dataset(csv_path: Optional[Path | str] = None) -> pd.DataFrame:
    """Load and clean the local CSV fact-check dataset using Pandas."""
    path = Path(csv_path) if csv_path else DEFAULT_SAMPLE_CSV
    if not path.exists():
        raise FileNotFoundError(f"Fact-check dataset not found at {path}")
    raw_df = pd.read_csv(path, dtype=str)
    return clean_factcheck_dataframe(raw_df)


def sync_fact_checks_to_db(
    csv_path: Optional[Path | str] = None,
    db_path: Optional[Path | str] = None,
    api_queries: Optional[list[str]] = None,
    extra_csv_paths: Optional[Sequence[Path | str]] = None,
) -> dict[str, Any]:
    """
    Load local dataset(s) (and optional Google Fact Check API results if key is set),
    clean with Pandas, and upsert into SQLite.
    """
    database.init_db(db_path)

    frames: list[pd.DataFrame] = []
    local_df = load_local_dataset(csv_path)
    frames.append(local_df)

    extra_records_count = 0
    for extra_path in extra_csv_paths or []:
        p = Path(extra_path)
        if p.exists():
            extra_df = load_local_dataset(p)
            extra_records_count += len(extra_df)
            frames.append(extra_df)

    api_fetched_count = 0
    if os.getenv("GOOGLE_FACT_CHECK_API_KEY", "").strip():
        queries = api_queries or ["India fake news", "RBI fact check", "PIB fact check"]
        api_records: list[dict[str, Any]] = []
        for q in queries:
            api_records.extend(fetch_google_fact_checks(q))
        if api_records:
            api_df = clean_factcheck_dataframe(pd.DataFrame(api_records))
            api_fetched_count = len(api_df)
            frames.append(api_df)

    combined_df = clean_factcheck_dataframe(pd.concat(frames, ignore_index=True))
    records = combined_df.to_dict(orient="records")
    upserted = database.upsert_fact_checks(records, db_path=db_path)

    return {
        "total_cleaned_records": len(combined_df),
        "local_demo_records": len(local_df),
        "extra_csv_records": extra_records_count,
        "api_records": api_fetched_count,
        "upserted_count": upserted,
    }
