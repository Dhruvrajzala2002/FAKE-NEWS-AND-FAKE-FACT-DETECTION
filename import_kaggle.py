"""Download, clean, and prepare the Kaggle fake-news-classification (WELFake) dataset for FactMatch India.

Usage (local development environment with kagglehub installed):
    python import_kaggle.py --limit 500
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import cast

import kagglehub
import pandas as pd

import collector

DATASET_HANDLE = "saurabhshahane/fake-news-classification"
DATASET_FILENAME = "WELFake_Dataset.csv"
DEFAULT_OUTPUT_CSV = Path(__file__).resolve().parent / "data" / "welfake_factchecks.csv"

CLEANED_NEWS_HANDLE = "satyammohapatra2005/fake-real-news-cleaned"
CLEANED_NEWS_FILENAME = "news_cleaned.csv"
DEFAULT_CLEANED_OUTPUT_CSV = Path(__file__).resolve().parent / "data" / "kaggle_cleaned_factchecks.csv"


def prepare_welfake_factchecks(limit: int = 500, output_csv: Path = DEFAULT_OUTPUT_CSV) -> Path:
    """
    Download saurabhshahane/fake-news-classification using kagglehub, clean with Pandas,
    map labels (0 = True/Real, 1 = False/Fake), and export a balanced CSV for SQLite indexing.
    """
    dataset_dir = kagglehub.dataset_download(DATASET_HANDLE)
    raw_path = os.path.join(dataset_dir, DATASET_FILENAME)
    raw_df = pd.read_csv(raw_path)

    df = raw_df.dropna(subset=["title", "label"]).copy()
    df["title"] = df["title"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    df = cast(pd.DataFrame, df[df["title"].str.len().between(20, 220)])
    df = df.drop_duplicates(subset=["title"], keep="first")

    # Sample a balanced subset (half label=1 False/Fake, half label=0 True/Real)
    per_class = max(1, limit // 2)
    fake_df = df[df["label"] == 1].head(per_class)
    real_df = df[df["label"] == 0].head(limit - len(fake_df))
    sampled = pd.concat([fake_df, real_df], ignore_index=True)
    return _export_balanced_records(
        sampled,
        is_fake_fn=lambda row: int(row["label"]) == 1,
        publisher_name="Kaggle WELFake Dataset",
        source_url="https://www.kaggle.com/datasets/saurabhshahane/fake-news-classification",
        default_date="2021-07-01",
        dataset_label="Kaggle WELFake Dataset",
        output_csv=output_csv,
    )


def _export_balanced_records(
    sampled: pd.DataFrame,
    *,
    is_fake_fn,
    publisher_name: str,
    source_url: str,
    default_date: str,
    dataset_label: str,
    output_csv: Path,
) -> Path:
    """Standardize sampled news DataFrame rows and export cleaned CSV for FactMatch India."""
    prepared_rows = []
    for _, row in sampled.iterrows():
        is_fake = bool(is_fake_fn(row))
        snippet = str(row.get("text") or "").replace("\n", " ").strip()
        snippet = " ".join(snippet.split())[:240]
        verdict = "False" if is_fake else "True"
        raw_date = str(row.get("date") or "").strip()
        parsed_date = pd.to_datetime(raw_date, errors="coerce") if raw_date else pd.NaT
        review_date = parsed_date.strftime("%Y-%m-%d") if pd.notna(parsed_date) else default_date
        explanation = (
            f"{dataset_label} ({'Fake/False' if is_fake else 'Real/True'} news label). "
            + (f"Excerpt: {snippet}..." if snippet else "")
        ).strip()
        prepared_rows.append(
            {
                "claim_text": row["title"],
                "publisher_name": publisher_name,
                "original_verdict": verdict,
                "review_date": review_date,
                "source_url": source_url,
                "language": "English",
                "explanation": explanation,
                "is_demo": "false",
            }
        )

    cleaned = collector.clean_factcheck_dataframe(pd.DataFrame(prepared_rows))
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(output_csv, index=False)
    return output_csv


def prepare_cleaned_news_factchecks(
    limit: int = 1500,
    output_csv: Path = DEFAULT_CLEANED_OUTPUT_CSV,
) -> Path:
    """
    Download satyammohapatra2005/fake-real-news-cleaned using kagglehub, clean with Pandas,
    map labels (real=1 -> True, real=0 -> False), and export a balanced CSV for SQLite indexing.
    """
    dataset_dir = kagglehub.dataset_download(CLEANED_NEWS_HANDLE)
    raw_path = os.path.join(dataset_dir, CLEANED_NEWS_FILENAME)
    raw_df = pd.read_csv(raw_path)

    df = raw_df.dropna(subset=["title", "real"]).copy()
    df["title"] = df["title"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    df = cast(pd.DataFrame, df[df["title"].str.len().between(20, 220)])
    df = df.drop_duplicates(subset=["title"], keep="first")

    per_class = max(1, limit // 2)
    fake_df = df[df["real"] == 0].head(per_class)
    real_df = df[df["real"] == 1].head(limit - len(fake_df))
    sampled = pd.concat([fake_df, real_df], ignore_index=True)

    return _export_balanced_records(
        sampled,
        is_fake_fn=lambda row: int(row["real"]) == 0,
        publisher_name="Kaggle Fake/Real News Cleaned",
        source_url="https://www.kaggle.com/datasets/satyammohapatra2005/fake-real-news-cleaned",
        default_date="2018-01-01",
        dataset_label="Kaggle Fake/Real News Cleaned Dataset",
        output_csv=output_csv,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Kaggle news datasets into FactMatch India.")
    parser.add_argument(
        "--dataset",
        choices=["welfake", "cleaned_news"],
        default="welfake",
        help="Which Kaggle dataset to import (default: welfake)",
    )
    parser.add_argument("--limit", type=int, default=500, help="Number of balanced records to export (default: 500)")
    parser.add_argument("--output", type=Path, default=None, help="Output CSV path")
    args = parser.parse_args()

    if args.dataset == "cleaned_news":
        out_path = prepare_cleaned_news_factchecks(
            limit=args.limit,
            output_csv=args.output or DEFAULT_CLEANED_OUTPUT_CSV,
        )
        print(f"Exported cleaned Kaggle Fake/Real News records to {out_path}")
    else:
        out_path = prepare_welfake_factchecks(
            limit=args.limit,
            output_csv=args.output or DEFAULT_OUTPUT_CSV,
        )
        print(f"Exported cleaned Kaggle WELFake records to {out_path}")


if __name__ == "__main__":
    main()
