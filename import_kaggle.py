"""Download, clean, and prepare the Kaggle fake-news-classification (WELFake) dataset for FactMatch India.

Usage (local development environment with kagglehub installed):
    python import_kaggle.py --limit 500
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import kagglehub
import pandas as pd

import collector

DATASET_HANDLE = "saurabhshahane/fake-news-classification"
DATASET_FILENAME = "WELFake_Dataset.csv"
DEFAULT_OUTPUT_CSV = Path(__file__).resolve().parent / "data" / "welfake_factchecks.csv"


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
    df = df[df["title"].str.len().between(20, 220)]
    df = df.drop_duplicates(subset=["title"], keep="first")

    # Sample a balanced subset (half label=1 False/Fake, half label=0 True/Real)
    per_class = max(1, limit // 2)
    fake_df = df[df["label"] == 1].head(per_class)
    real_df = df[df["label"] == 0].head(limit - len(fake_df))
    sampled = pd.concat([fake_df, real_df], ignore_index=True)

    prepared_rows = []
    for _, row in sampled.iterrows():
        is_fake = int(row["label"]) == 1
        snippet = str(row.get("text") or "").replace("\n", " ").strip()
        snippet = " ".join(snippet.split())[:240]
        verdict = "False" if is_fake else "True"
        explanation = (
            f"Kaggle WELFake Dataset ({'Fake/False' if is_fake else 'Real/True'} news label). "
            + (f"Excerpt: {snippet}..." if snippet else "")
        ).strip()
        prepared_rows.append(
            {
                "claim_text": row["title"],
                "publisher_name": "Kaggle WELFake Dataset",
                "original_verdict": verdict,
                "review_date": "2021-07-01",
                "source_url": "https://www.kaggle.com/datasets/saurabhshahane/fake-news-classification",
                "language": "English",
                "explanation": explanation,
                "is_demo": "false",
            }
        )

    cleaned = collector.clean_factcheck_dataframe(pd.DataFrame(prepared_rows))
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(output_csv, index=False)
    return output_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Kaggle WELFake dataset into FactMatch India.")
    parser.add_argument("--limit", type=int, default=500, help="Number of balanced records to export (default: 500)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_CSV, help="Output CSV path")
    args = parser.parse_args()

    out_path = prepare_welfake_factchecks(limit=args.limit, output_csv=args.output)
    print(f"Exported cleaned Kaggle WELFake records to {out_path}")


if __name__ == "__main__":
    main()
