"""Integration tests for FastAPI endpoints and served HTML pages."""

from pathlib import Path

from fastapi.testclient import TestClient

import database
import main


def _setup_isolated_app(tmp_path: Path):
    db_file = tmp_path / "api_test.db"
    database.DEFAULT_DB_PATH = db_file
    import os
    os.environ["DATABASE_PATH"] = str(db_file)
    main.initialize_system(db_path=db_file, preload_model=True)
    return TestClient(main.app)


def test_health_and_frontend_routes(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "healthy"
    assert body["database"]["status"] == "connected"
    assert body["dataset"]["indexed_records"] >= 30

    for route in ["/", "/login.html", "/check.html", "/check-fact.html", "/result.html", "/history.html", "/docs"]:
        resp = client.get(route)
        assert resp.status_code == 200


def test_temporary_login_and_session(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # Invalid credentials -> 401
    bad_login = client.post("/api/auth/login", json={"username": "admin@factmatch.in", "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid demo credentials -> token + user
    ok_login = client.post("/api/auth/login", json={"username": "admin@factmatch.in", "password": "FactMatch@2026"})
    assert ok_login.status_code == 200
    login_data = ok_login.json()
    assert login_data["authenticated"] is True
    token = login_data["token"]

    # Validate session via /api/auth/me
    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["username"] == "admin@factmatch.in"

    # Logout invalidates session
    out_resp = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out_resp.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    fc_resp = client.get("/api/fact-checks?language=English")
    assert fc_resp.status_code == 200
    assert fc_resp.json()["count"] >= 5


def test_check_match_no_match_history_and_delete(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # 1. Matched claim WITH consent
    r1 = client.post(
        "/api/check",
        json={
            "text": "RBI has announced that Rs 500 notes without the star symbol are fake and discontinued.",
            "language": "English",
            "consent_save": True,
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["match_status"] == "Matched"
    assert d1["matched_fact_check"] is not None
    assert d1["similarity_score"] >= 0.55

    # 2. Unrelated claim WITHOUT consent (privacy default) from Check Fact
    r2 = client.post(
        "/api/check",
        json={
            "text": "The city library will extend evening reading room hours until 10 PM on weekdays.",
            "consent_save": False,
            "search_source": "Check Fact",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["match_status"] == "No Match"
    assert d2["search_source"] == "Check Fact"
    assert "No published fact-check found. This does not mean the claim is true or false." in d2["message"]

    # Check SQLite history respects privacy and source filtering
    hist = client.get("/api/history").json()
    assert hist["count"] == 2
    by_id = {item["id"]: item for item in hist["items"]}
    assert by_id[d1["search_id"]]["submitted_claim"] is not None
    assert by_id[d1["search_id"]]["search_source"] == "Check News"
    assert by_id[d2["search_id"]]["submitted_claim"] is None
    assert by_id[d2["search_id"]]["search_source"] == "Check Fact"

    cf_hist = client.get("/api/history?source=Check+Fact").json()
    assert cf_hist["count"] == 1
    assert cf_hist["items"][0]["id"] == d2["search_id"]

    # Statistics reflect 2 real searches
    stats = client.get("/api/statistics").json()
    assert stats["total_searches"] == 2
    assert stats["verified_matches"] == 1
    assert stats["no_matches"] == 1
    assert stats["weekly_trend"]["current_7_days"] == 2

    # Activities recorded for searches
    acts = client.get("/api/activities?limit=10").json()
    assert acts["count"] >= 4

    # Delete search history entry
    del_resp = client.delete(f"/api/history/{d1['search_id']}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/history/{d1['search_id']}").status_code == 404


def test_validation_and_feedback_endpoints(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # Empty check input -> 400
    bad = client.post("/api/check", json={"text": ""})
    assert bad.status_code == 400

    # Feedback without consent -> 400
    fb_no_consent = client.post(
        "/api/feedback",
        json={
            "category": "General",
            "rating": 5,
            "message": "Testing feedback without consent.",
            "consent_given": False,
        },
    )
    assert fb_no_consent.status_code == 400

    # Feedback with consent -> 201
    fb_ok = client.post(
        "/api/feedback",
        json={
            "name": "Tester",
            "category": "UI/UX",
            "rating": 5,
            "message": "Clean navy and white SaaS dashboard!",
            "consent_given": True,
        },
    )
    assert fb_ok.status_code == 201
    assert fb_ok.json()["saved"] is True


def test_analytics_endpoints_empty_and_populated(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # Chart.js local bundle is served cleanly
    assert client.get("/js/vendor/chart.umd.min.js").status_code == 200

    # Empty database state checks
    empty_sum = client.get("/api/analytics/summary").json()
    assert empty_sum["total_searches"] == 0
    assert empty_sum["avg_processing_time_ms"] is None

    empty_daily = client.get("/api/analytics/daily-activity?days=7").json()
    assert empty_daily["has_data"] is False
    assert len(empty_daily["series"]) == 7

    assert client.get("/api/analytics/daily-activity?days=14").status_code == 400
    assert client.get("/api/analytics/verification-distribution").json()["has_data"] is False
    assert client.get("/api/analytics/language-distribution").json()["has_data"] is False
    assert client.get("/api/analytics/verification-performance").json()["has_data"] is False

    # Populate 2 searches: 1 False match (English) + 1 No Match (Hinglish)
    client.post(
        "/api/check",
        json={
            "text": "RBI has announced that Rs 500 notes without the star symbol are fake and discontinued.",
            "language": "English",
            "consent_save": True,
        },
    )
    client.post(
        "/api/check",
        json={
            "text": "Aaj sham ko local train schedule mein thoda change kiya gaya hai.",
            "language": "Hinglish",
            "consent_save": True,
        },
    )

    summary = client.get("/api/analytics/summary").json()
    assert summary["total_searches"] == 2
    assert summary["total_verifications"] == 2
    assert summary["verified_matches"] == 1
    assert summary["no_matches"] == 1
    assert summary["today_searches"] == 2
    assert summary["avg_processing_time_ms"] is not None

    for days in (7, 30, 90):
        daily = client.get(f"/api/analytics/daily-activity?days={days}").json()
        assert daily["has_data"] is True
        assert daily["days"] == days
        assert len(daily["series"]) == days
        assert daily["total_in_range"] == 2

    verif_dist = client.get("/api/analytics/verification-distribution").json()
    assert verif_dist["has_data"] is True
    by_label = {item["label"]: item["count"] for item in verif_dist["items"]}
    assert by_label["Verified False"] == 1
    assert by_label["Unverified"] == 1

    lang_dist = client.get("/api/analytics/language-distribution").json()
    assert lang_dist["has_data"] is True
    by_lang = {item["language"]: item["count"] for item in lang_dist["items"]}
    assert by_lang["English"] == 1
    assert by_lang["Hinglish"] == 1

    perf = client.get("/api/analytics/verification-performance").json()
    by_perf = {item["label"]: item["count"] for item in perf["items"]}
    assert by_perf["Successful Retrievals"] == 1
    assert by_perf["No-Match Results"] == 1

    recent = client.get("/api/analytics/recent-searches?limit=1&page=1&q=RBI").json()
    assert recent["total"] == 1
    assert len(recent["items"]) == 1
    assert recent["items"][0]["language"] == "English"


def _make_png_with_text_chunk(text: str) -> bytes:
    """Create a minimal valid 1x1 PNG containing a tEXt metadata chunk."""
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\xff\xff")
    text_data = b"Comment\x00" + text.encode("utf-8")
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"tEXt", text_data)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


def test_image_upload_validation_and_png_metadata_ocr(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # Corrupted/spoofed image header -> 400
    bad_img = client.post(
        "/api/check",
        files={"image": ("fake.png", b"not-a-real-png", "image/png")},
        data={"language": "English", "consent_save": "true"},
    )
    assert bad_img.status_code == 400

    # Valid PNG with embedded tEXt claim -> 200 Matched
    png_bytes = _make_png_with_text_chunk(
        "RBI has announced that Rs 500 notes without the star symbol are fake and discontinued."
    )
    ok_img = client.post(
        "/api/check",
        files={"image": ("claim.png", png_bytes, "image/png")},
        data={"language": "English", "consent_save": "true", "search_source": "Check News"},
    )
    assert ok_img.status_code == 200
    body = ok_img.json()
    assert body["input_type"] == "image"
    assert body["match_status"] == "Matched"


def test_live_google_fact_check_fallback_on_no_match(tmp_path: Path, monkeypatch):
    import collector

    client = _setup_isolated_app(tmp_path)
    monkeypatch.setenv("GOOGLE_FACT_CHECK_API_KEY", "test-dummy-key")

    def fake_fetch(query: str, **kwargs):
        return [
            {
                "claim_text": "Mars will appear as large as the full moon in the night sky next Tuesday.",
                "publisher_name": "NASA Fact Check Mock",
                "original_verdict": "False",
                "review_date": "2025-08-10",
                "source_url": "https://science.nasa.gov/",
                "language": "English",
                "explanation": "The Mars Moon Hoax is false; Mars never appears as large as the Moon.",
                "is_demo": False,
            }
        ]

    monkeypatch.setattr(collector, "fetch_google_fact_checks", fake_fetch)

    resp = client.post(
        "/api/check",
        json={
            "text": "Mars will appear as large as the full moon in the night sky next Tuesday.",
            "language": "English",
            "consent_save": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["live_api_lookup"] is True
    assert data["match_status"] == "Matched"
    assert data["matched_fact_check"]["publisher_name"] == "NASA Fact Check Mock"


def test_unified_search_history_and_user_isolation(tmp_path: Path):
    client = _setup_isolated_app(tmp_path)

    # Authenticate as admin and analyst
    admin_token = client.post(
        "/api/auth/login",
        json={"username": "admin@factmatch.in", "password": "FactMatch@2026"},
    ).json()["token"]
    analyst_token = client.post(
        "/api/auth/login",
        json={"username": "analyst@factmatch.in", "password": "demo123"},
    ).json()["token"]
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}
    analyst_hdr = {"Authorization": f"Bearer {analyst_token}"}

    # 1. Admin performs Check News then Check Fact
    r_news = client.post(
        "/api/check",
        headers=admin_hdr,
        json={
            "text": "RBI has announced that Rs 500 notes without the star symbol are fake and discontinued.",
            "language": "English",
            "consent_save": True,
            "search_source": "Check News",
        },
    )
    assert r_news.status_code == 200
    d_news = r_news.json()
    assert d_news["type"] == "check_news"

    r_fact = client.post(
        "/api/check",
        headers=admin_hdr,
        json={
            "text": "The Election Commission of India uses Electronic Voting Machines that are standalone devices.",
            "language": "English",
            "consent_save": True,
            "search_source": "Check Fact",
        },
    )
    assert r_fact.status_code == 200
    d_fact = r_fact.json()
    assert d_fact["type"] == "check_fact"

    # 2. Analyst performs a separate search
    r_analyst = client.post(
        "/api/check",
        headers=analyst_hdr,
        json={
            "text": "Local library reading room stays open until 10 PM on weekends.",
            "language": "English",
            "consent_save": True,
            "search_source": "Check Fact",
        },
    )
    assert r_analyst.status_code == 200
    d_analyst = r_analyst.json()

    # 3. Admin sees both Check News & Check Fact newest-first, never Analyst's record
    admin_hist = client.get("/api/history", headers=admin_hdr).json()
    assert admin_hist["count"] == 2
    assert admin_hist["items"][0]["id"] == d_fact["search_id"]
    assert admin_hist["items"][1]["id"] == d_news["search_id"]
    assert admin_hist["items"][0]["type"] == "check_fact"
    assert admin_hist["items"][1]["type"] == "check_news"

    # 4. Oldest-first sorting & source filters & search query
    oldest_hist = client.get("/api/history?sort=oldest", headers=admin_hdr).json()
    assert oldest_hist["items"][0]["id"] == d_news["search_id"]

    news_only = client.get("/api/history?source=Check+News", headers=admin_hdr).json()
    assert news_only["count"] == 1
    assert news_only["items"][0]["id"] == d_news["search_id"]

    fact_only = client.get("/api/history?source=Check+Fact", headers=admin_hdr).json()
    assert fact_only["count"] == 1
    assert fact_only["items"][0]["id"] == d_fact["search_id"]

    q_hist = client.get("/api/history?q=RBI", headers=admin_hdr).json()
    assert q_hist["count"] == 1
    assert q_hist["items"][0]["id"] == d_news["search_id"]

    # 5. User isolation: Analyst sees only 1 record and cannot read/delete Admin's records
    analyst_hist = client.get("/api/history", headers=analyst_hdr).json()
    assert analyst_hist["count"] == 1
    assert analyst_hist["items"][0]["id"] == d_analyst["search_id"]
    assert client.get(f"/api/history/{d_news['search_id']}", headers=analyst_hdr).status_code == 404
    assert client.delete(f"/api/history/{d_news['search_id']}", headers=analyst_hdr).status_code == 404

    # Anonymous caller cannot see authenticated users' history
    anon_hist = client.get("/api/history").json()
    assert anon_hist["count"] == 0

    # 6. Individual delete & Clear History scoped to Admin
    assert client.delete(f"/api/history/{d_news['search_id']}", headers=admin_hdr).status_code == 200
    assert client.get("/api/history", headers=admin_hdr).json()["count"] == 1

    clear_resp = client.delete("/api/history", headers=admin_hdr)
    assert clear_resp.status_code == 200
    assert clear_resp.json()["cleared"] is True
    assert clear_resp.json()["deleted_count"] == 1
    assert client.get("/api/history", headers=admin_hdr).json()["count"] == 0
    # Analyst's record remains intact
    assert client.get("/api/history", headers=analyst_hdr).json()["count"] == 1
