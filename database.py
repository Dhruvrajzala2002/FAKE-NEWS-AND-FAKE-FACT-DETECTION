"""SQLite database management for FactMatch India using Python's built-in sqlite3."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Generator, Mapping, Optional, Sequence

DEFAULT_DB_PATH = Path(os.getenv("DATABASE_PATH", "data/factmatch.db"))


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _default_db_path() -> Path:
    """Resolve default database path, using writable /tmp on serverless platforms like Vercel."""
    env_path = os.getenv("DATABASE_PATH", "").strip()
    if env_path:
        return Path(env_path)
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return Path("/tmp/factmatch.db")
    return DEFAULT_DB_PATH


def get_db_path(db_path: Optional[Path | str] = None) -> Path:
    """Resolve and ensure parent directory exists for the SQLite database path."""
    path = Path(db_path) if db_path is not None else _default_db_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        fallback = Path("/tmp/factmatch.db")
        fallback.parent.mkdir(parents=True, exist_ok=True)
        return fallback


@contextmanager
def get_connection(db_path: Optional[Path | str] = None) -> Generator[sqlite3.Connection, None, None]:
    """Yield a configured sqlite3 connection with Row factory and foreign keys enabled."""
    resolved = get_db_path(db_path)
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path | str] = None) -> None:
    """Initialize all required SQLite tables and indexes."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS fact_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_text TEXT NOT NULL UNIQUE,
                publisher_name TEXT NOT NULL,
                original_verdict TEXT NOT NULL,
                review_date TEXT,
                source_url TEXT,
                language TEXT NOT NULL,
                explanation TEXT,
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS search_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                search_code TEXT NOT NULL,
                search_source TEXT NOT NULL DEFAULT 'Check News',
                input_type TEXT NOT NULL,
                submitted_claim TEXT,
                consent_saved INTEGER NOT NULL DEFAULT 0,
                language TEXT NOT NULL,
                is_claim INTEGER,
                claim_confidence REAL,
                match_status TEXT NOT NULL,
                matched_fact_check_id INTEGER,
                matched_verdict TEXT,
                matched_publisher TEXT,
                similarity_score REAL,
                processing_time_ms REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (matched_fact_check_id) REFERENCES fact_checks(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                email TEXT,
                category TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK(rating >= 1 AND rating <= 5),
                message TEXT NOT NULL,
                consent_given INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                search_id INTEGER,
                search_code TEXT,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (search_id) REFERENCES search_history(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_fact_checks_lang ON fact_checks(language);
            CREATE INDEX IF NOT EXISTS idx_search_history_created ON search_history(created_at);
            CREATE INDEX IF NOT EXISTS idx_search_history_status ON search_history(match_status);
            CREATE INDEX IF NOT EXISTS idx_activity_logs_created ON activity_logs(created_at);
            """
        )
        # Non-destructive migration for existing SQLite databases
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(search_history)").fetchall()}
        if "search_source" not in cols:
            conn.execute("ALTER TABLE search_history ADD COLUMN search_source TEXT NOT NULL DEFAULT 'Check News'")
        if "user_id" not in cols:
            conn.execute("ALTER TABLE search_history ADD COLUMN user_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_search_history_user ON search_history(user_id)")


def upsert_fact_checks(records: Sequence[Mapping[Any, Any]], db_path: Optional[Path | str] = None) -> int:
    """Insert or update fact-check records and return number of records processed."""
    if not records:
        return 0
    now = utc_now_iso()
    rows = [
        (
            rec["claim_text"],
            rec["publisher_name"],
            rec["original_verdict"],
            rec.get("review_date") or "",
            rec.get("source_url") or "",
            rec["language"],
            rec.get("explanation") or "",
            1 if rec.get("is_demo", True) else 0,
            now,
        )
        for rec in records
    ]
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO fact_checks (
                claim_text, publisher_name, original_verdict,
                review_date, source_url, language, explanation, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(claim_text) DO UPDATE SET
                publisher_name = excluded.publisher_name,
                original_verdict = excluded.original_verdict,
                review_date = excluded.review_date,
                source_url = excluded.source_url,
                language = excluded.language,
                explanation = excluded.explanation,
                is_demo = excluded.is_demo
            """,
            rows,
        )
    return len(rows)


def get_all_fact_checks(db_path: Optional[Path | str] = None) -> list[dict[str, Any]]:
    """Fetch all indexed fact-check records."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM fact_checks ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_fact_check_by_id(fact_check_id: int, db_path: Optional[Path | str] = None) -> Optional[dict[str, Any]]:
    """Fetch a single fact-check record by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM fact_checks WHERE id = ?",
            (fact_check_id,),
        ).fetchone()
    return dict(row) if row else None


def _normalize_history_record(row_dict: dict[str, Any]) -> dict[str, Any]:
    """Attach unified search history fields alongside existing SQLite columns."""
    source_val = row_dict.get("search_source") or "Check News"
    record_type = "check_fact" if source_val == "Check Fact" else "check_news"
    sim_score = row_dict.get("similarity_score")
    confidence = round(float(sim_score) * 100.0, 1) if sim_score is not None else None
    row_dict["type"] = record_type
    row_dict["userId"] = row_dict.get("user_id")
    row_dict["query"] = row_dict.get("submitted_claim")
    row_dict["result"] = row_dict.get("matched_verdict") or row_dict.get("match_status")
    row_dict["confidence"] = confidence
    row_dict["createdAt"] = row_dict.get("created_at")
    return row_dict


def _normalize_source_filter(search_source: Optional[str]) -> Optional[str]:
    if not search_source or search_source.strip().lower() == "all":
        return None
    norm = search_source.strip().lower().replace("_", " ")
    if norm == "check fact":
        return "Check Fact"
    if norm == "check news":
        return "Check News"
    return search_source.strip()


def insert_search_history(
    *,
    input_type: str,
    submitted_claim: Optional[str],
    consent_saved: bool,
    language: str,
    is_claim: Optional[bool],
    claim_confidence: Optional[float],
    match_status: str,
    matched_fact_check_id: Optional[int],
    matched_verdict: Optional[str],
    matched_publisher: Optional[str],
    similarity_score: Optional[float],
    processing_time_ms: Optional[float],
    search_source: str = "Check News",
    user_id: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """
    Record a search in search_history.
    Privacy rule: submitted_claim text is ONLY stored when consent_saved is True.
    Anonymous statistical metadata is always stored.
    """
    now = utc_now_iso()
    stored_claim = submitted_claim if consent_saved else None
    normalized_source = "Check Fact" if (search_source or "").strip().lower().replace("_", " ") == "check fact" else "Check News"
    normalized_user = user_id.strip().lower() if isinstance(user_id, str) and user_id.strip() else None
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO search_history (
                user_id, search_code, search_source, input_type, submitted_claim, consent_saved, language,
                is_claim, claim_confidence, match_status, matched_fact_check_id,
                matched_verdict, matched_publisher, similarity_score,
                processing_time_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized_user,
                "PENDING",
                normalized_source,
                input_type,
                stored_claim,
                1 if consent_saved else 0,
                language,
                1 if is_claim is True else (0 if is_claim is False else None),
                claim_confidence,
                match_status,
                matched_fact_check_id,
                matched_verdict,
                matched_publisher,
                similarity_score,
                processing_time_ms,
                now,
            ),
        )
        new_id = cursor.lastrowid
        search_code = f"SRCH-{new_id:04d}"
        conn.execute(
            "UPDATE search_history SET search_code = ? WHERE id = ?",
            (search_code, new_id),
        )
        row = conn.execute(
            "SELECT * FROM search_history WHERE id = ?",
            (new_id,),
        ).fetchone()
    return _normalize_history_record(dict(row))


def get_search_history(
    limit: int = 50,
    language: Optional[str] = None,
    match_status: Optional[str] = None,
    search_source: Optional[str] = None,
    user_id: Optional[str] = None,
    q: Optional[str] = None,
    sort: str = "newest",
    db_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Return search history records scoped to the caller's user_id (or anonymous records)."""
    clauses: list[str] = []
    params: list[Any] = []
    normalized_user = user_id.strip().lower() if isinstance(user_id, str) and user_id.strip() else None
    if normalized_user is not None:
        clauses.append("sh.user_id = ?")
        params.append(normalized_user)
    else:
        clauses.append("sh.user_id IS NULL")

    if language and language.lower() != "all":
        clauses.append("sh.language = ?")
        params.append(language)
    if match_status and match_status.lower() != "all":
        clauses.append("sh.match_status = ?")
        params.append(match_status)
    normalized_source = _normalize_source_filter(search_source)
    if normalized_source:
        clauses.append("sh.search_source = ?")
        params.append(normalized_source)
    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        clauses.append(
            "("
            "LOWER(COALESCE(sh.submitted_claim, '')) LIKE ? "
            "OR LOWER(sh.search_code) LIKE ? "
            "OR LOWER(COALESCE(sh.matched_verdict, '')) LIKE ? "
            "OR LOWER(COALESCE(sh.matched_publisher, '')) LIKE ? "
            "OR LOWER(sh.match_status) LIKE ?"
            ")"
        )
        params.extend([needle, needle, needle, needle, needle])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_dir = "ASC" if (sort or "").strip().lower() == "oldest" else "DESC"
    params.append(limit)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT
                sh.*,
                fc.claim_text AS matched_claim_text,
                fc.explanation AS matched_explanation,
                fc.source_url AS matched_source_url,
                fc.review_date AS matched_review_date,
                fc.is_demo AS matched_is_demo
            FROM search_history sh
            LEFT JOIN fact_checks fc ON sh.matched_fact_check_id = fc.id
            {where_sql}
            ORDER BY sh.id {order_dir}
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
    return [_normalize_history_record(dict(r)) for r in rows]


def get_search_history_by_id(
    search_id: int,
    user_id: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    """Return a single search history entry scoped to the caller's user_id."""
    normalized_user = user_id.strip().lower() if isinstance(user_id, str) and user_id.strip() else None
    user_clause = "sh.user_id = ?" if normalized_user is not None else "sh.user_id IS NULL"
    params: tuple[Any, ...] = (search_id, normalized_user) if normalized_user is not None else (search_id,)
    with get_connection(db_path) as conn:
        row = conn.execute(
            f"""
            SELECT
                sh.*,
                fc.claim_text AS matched_claim_text,
                fc.explanation AS matched_explanation,
                fc.source_url AS matched_source_url,
                fc.review_date AS matched_review_date,
                fc.is_demo AS matched_is_demo
            FROM search_history sh
            LEFT JOIN fact_checks fc ON sh.matched_fact_check_id = fc.id
            WHERE sh.id = ? AND {user_clause}
            """,
            params,
        ).fetchone()
    return _normalize_history_record(dict(row)) if row else None


def delete_search_history_by_id(
    search_id: int,
    user_id: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> bool:
    """Delete a search history entry by ID scoped to user_id. Returns True if deleted."""
    normalized_user = user_id.strip().lower() if isinstance(user_id, str) and user_id.strip() else None
    with get_connection(db_path) as conn:
        if normalized_user is not None:
            cursor = conn.execute(
                "DELETE FROM search_history WHERE id = ? AND user_id = ?",
                (search_id, normalized_user),
            )
        else:
            cursor = conn.execute(
                "DELETE FROM search_history WHERE id = ? AND user_id IS NULL",
                (search_id,),
            )
        return cursor.rowcount > 0


def clear_search_history(
    user_id: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> int:
    """Delete all search history entries belonging to user_id (or anonymous entries)."""
    normalized_user = user_id.strip().lower() if isinstance(user_id, str) and user_id.strip() else None
    with get_connection(db_path) as conn:
        if normalized_user is not None:
            cursor = conn.execute(
                "DELETE FROM search_history WHERE user_id = ?",
                (normalized_user,),
            )
        else:
            cursor = conn.execute("DELETE FROM search_history WHERE user_id IS NULL")
        return int(cursor.rowcount)


def insert_feedback(
    *,
    name: Optional[str],
    email: Optional[str],
    category: str,
    rating: int,
    message: str,
    consent_given: bool,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Store consented user feedback in SQLite."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO feedback (name, email, category, rating, message, consent_given, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (name or "").strip() or "Anonymous",
                (email or "").strip() or None,
                category.strip(),
                int(rating),
                message.strip(),
                1 if consent_given else 0,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM feedback WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def insert_activity_logs(
    events: list[dict[str, Any]],
    db_path: Optional[Path | str] = None,
) -> None:
    """Record application/pipeline activity timeline events in SQLite."""
    if not events:
        return
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        for ev in events:
            conn.execute(
                """
                INSERT INTO activity_logs (search_id, search_code, event_type, title, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.get("search_id"),
                    ev.get("search_code"),
                    ev["event_type"],
                    ev["title"],
                    ev.get("details") or "",
                    ev.get("created_at") or now,
                ),
            )


def get_recent_activities(limit: int = 20, db_path: Optional[Path | str] = None) -> list[dict[str, Any]]:
    """Fetch recent application activity timeline items ordered newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, search_id, search_code, event_type, title, details, created_at
            FROM activity_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_statistics(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Compute real-time statistics directly from SQLite tables."""
    now_utc = datetime.now(timezone.utc)
    today_utc = now_utc.strftime("%Y-%m-%d")
    with get_connection(db_path) as conn:
        total_fact_checks = conn.execute("SELECT COUNT(*) FROM fact_checks").fetchone()[0]
        total_searches = conn.execute("SELECT COUNT(*) FROM search_history").fetchone()[0]
        matched_count = conn.execute(
            "SELECT COUNT(*) FROM search_history WHERE match_status = 'Matched'"
        ).fetchone()[0]
        no_match_count = conn.execute(
            "SELECT COUNT(*) FROM search_history WHERE match_status = 'No Match'"
        ).fetchone()[0]
        not_claim_count = conn.execute(
            "SELECT COUNT(*) FROM search_history WHERE match_status = 'Not a Claim'"
        ).fetchone()[0]
        error_count = conn.execute(
            "SELECT COUNT(*) FROM search_history WHERE match_status = 'Error'"
        ).fetchone()[0]
        today_searches = conn.execute(
            "SELECT COUNT(*) FROM search_history WHERE substr(created_at, 1, 10) = ?",
            (today_utc,),
        ).fetchone()[0]
        avg_proc_row = conn.execute(
            "SELECT AVG(processing_time_ms) FROM search_history WHERE processing_time_ms IS NOT NULL"
        ).fetchone()[0]
        avg_sim_row = conn.execute(
            "SELECT AVG(similarity_score) FROM search_history WHERE similarity_score IS NOT NULL"
        ).fetchone()[0]

        lang_rows = conn.execute(
            "SELECT language, COUNT(*) AS count FROM search_history GROUP BY language ORDER BY count DESC"
        ).fetchall()
        fc_lang_rows = conn.execute(
            "SELECT language, COUNT(*) AS count FROM fact_checks GROUP BY language ORDER BY count DESC"
        ).fetchall()
        fc_verdict_rows = conn.execute(
            "SELECT original_verdict, COUNT(*) AS count FROM fact_checks GROUP BY original_verdict ORDER BY count DESC"
        ).fetchall()
        daily_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
            FROM search_history
            WHERE date(substr(created_at, 1, 10)) >= date('now', '-6 days')
            GROUP BY day
            ORDER BY day ASC
            """
        ).fetchall()
        prev_week_count = conn.execute(
            """
            SELECT COUNT(*) FROM search_history
            WHERE date(substr(created_at, 1, 10)) >= date('now', '-13 days')
              AND date(substr(created_at, 1, 10)) <= date('now', '-7 days')
            """
        ).fetchone()[0]
        feedback_count = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        avg_rating = conn.execute("SELECT AVG(rating) FROM feedback").fetchone()[0]

    daily_map = {r["day"]: int(r["count"]) for r in daily_rows}
    last_7_days: list[dict[str, Any]] = []
    for offset in range(6, -1, -1):
        day_str = (now_utc - timedelta(days=offset)).strftime("%Y-%m-%d")
        last_7_days.append({"date": day_str, "count": daily_map.get(day_str, 0)})

    current_week_count = sum(int(d["count"]) for d in last_7_days)
    if prev_week_count > 0:
        weekly_change_pct: Optional[float] = round(((current_week_count - prev_week_count) / prev_week_count) * 100.0, 1)
    else:
        weekly_change_pct = None

    return {
        "total_searches": int(total_searches),
        "total_fact_checks": int(total_fact_checks),
        "verified_matches": int(matched_count),
        "no_matches": int(no_match_count),
        "not_a_claim_count": int(not_claim_count),
        "error_count": int(error_count),
        "today_searches": int(today_searches),
        "avg_processing_time_ms": round(float(avg_proc_row), 2) if avg_proc_row is not None else None,
        "avg_similarity_score": round(float(avg_sim_row), 4) if avg_sim_row is not None else None,
        "searches_by_language": {r["language"]: int(r["count"]) for r in lang_rows},
        "fact_checks_by_language": {r["language"]: int(r["count"]) for r in fc_lang_rows},
        "fact_checks_by_verdict": {r["original_verdict"]: int(r["count"]) for r in fc_verdict_rows},
        "daily_searches_last_7_days": last_7_days,
        "weekly_trend": {
            "current_7_days": int(current_week_count),
            "previous_7_days": int(prev_week_count),
            "change_pct": weekly_change_pct,
        },
        "feedback_count": int(feedback_count),
        "average_feedback_rating": round(float(avg_rating), 2) if avg_rating is not None else None,
    }


def get_analytics_summary(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Return the six primary dashboard summary metrics and period comparisons from SQLite."""
    now_utc = datetime.now(timezone.utc)
    today_utc = now_utc.strftime("%Y-%m-%d")
    yesterday_utc = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_searches,
                SUM(CASE WHEN match_status != 'Error' THEN 1 ELSE 0 END) AS total_verifications,
                SUM(CASE WHEN match_status = 'Matched' THEN 1 ELSE 0 END) AS verified_matches,
                SUM(CASE WHEN match_status = 'No Match' THEN 1 ELSE 0 END) AS no_matches,
                SUM(CASE WHEN match_status = 'Not a Claim' THEN 1 ELSE 0 END) AS not_a_claim_count,
                SUM(CASE WHEN match_status = 'Error' THEN 1 ELSE 0 END) AS error_count,
                AVG(processing_time_ms) AS avg_processing_time_ms,
                SUM(CASE WHEN substr(created_at, 1, 10) = ? THEN 1 ELSE 0 END) AS today_searches,
                SUM(CASE WHEN substr(created_at, 1, 10) = ? THEN 1 ELSE 0 END) AS yesterday_searches
            FROM search_history
            """,
            (today_utc, yesterday_utc),
        ).fetchone()
        total_fact_checks = conn.execute("SELECT COUNT(*) FROM fact_checks").fetchone()[0]

    total_searches = int(row["total_searches"] or 0)
    total_verifications = int(row["total_verifications"] or 0)
    verified_matches = int(row["verified_matches"] or 0)
    no_matches = int(row["no_matches"] or 0)
    today_searches = int(row["today_searches"] or 0)
    yesterday_searches = int(row["yesterday_searches"] or 0)
    avg_proc = round(float(row["avg_processing_time_ms"]), 2) if row["avg_processing_time_ms"] is not None else None

    today_change_pct: Optional[float] = None
    if yesterday_searches > 0:
        today_change_pct = round(((today_searches - yesterday_searches) / yesterday_searches) * 100.0, 1)

    match_rate_pct: Optional[float] = None
    if total_searches > 0:
        match_rate_pct = round((verified_matches / total_searches) * 100.0, 1)

    return {
        "total_searches": total_searches,
        "total_verifications": total_verifications,
        "verified_matches": verified_matches,
        "no_matches": no_matches,
        "not_a_claim_count": int(row["not_a_claim_count"] or 0),
        "error_count": int(row["error_count"] or 0),
        "avg_processing_time_ms": avg_proc,
        "today_searches": today_searches,
        "yesterday_searches": yesterday_searches,
        "today_change_pct": today_change_pct,
        "match_rate_pct": match_rate_pct,
        "total_fact_checks": int(total_fact_checks),
    }


def get_daily_activity(days: int = 7, db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Return daily total searches, verifications, and matched counts for the last N days."""
    clamped_days = days if days in {7, 30, 90} else 7
    now_utc = datetime.now(timezone.utc)
    start_day = (now_utc - timedelta(days=clamped_days - 1)).strftime("%Y-%m-%d")

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                substr(created_at, 1, 10) AS day,
                COUNT(*) AS total_searches,
                SUM(CASE WHEN match_status != 'Error' THEN 1 ELSE 0 END) AS verifications,
                SUM(CASE WHEN match_status = 'Matched' THEN 1 ELSE 0 END) AS matched
            FROM search_history
            WHERE substr(created_at, 1, 10) >= ?
            GROUP BY day
            ORDER BY day ASC
            """,
            (start_day,),
        ).fetchall()

    by_day = {r["day"]: r for r in rows}
    series: list[dict[str, Any]] = []
    total_in_range = 0
    for offset in range(clamped_days - 1, -1, -1):
        day_str = (now_utc - timedelta(days=offset)).strftime("%Y-%m-%d")
        rec = by_day.get(day_str)
        day_total = int(rec["total_searches"]) if rec else 0
        total_in_range += day_total
        series.append(
            {
                "date": day_str,
                "total_searches": day_total,
                "verifications": int(rec["verifications"]) if rec else 0,
                "matched": int(rec["matched"]) if rec else 0,
            }
        )

    return {
        "days": clamped_days,
        "has_data": total_in_range > 0,
        "total_in_range": total_in_range,
        "series": series,
    }


def get_verification_distribution(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """
    Aggregate search outcomes into confirmed fact-check verdict categories
    (Verified True, Verified False, Misleading, Unverified) without confusing
    similarity scores for truth verdicts.
    """
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN match_status = 'Matched' AND LOWER(COALESCE(matched_verdict, '')) LIKE '%true%' THEN 1 ELSE 0 END) AS verified_true,
                SUM(CASE WHEN match_status = 'Matched' AND (LOWER(COALESCE(matched_verdict, '')) LIKE '%false%' OR LOWER(COALESCE(matched_verdict, '')) LIKE '%fake%') THEN 1 ELSE 0 END) AS verified_false,
                SUM(CASE WHEN match_status = 'Matched' AND LOWER(COALESCE(matched_verdict, '')) LIKE '%mislead%' THEN 1 ELSE 0 END) AS misleading,
                SUM(CASE WHEN match_status != 'Matched' OR (
                    LOWER(COALESCE(matched_verdict, '')) NOT LIKE '%true%'
                    AND LOWER(COALESCE(matched_verdict, '')) NOT LIKE '%false%'
                    AND LOWER(COALESCE(matched_verdict, '')) NOT LIKE '%fake%'
                    AND LOWER(COALESCE(matched_verdict, '')) NOT LIKE '%mislead%'
                ) THEN 1 ELSE 0 END) AS unverified
            FROM search_history
            """
        ).fetchone()

    total = int(row["total"] or 0)
    buckets = [
        ("Verified True", int(row["verified_true"] or 0)),
        ("Verified False", int(row["verified_false"] or 0)),
        ("Misleading", int(row["misleading"] or 0)),
        ("Unverified", int(row["unverified"] or 0)),
    ]
    items = [
        {
            "label": label,
            "count": count,
            "percentage": round((count / total) * 100.0, 1) if total > 0 else 0.0,
        }
        for label, count in buckets
    ]
    return {"has_data": total > 0, "total": total, "items": items}


def get_language_distribution(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Aggregate search counts and percentages across supported languages."""
    supported = ["English", "Hindi", "Gujarati", "Hinglish"]
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT language, COUNT(*) AS count FROM search_history GROUP BY language"
        ).fetchall()

    counts_map = {r["language"]: int(r["count"]) for r in rows}
    total = sum(counts_map.get(lang, 0) for lang in supported)
    items = [
        {
            "language": lang,
            "count": counts_map.get(lang, 0),
            "percentage": round((counts_map.get(lang, 0) / total) * 100.0, 1) if total > 0 else 0.0,
        }
        for lang in supported
    ]
    return {"has_data": total > 0, "total": total, "items": items}


def get_verification_performance(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Aggregate retrieval outcomes using backend status definitions."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN match_status = 'Matched' THEN 1 ELSE 0 END) AS successful_retrievals,
                SUM(CASE WHEN match_status IN ('No Match', 'Not a Claim') THEN 1 ELSE 0 END) AS no_match_results,
                SUM(CASE WHEN match_status = 'Error' THEN 1 ELSE 0 END) AS failed_requests
            FROM search_history
            """
        ).fetchone()

    total = int(row["total"] or 0)
    buckets = [
        ("Successful Retrievals", int(row["successful_retrievals"] or 0)),
        ("No-Match Results", int(row["no_match_results"] or 0)),
        ("Failed Requests", int(row["failed_requests"] or 0)),
    ]
    items = [
        {
            "label": label,
            "count": count,
            "percentage": round((count / total) * 100.0, 1) if total > 0 else 0.0,
        }
        for label, count in buckets
    ]
    return {"has_data": total > 0, "total": total, "items": items}


def get_paginated_recent_searches(
    *,
    limit: int = 10,
    page: int = 1,
    q: Optional[str] = None,
    status: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Return paginated recent search history records with optional text and status filtering."""
    clauses: list[str] = []
    params: list[Any] = []
    if q and q.strip():
        like_val = f"%{q.strip()}%"
        clauses.append("(COALESCE(sh.submitted_claim, '') LIKE ? OR sh.search_code LIKE ? OR sh.language LIKE ?)")
        params.extend([like_val, like_val, like_val])
    if status and status.lower() != "all":
        clauses.append("sh.match_status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    safe_limit = max(1, min(limit, 50))
    safe_page = max(1, page)
    offset = (safe_page - 1) * safe_limit

    with get_connection(db_path) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM search_history sh {where_sql}",
            tuple(params),
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT
                sh.id,
                sh.search_code,
                sh.input_type,
                sh.submitted_claim,
                sh.language,
                sh.match_status,
                sh.matched_verdict,
                sh.matched_publisher,
                sh.similarity_score,
                sh.processing_time_ms,
                sh.created_at
            FROM search_history sh
            {where_sql}
            ORDER BY sh.id DESC
            LIMIT ? OFFSET ?
            """,
            tuple(params + [safe_limit, offset]),
        ).fetchall()

    total_int = int(total)
    total_pages = max(1, (total_int + safe_limit - 1) // safe_limit)
    return {
        "total": total_int,
        "page": safe_page,
        "limit": safe_limit,
        "total_pages": total_pages,
        "items": [dict(r) for r in rows],
    }


def check_db_health(db_path: Optional[Path | str] = None) -> dict[str, Any]:
    """Verify database connectivity and table readiness."""
    try:
        with get_connection(db_path) as conn:
            fc_count = conn.execute("SELECT COUNT(*) FROM fact_checks").fetchone()[0]
            sh_count = conn.execute("SELECT COUNT(*) FROM search_history").fetchone()[0]
        return {
            "status": "connected",
            "fact_checks_count": int(fc_count),
            "search_history_count": int(sh_count),
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc),
        }
