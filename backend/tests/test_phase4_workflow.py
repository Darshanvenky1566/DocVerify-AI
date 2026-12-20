"""API integration: real handlers, authentication, parsing and isolated SQL storage."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import select

from app.ai_service import needs_review
from app.auth import hash_token
from app.documents import MAX_FILE_SIZE
from app.models import LoginSession, User
from app.review_model import ReviewDecision

PASSWORD = "Demo-test-password-only!"


def register(client, email):
    result = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert result.status_code == 201, result.text
    assert result.json()["role"] == "applicant"
    return result.json()["id"]


def login(client, email):
    result = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert result.status_code == 200, result.text
    assert result.headers["Cache-Control"] == "no-store"
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def role(client, sessions, name, role_name):
    email = f"{name}@example.com"
    user_id = register(client, email)
    with sessions.begin() as db:
        db.get(User, user_id).role = role_name
    return user_id, login(client, email)


@pytest.fixture
def actors(isolated_api):
    client, sessions = isolated_api
    applicant_id, applicant = role(client, sessions, "applicant", "applicant")
    _, other = role(client, sessions, "other", "applicant")
    reviewer_id, reviewer = role(client, sessions, "reviewer", "reviewer")
    _, admin = role(client, sessions, "admin", "admin")
    return client, sessions, applicant_id, applicant, other, reviewer_id, reviewer, admin


def draft(client, applicant):
    response = client.post("/applications", headers=applicant, json={"title": "Synthetic application"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def png_bytes():
    stream = BytesIO()
    Image.new("RGB", (40, 40), "white").save(stream, "PNG")
    return stream.getvalue()


def jpg_bytes():
    stream = BytesIO()
    Image.new("RGB", (40, 40), "white").save(stream, "JPEG")
    return stream.getvalue()


def pdf_bytes(encrypted=False):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    if encrypted:
        writer.encrypt("demo-only")
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


def upload(client, applicant, application_id, filename, content):
    return client.post(f"/applications/{application_id}/documents", headers=applicant,
                       files={"file": (filename, content, "application/octet-stream")},
                       data={"document_type": "qualification", "notes": "synthetic sample"})


def submitted(client, applicant):
    app_id = draft(client, applicant)
    data = png_bytes()
    result = upload(client, applicant, app_id, "sample.png", data)
    assert result.status_code == 201, result.text
    document_id = result.json()["id"]
    assert client.post(f"/applications/{app_id}/submit", headers=applicant).status_code == 200
    return app_id, document_id, data


def test_registration_login_and_logout(isolated_api):
    client, sessions = isolated_api
    email = "synthetic@example.com"
    user_id = register(client, email)
    assert client.post("/auth/register", json={"email": email, "password": PASSWORD}).status_code == 409
    assert client.post("/auth/register", json={"email": "invalid", "password": "short"}).status_code == 422
    invalid = client.post("/auth/login", json={"email": email, "password": "wrong"})
    absent = client.post("/auth/login", json={"email": "missing@example.com", "password": "wrong"})
    assert invalid.status_code == absent.status_code == 401
    assert invalid.json() == absent.json()
    auth = login(client, email)
    assert client.get("/auth/me", headers=auth).json()["id"] == user_id
    with sessions() as db:
        assert db.get(User, user_id).password_hash.startswith("$argon2")
        assert db.get(User, user_id).password_hash != PASSWORD
        session = db.scalar(select(LoginSession))
        assert session.token_hash == hash_token(auth["Authorization"].split()[1])
    assert client.post("/auth/logout", headers=auth).status_code == 204
    assert client.get("/auth/me", headers=auth).status_code == 401


def test_expired_session_denied(isolated_api):
    client, sessions = isolated_api
    register(client, "expiry@example.com")
    auth = login(client, "expiry@example.com")
    with sessions.begin() as db:
        db.scalar(select(LoginSession)).expires_at = datetime.now(UTC) - timedelta(minutes=1)
    assert client.get("/auth/me", headers=auth).status_code == 401


def test_role_management(actors):
    client, _, applicant_id, applicant, _, _, reviewer, admin = actors
    path = f"/auth/admin/users/{applicant_id}/role"
    assert client.patch(path, json={"role": "reviewer"}).status_code == 401
    assert client.patch(path, headers=applicant, json={"role": "admin"}).status_code == 403
    assert client.patch(path, headers=reviewer, json={"role": "admin"}).status_code == 403
    assert client.patch(path, headers=admin, json={"role": "root"}).status_code == 422
    assert client.patch(path, headers=admin, json={"role": "reviewer"}).json()["role"] == "reviewer"
    assert client.get("/auth/admin/users", headers=admin).status_code == 200
    assert client.get("/applications", headers=applicant).status_code == 403


def test_role_and_application_ownership(actors):
    client, _, _, applicant, other, _, reviewer, _ = actors
    app_id = draft(client, applicant)
    assert client.get("/applications", headers=other).json() == []
    for suffix in ("documents", "document-checklist"):
        assert client.get(f"/applications/{app_id}/{suffix}", headers=other).status_code == 404
    assert upload(client, other, app_id, "sample.png", png_bytes()).status_code == 404
    assert client.post(f"/applications/{app_id}/submit", headers=other).status_code == 404
    assert client.get("/reviews/queue", headers=applicant).status_code == 403
    assert client.get(f"/reviews/{app_id}/documents", headers=reviewer).status_code == 404


@pytest.mark.parametrize("filename, factory", [("sample.pdf", pdf_bytes), ("sample.png", png_bytes), ("sample.jpg", jpg_bytes)])
def test_valid_upload_and_checklist(actors, filename, factory):
    client, _, _, applicant, _, _, _, _ = actors
    app_id = draft(client, applicant)
    path = f"/applications/{app_id}"
    assert not client.get(path + "/document-checklist", headers=applicant).json()["ready_to_submit"]
    assert client.post(path + "/submit", headers=applicant).status_code == 409
    response = upload(client, applicant, app_id, filename, factory())
    assert response.status_code == 201, response.text
    assert response.json()["notes"] == "synthetic sample"
    assert response.json()["document_type"] == "qualification"
    assert client.get(path + "/document-checklist", headers=applicant).json()["ready_to_submit"]
    assert client.get(path + "/documents", headers=applicant).json()[0]["id"] == response.json()["id"]


@pytest.mark.parametrize("filename, factory, expected", [
    ("sample.exe", png_bytes, 415), ("sample.pdf", png_bytes, 415),
    ("empty.png", bytes, 422), ("corrupt.pdf", lambda: b"%PDF-1.7\nnot a PDF", 422),
    ("protected.pdf", lambda: pdf_bytes(encrypted=True), 422),
    ("huge.pdf", lambda: b"x" * (MAX_FILE_SIZE + 1), 413),
    ("corrupt.png", lambda: b"\x89PNG\r\n\x1a\ninvalid image", 422),
])
def test_invalid_upload_rejected_without_storage(actors, filename, factory, expected):
    client, _, _, applicant, _, _, _, _ = actors
    app_id = draft(client, applicant)
    response = upload(client, applicant, app_id, filename, factory())
    assert response.status_code == expected, response.text
    assert client.get(f"/applications/{app_id}/documents", headers=applicant).json() == []


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_human_decision_workflow(actors, decision):
    client, sessions, _, applicant, _, reviewer_id, reviewer, _ = actors
    app_id, doc_id, data = submitted(client, applicant)
    path = f"/reviews/{app_id}"
    assert client.get("/reviews/queue", headers=reviewer).json()[0]["id"] == app_id
    assert client.get(path + "/documents", headers=reviewer).json()[0]["id"] == doc_id
    download = client.get(path + f"/documents/{doc_id}/download", headers=reviewer)
    assert download.status_code == 200 and download.content == data
    assert "attachment" in download.headers["Content-Disposition"]
    assert upload(client, applicant, app_id, "late.png", data).status_code == 409
    assert client.post(f"/applications/{app_id}/submit", headers=applicant).status_code == 409
    assert client.post(path + "/decision", headers=applicant, json={"decision": decision, "reason": "demo"}).status_code == 403
    assert client.post(path + "/decision", headers=reviewer, json={"decision": decision, "reason": " "}).status_code == 422
    result = client.post(path + "/decision", headers=reviewer, json={"decision": decision, "reason": "Manual evaluation"})
    assert result.status_code == 200 and result.json()["status"] == decision
    assert client.get("/reviews/queue", headers=reviewer).json() == []
    assert client.get("/applications", headers=applicant).json()[0]["status"] == decision
    assert client.post(path + "/decision", headers=reviewer, json={"decision": decision, "reason": "again"}).status_code == 409
    with sessions() as db:
        record = db.scalar(select(ReviewDecision))
        assert record.reviewer_id == reviewer_id and record.reason == "Manual evaluation"
        assert record.decided_at is not None


def test_ai_advisory_access_and_fallback(actors):
    client, _, _, applicant, _, _, reviewer, _ = actors
    app_id, doc_id, _ = submitted(client, applicant)
    path = f"/reviews/{app_id}/documents/{doc_id}/ai-review"
    assert client.post(path).status_code == 401
    assert client.post(path, headers=applicant).status_code == 403
    assert client.post(f"/reviews/{app_id}/documents/{doc_id + 100}/ai-review", headers=reviewer).status_code == 404
    with patch("app.reviews.extract_text", return_value="Synthetic degree"), patch(
        "app.reviews.index_knowledge", side_effect=OSError("service unavailable")
    ):
        response = client.post(path, headers=reviewer)
    assert response.status_code == 200 and response.json()["status"] == "Needs Review"
    assert response.json()["confidence"] is None
    with patch("app.reviews.extract_text", return_value="Synthetic degree"), patch(
        "app.reviews.index_knowledge"
    ), patch("app.reviews.review_document", return_value=needs_review("Controlled demo")):
        response = client.post(path, headers=reviewer)
    assert response.status_code == 200
    assert client.get("/applications", headers=applicant).json()[0]["status"] == "submitted"
