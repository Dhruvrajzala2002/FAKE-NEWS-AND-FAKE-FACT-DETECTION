"""Unit tests for SQLite database operations and privacy defaults."""

from pathlib import Path

import collector
import database


def test_database_init_and_dataset_sync(tmp_path: Path):
    db_file = tmp_path / "test_factmatch.db"
    summary = collector.sync_fact_checks_to_db(
        csv_path="data/sample_factchecks.csv",
        db_path=db_file,
    )
    assert summary["upserted_count"] >= 30

    records = database.get_all_fact_checks(db_path=db_file)
    assert len(records) == summary["upserted_count"]
    assert all(r["is_demo"] == 1 for r in records)

    health = database.check_db_health(db_path=db_file)
    assert health["status"] == "connected"
    assert health["fact_checks_count"] == len(records)


def test_search_history_consent_privacy_and_deletion(tmp_path: Path):
    db_file = tmp_path / "test_privacy.db"
    database.init_db(db_file)

    # Without consent: message text MUST NOT be saved
    anon_row = database.insert_search_history(
        input_type="text",
        submitted_claim="Secret user text that should not be saved",
        consent_saved=False,
        language="English",
        is_claim=True,
        claim_confidence=0.92,
        match_status="No Match",
        matched_fact_check_id=None,
        matched_verdict=None,
        matched_publisher=None,
        similarity_score=0.31,
        processing_time_ms=42.5,
        db_path=db_file,
    )
    assert anon_row["consent_saved"] == 0
    assert anon_row["submitted_claim"] is None

    # With consent: message text IS saved
    saved_row = database.insert_search_history(
        input_type="text",
        submitted_claim="Consented user claim text",
        consent_saved=True,
        language="Hinglish",
        is_claim=True,
        claim_confidence=0.88,
        match_status="No Match",
        matched_fact_check_id=None,
        matched_verdict=None,
        matched_publisher=None,
        similarity_score=0.25,
        processing_time_ms=35.0,
        db_path=db_file,
    )
    assert saved_row["consent_saved"] == 1
    assert saved_row["submitted_claim"] == "Consented user claim text"

    stats = database.get_statistics(db_path=db_file)
    assert stats["total_searches"] == 2
    assert stats["no_matches"] == 2
    assert stats["searches_by_language"]["English"] == 1
    assert stats["searches_by_language"]["Hinglish"] == 1

    assert database.delete_search_history_by_id(anon_row["id"], db_path=db_file) is True
    assert database.get_search_history_by_id(anon_row["id"], db_path=db_file) is None


def test_feedback_insertion(tmp_path: Path):
    db_file = tmp_path / "test_feedback.db"
    database.init_db(db_file)

    fb = database.insert_feedback(
        name="Aarav",
        email="aarav@example.com",
        category="Accuracy",
        rating=5,
        message="Great Hinglish matching support!",
        consent_given=True,
        db_path=db_file,
    )
    assert fb["id"] == 1
    assert fb["rating"] == 5
    assert fb["consent_given"] == 1
