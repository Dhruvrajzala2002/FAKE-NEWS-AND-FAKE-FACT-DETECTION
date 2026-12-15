"""FastAPI backend entry point for FactMatch India – Fact & Fake News Detection System."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import collector
import database
from ml.pipeline import FactMatchPipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("factmatch")

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

# Application singleton state
pipeline = FactMatchPipeline()

# Temporary demo accounts (stateless HMAC-SHA256 tokens for serverless compatibility)
TEMP_DEMO_USERS: dict[str, dict[str, str]] = {
    "admin@factmatch.in": {
        "password": os.getenv("DEMO_ADMIN_PASSWORD", "FactMatch@2026"),
        "name": "Demo Admin",
        "role": "Fact-Check Administrator",
    },
    "analyst@factmatch.in": {
        "password": os.getenv("DEMO_ANALYST_PASSWORD", "demo123"),
        "name": "Fact Analyst",
        "role": "Verification Analyst",
    },
}
TEMP_REVOKED_TOKENS: set[str] = set()
_SESSION_SECRET = os.getenv("APP_SESSION_SECRET", "factmatch-temp-demo-session-key").encode("utf-8")


def _sign_session_token(session_user: dict[str, str], ttl_seconds: int = 86400) -> str:
    """Create an HMAC-SHA256 signed session token safe across serverless instances."""
    payload = {
        "u": session_user["username"],
        "n": session_user["name"],
        "r": session_user["role"],
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_SESSION_SECRET, b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64_payload}.{b64_sig}"


def _verify_session_token(token: str) -> Optional[dict[str, str]]:
    """Verify HMAC-SHA256 signed session token and expiration."""
    if not token or token in TEMP_REVOKED_TOKENS or "." not in token:
        return None
    try:
        b64_payload, b64_sig = token.split(".", 1)
        expected_sig = hmac.new(_SESSION_SECRET, b64_payload.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(b64_sig, expected_b64):
            return None
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return {
            "username": str(payload["u"]),
            "name": str(payload["n"]),
            "role": str(payload["r"]),
        }
    except Exception:
        return None


def _get_optional_session_user(request: Request) -> Optional[dict[str, Any]]:
    """Return the authenticated session user if a valid Bearer token is provided."""
    auth_header = (request.headers.get("authorization") or "").strip()
    if not auth_header:
        return None
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header.")
    token = auth_header.split(" ", 1)[1].strip()
    user = _verify_session_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return user


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=3, max_length=120)


class CheckRequest(BaseModel):
    text: Optional[str] = Field(default=None, description="News claim or message text to verify")
    url: Optional[str] = Field(default=None, description="Public news article URL to extract and verify")
    language: Optional[str] = Field(default="Auto", description="English, Hindi, Gujarati, Hinglish, or Auto")
    consent_save: bool = Field(
        default=False,
        description="Explicit user consent to save the submitted claim text in Search History",
    )
    search_source: Optional[str] = Field(default="Check News", description="Origin page: Check News or Check Fact")
    top_k: int = Field(default=5, ge=1, le=10)


class FeedbackRequest(BaseModel):
    name: Optional[str] = Field(default="Anonymous", max_length=100)
    email: Optional[str] = Field(default=None, max_length=120)
    category: str = Field(..., min_length=2, max_length=50)
    rating: int = Field(..., ge=1, le=5)
    message: str = Field(..., min_length=5, max_length=2000)
    consent_given: bool = Field(..., description="User consent to store feedback in SQLite")


_initialized = False


def initialize_system(db_path: Optional[Path | str] = None, preload_model: bool = True) -> dict[str, Any]:
    """Initialize SQLite schema, sync fact-checks with Pandas, and build similarity index."""
    global _initialized
    extra_csvs = [
        p
        for p in (
            BASE_DIR / "data" / "welfake_factchecks.csv",
            BASE_DIR / "data" / "kaggle_cleaned_factchecks.csv",
        )
        if p.exists()
    ]
    sync_summary = collector.sync_fact_checks_to_db(
        csv_path=BASE_DIR / "data" / "sample_factchecks.csv",
        db_path=db_path,
        extra_csv_paths=extra_csvs,
    )
    fact_checks = database.get_all_fact_checks(db_path=db_path)
    if preload_model:
        try:
            pipeline.index_fact_checks(fact_checks)
        except Exception as exc:
            logger.warning("Failed to preload embedding index: %s", exc)
    _initialized = True
    return sync_summary


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle for FactMatch India."""
    initialize_system(preload_model=True)
    yield


app = FastAPI(
    title="FactMatch India API",
    description=(
        "Multilingual Fact & Fake News Detection System (English, Hindi, Gujarati, Hinglish) "
        "powered by paraphrase-multilingual-MiniLM-L12-v2, TF-IDF, Logistic Regression, NumPy cosine similarity, and SQLite."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def ensure_serverless_initialized(request: Request, call_next):
    """Ensure SQLite, ML index, and security headers are applied on every response."""
    if not _initialized and request.url.path.startswith("/api/"):
        initialize_system(preload_model=True)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    from fastapi.responses import PlainTextResponse

    return PlainTextResponse("User-agent: *\nDisallow: /login\nDisallow: /login.html\n")


def _ensure_index_ready() -> None:
    """Lazily build the ML index if not yet loaded."""
    if not _initialized:
        initialize_system(preload_model=True)
    elif pipeline.indexed_count == 0:
        fact_checks = database.get_all_fact_checks()
        if fact_checks:
            pipeline.index_fact_checks(fact_checks)


@app.get("/api/health", tags=["System"])
def api_health() -> dict[str, Any]:
    """Return real-time health status of FastAPI, SQLite, dataset, OCR, and ML models."""
    db_health = database.check_db_health()
    ocr_status = (
        "available (Windows.Media.Ocr)"
        if os.name == "nt"
        else "png-metadata-only (Windows OCR unavailable on Linux)"
    )
    model_loaded = pipeline.embedder.is_loaded
    model_error = "unavailable" if pipeline.embedder.load_error else None

    return {
        "status": "healthy" if db_health.get("status") == "connected" else "degraded",
        "service": "FactMatch India",
        "database": db_health,
        "dataset": {
            "status": "loaded" if db_health.get("fact_checks_count", 0) > 0 else "empty",
            "indexed_records": pipeline.indexed_count,
            "total_records": db_health.get("fact_checks_count", 0),
        },
        "ml_models": {
            "embedding_model": pipeline.embedder.model_name,
            "embedding_mode": pipeline.embedder.backend_mode,
            "embedding_loaded": model_loaded,
            "embedding_error": model_error,
            "claim_classifier_ready": pipeline.classifier.is_ready,
        },
        "ocr": {
            "status": ocr_status,
        },
    }


@app.post(
    "/api/check",
    tags=["Fact Verification"],
    openapi_extra={
        "requestBody": {
            "content": {
                "application/json": {
                    "schema": CheckRequest.model_json_schema(),
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "url": {"type": "string"},
                            "language": {"type": "string", "default": "Auto"},
                            "consent_save": {"type": "boolean", "default": False},
                            "image": {"type": "string", "format": "binary"},
                        },
                    }
                },
            }
        }
    },
)
async def api_check_news(request: Request) -> dict[str, Any]:
    """
    Verify a news claim from text, article URL, or uploaded image.
    Supports both application/json and multipart/form-data payloads.
    """
    content_type = (request.headers.get("content-type") or "").lower()

    text: Optional[str] = None
    url: Optional[str] = None
    language: Optional[str] = "Auto"
    consent_save = False
    search_source = "Check News"
    top_k = 5
    image_bytes: Optional[bytes] = None
    image_filename: Optional[str] = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        text = str(form.get("text") or "").strip() or None
        url = str(form.get("url") or "").strip() or None
        language = str(form.get("language") or "Auto").strip()
        consent_raw = str(form.get("consent_save") or "false").strip().lower()
        consent_save = consent_raw in {"true", "1", "yes", "on"}
        search_source = str(form.get("search_source") or "Check News").strip()
        upload = form.get("image")
        if upload is not None and hasattr(upload, "read"):
            raw_bytes = await upload.read()
            if raw_bytes:
                image_bytes = raw_bytes
                image_filename = getattr(upload, "filename", "upload.png")
    else:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON request body.")
        parsed = CheckRequest(**body)
        text = parsed.text
        url = parsed.url
        language = parsed.language
        consent_save = parsed.consent_save
        search_source = parsed.search_source or "Check News"
        top_k = parsed.top_k

    _ensure_index_ready()

    try:
        result = pipeline.run(
            text=text,
            url=url,
            image_bytes=image_bytes,
            image_filename=image_filename,
            selected_language=language,
            top_k=top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Verification pipeline failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Could not process verification request. Please check your input and try again.",
        )

    # Live Google Fact Check Tools API fallback when local DB has no match and API key is set
    result["live_api_lookup"] = False
    if result["match_status"] == "No Match" and os.getenv("GOOGLE_FACT_CHECK_API_KEY", "").strip():
        live_records = collector.fetch_google_fact_checks(result["cleaned_claim"][:180], page_size=10)
        if live_records:
            import pandas as pd
            cleaned_live = collector.clean_factcheck_dataframe(pd.DataFrame(live_records))
            if not cleaned_live.empty:
                database.upsert_fact_checks(cleaned_live.to_dict(orient="records"))
                pipeline.index_fact_checks(database.get_all_fact_checks())
                live_retrieval = pipeline.retriever.search(result["cleaned_claim"], top_k=top_k)
                result["candidates"] = live_retrieval["candidates"]
                result["live_api_lookup"] = True
                if live_retrieval["matched"] and live_retrieval["best_match"] is not None:
                    best = live_retrieval["best_match"]
                    result["match_status"] = "Matched"
                    result["matched_fact_check"] = best
                    result["similarity_score"] = best["matching_score"]
                    result["message"] = "Matching published fact-check retrieved via Google Fact Check API."

    session_user = _get_optional_session_user(request)
    user_id = session_user["username"] if session_user else None

    matched_fc = result.get("matched_fact_check")
    history_row = database.insert_search_history(
        input_type=result["input_type"],
        submitted_claim=result["submitted_claim"],
        consent_saved=consent_save,
        language=result["language"],
        is_claim=result["is_claim"],
        claim_confidence=result["claim_confidence"],
        match_status=result["match_status"],
        matched_fact_check_id=matched_fc["fact_check_id"] if matched_fc else None,
        matched_verdict=matched_fc["original_verdict"] if matched_fc else None,
        matched_publisher=matched_fc["publisher_name"] if matched_fc else None,
        similarity_score=result["similarity_score"],
        processing_time_ms=result["processing_time_ms"],
        search_source=search_source,
        user_id=user_id,
    )

    result["search_id"] = history_row["id"]
    result["search_code"] = history_row["search_code"]
    result["search_source"] = history_row["search_source"]
    result["type"] = history_row["type"]
    result["user_id"] = user_id
    result["consent_saved"] = consent_save
    result["created_at"] = history_row["created_at"]

    score_pct = round(float(result["similarity_score"] or 0.0) * 100.0, 1)
    events: list[dict[str, Any]] = []
    if result["input_type"] == "image":
        events.append({
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "image_uploaded",
            "title": "Image uploaded for verification",
            "details": f"File: {image_filename or 'uploaded image'}",
        })
        events.append({
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "ocr_extracted",
            "title": "Text extracted using OCR",
            "details": f"Method: {result['extraction_method']} ({result['language']})",
        })
    else:
        events.append({
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "claim_submitted",
            "title": "News claim submitted",
            "details": f"Input: {result['input_type']} • Language: {result['language']}",
        })
    events.extend([
        {
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "matching_completed",
            "title": "Fact-check matching completed",
            "details": f"Status: {result['match_status']} ({score_pct}% matching score)",
        },
        {
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "result_generated",
            "title": "Search result generated",
            "details": f"Processed in {result['processing_time_ms']} ms",
        },
        {
            "search_id": history_row["id"],
            "search_code": history_row["search_code"],
            "event_type": "search_saved",
            "title": "Search saved to history",
            "details": f"Reference {history_row['search_code']}",
        },
    ])
    database.insert_activity_logs(events)
    return result


@app.get("/api/history", tags=["History"])
def api_get_history(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    language: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    sort: str = Query(default="newest"),
) -> dict[str, Any]:
    """List search history records from SQLite scoped to the authenticated user."""
    session_user = _get_optional_session_user(request)
    user_id = session_user["username"] if session_user else None
    items = database.get_search_history(
        limit=limit,
        language=language,
        match_status=status,
        search_source=source,
        user_id=user_id,
        q=q,
        sort=sort,
    )
    return {"count": len(items), "items": items}


@app.delete("/api/history", tags=["History"])
def api_clear_history(request: Request) -> dict[str, Any]:
    """Clear all search history records belonging to the current user."""
    session_user = _get_optional_session_user(request)
    user_id = session_user["username"] if session_user else None
    deleted_count = database.clear_search_history(user_id=user_id)
    return {"cleared": True, "deleted_count": deleted_count}


@app.get("/api/history/{search_id}", tags=["History"])
def api_get_history_detail(search_id: int, request: Request) -> dict[str, Any]:
    """Retrieve a specific search history entry by ID scoped to the current user."""
    session_user = _get_optional_session_user(request)
    user_id = session_user["username"] if session_user else None
    item = database.get_search_history_by_id(search_id, user_id=user_id)
    if not item:
        raise HTTPException(status_code=404, detail="Search history record not found.")
    return item


@app.delete("/api/history/{search_id}", tags=["History"])
def api_delete_history(search_id: int, request: Request) -> dict[str, Any]:
    """Delete a search history record by ID scoped to the current user."""
    session_user = _get_optional_session_user(request)
    user_id = session_user["username"] if session_user else None
    deleted = database.delete_search_history_by_id(search_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Search history record not found.")
    return {"deleted": True, "id": search_id}


@app.get("/api/statistics", tags=["Analytics"])
def api_get_statistics() -> dict[str, Any]:
    """Return real-time SQLite search and fact-check dataset statistics."""
    return database.get_statistics()


@app.get("/api/activities", tags=["Analytics"])
def api_get_activities(limit: int = Query(default=15, ge=1, le=50)) -> dict[str, Any]:
    """Return recent application pipeline activity timeline events from SQLite."""
    items = database.get_recent_activities(limit=limit)
    return {"count": len(items), "items": items}


@app.get("/api/analytics/summary", tags=["Analytics"])
def api_analytics_summary() -> dict[str, Any]:
    """Return the 6 dashboard analytics summary cards and period comparisons from SQLite."""
    return database.get_analytics_summary()


@app.get("/api/analytics/daily-activity", tags=["Analytics"])
def api_analytics_daily_activity(days: int = Query(default=7)) -> dict[str, Any]:
    """Return daily searches and verifications over the last 7, 30, or 90 days."""
    if days not in {7, 30, 90}:
        raise HTTPException(status_code=400, detail="Parameter 'days' must be one of 7, 30, or 90.")
    return database.get_daily_activity(days=days)


@app.get("/api/analytics/language-distribution", tags=["Analytics"])
def api_analytics_language_distribution() -> dict[str, Any]:
    """Return search counts and percentages for English, Hindi, Gujarati, and Hinglish."""
    return database.get_language_distribution()


@app.get("/api/analytics/verification-distribution", tags=["Analytics"])
def api_analytics_verification_distribution() -> dict[str, Any]:
    """Return confirmed verdict distribution (Verified True, Verified False, Misleading, Unverified)."""
    return database.get_verification_distribution()


@app.get("/api/analytics/verification-performance", tags=["Analytics"])
def api_analytics_verification_performance() -> dict[str, Any]:
    """Return retrieval outcome distribution (Successful Retrievals, No-Match Results, Failed Requests)."""
    return database.get_verification_performance()


@app.get("/api/analytics/recent-searches", tags=["Analytics"])
def api_analytics_recent_searches(
    limit: int = Query(default=10, ge=1, le=50),
    page: int = Query(default=1, ge=1),
    q: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    """Return paginated and filterable recent search records from SQLite."""
    return database.get_paginated_recent_searches(limit=limit, page=page, q=q, status=status)


@app.get("/api/fact-checks", tags=["Dataset"])
def api_get_fact_checks(
    q: Optional[str] = Query(default=None),
    language: Optional[str] = Query(default=None),
    verdict: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    """Return indexed fact-check records (sample records clearly marked with is_demo)."""
    items = database.get_all_fact_checks()
    if q and q.strip():
        needle = q.strip().lower()
        items = [
            it for it in items
            if needle in (it.get("claim_text") or "").lower()
            or needle in (it.get("explanation") or "").lower()
            or needle in (it.get("publisher_name") or "").lower()
        ]
    if language and language.lower() != "all":
        items = [it for it in items if (it.get("language") or "").lower() == language.lower()]
    if verdict and verdict.lower() != "all":
        items = [it for it in items if (it.get("original_verdict") or "").lower() == verdict.lower()]
    return {"count": len(items), "items": items}


@app.post("/api/feedback", tags=["Feedback"], status_code=201)
def api_submit_feedback(payload: FeedbackRequest) -> dict[str, Any]:
    """Save user feedback when explicit consent is provided."""
    if not payload.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Consent is required before storing feedback in the database.",
        )
    saved = database.insert_feedback(
        name=payload.name,
        email=payload.email,
        category=payload.category,
        rating=payload.rating,
        message=payload.message,
        consent_given=payload.consent_given,
    )
    return {"saved": True, "feedback": saved}


# --- Temporary Demo Authentication ---
@app.post("/api/auth/login", tags=["Auth"])
def api_login(payload: LoginRequest) -> dict[str, Any]:
    """Authenticate against temporary demo accounts and issue a session token."""
    username = payload.username.strip().lower()
    user_rec = TEMP_DEMO_USERS.get(username)
    if not user_rec or not secrets.compare_digest(payload.password, user_rec["password"]):
        raise HTTPException(status_code=401, detail="Invalid email/username or password.")

    session_user = {
        "username": username,
        "name": user_rec["name"],
        "role": user_rec["role"],
    }
    token = _sign_session_token(session_user)
    return {
        "authenticated": True,
        "token": token,
        "user": session_user,
    }


@app.get("/api/auth/me", tags=["Auth"])
def api_auth_me(request: Request) -> dict[str, Any]:
    """Validate a temporary session token passed via Authorization: Bearer <token>."""
    auth_header = request.headers.get("authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = auth_header.split(" ", 1)[1].strip()
    user = _verify_session_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return {"authenticated": True, "user": user}


@app.post("/api/auth/logout", tags=["Auth"])
def api_logout(request: Request) -> dict[str, Any]:
    """Invalidate a temporary session token."""
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            TEMP_REVOKED_TOKENS.add(token)
    return {"authenticated": False, "logged_out": True}


# --- Static Frontend Routes ---
def _serve_page(filename: str) -> FileResponse:
    page_path = FRONTEND_DIR / filename
    if not page_path.exists():
        raise HTTPException(status_code=404, detail=f"Page {filename} not found.")
    return FileResponse(page_path)


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    return _serve_page("index.html")


@app.get("/login", include_in_schema=False)
@app.get("/login.html", include_in_schema=False)
def serve_login() -> FileResponse:
    return _serve_page("login.html")


@app.get("/check", include_in_schema=False)
@app.get("/check.html", include_in_schema=False)
def serve_check() -> FileResponse:
    return _serve_page("check.html")


@app.get("/check-fact", include_in_schema=False)
@app.get("/check-fact.html", include_in_schema=False)
def serve_check_fact() -> FileResponse:
    return _serve_page("check-fact.html")


@app.get("/result", include_in_schema=False)
@app.get("/result.html", include_in_schema=False)
def serve_result() -> FileResponse:
    return _serve_page("result.html")


@app.get("/history", include_in_schema=False)
@app.get("/history.html", include_in_schema=False)
def serve_history() -> FileResponse:
    return _serve_page("history.html")


if (FRONTEND_DIR / "css").exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
if (FRONTEND_DIR / "js").exists():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
