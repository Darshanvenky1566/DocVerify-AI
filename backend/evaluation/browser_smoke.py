"""Optional real-browser regression: pip install playwright; playwright install chromium.

Uses the real frontend and API on loopback with isolated SQLite, synthetic data,
and an injected AI service outage. Never connects to the production database.
"""

import argparse
import os
import socket
import threading
import time
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("POSTGRES_PASSWORD", "isolated-test-only")
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "Demo-test-password-only!"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "local-data/browser-evidence")
    parser.add_argument("--chromium", default=None, help="Optional installed Chromium executable")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)

    def get_test_db():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    client = TestClient(app)
    local = FastAPI()
    local.mount("/api", app)
    local.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(local, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    try:
        for email, role in [("applicant@example.com", "applicant"), ("reviewer@example.com", "reviewer")]:
            response = client.post("/auth/register", json={"email": email, "password": PASSWORD})
            assert response.status_code == 201
            with sessions.begin() as db:
                db.get(User, response.json()["id"]).role = role
        token = client.post("/auth/login", json={"email": "applicant@example.com", "password": PASSWORD}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        application = client.post("/applications", headers=headers, json={"title": "Synthetic qualification test"})
        assert application.status_code == 201
        app_id = application.json()["id"]
        image = Image.new("RGB", (700, 180), "white")
        draw = ImageDraw.Draw(image)
        draw.text((20, 20), "SYNTHETIC DEGREE CERTIFICATE\nAlex Demo\nExample University A\nBachelor of Computing\n2026-06-15", fill="black")
        buffer = BytesIO()
        image.save(buffer, "PNG")
        binary = buffer.getvalue()
        response = client.post(f"/applications/{app_id}/documents", headers=headers,
                               files={"file": ("synthetic-degree.png", binary, "image/png")},
                               data={"document_type": "qualification"})
        assert response.status_code == 201
        response = client.post(f"/applications/{app_id}/submit", headers=headers)
        assert response.json()["status"] == "submitted"
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        with patch("app.reviews.extract_text", return_value="Synthetic degree certificate"), patch(
            "app.reviews.index_knowledge", side_effect=OSError("Injected service outage")
        ), sync_playwright() as browser:
            launch = {"executable_path": args.chromium} if args.chromium else {}
            chromium = browser.chromium.launch(headless=True, **launch)
            page = chromium.new_page(viewport={"width": 1100, "height": 680}, device_scale_factor=1.5)
            page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_label("Email").fill("reviewer@example.com")
            page.get_by_label("Password").fill(PASSWORD)
            page.get_by_role("button", name="Sign in", exact=True).click()
            page.get_by_text("Synthetic qualification test", exact=False).wait_for()
            page.get_by_text("You, the human reviewer, make the final decision.", exact=True).wait_for()
            page.get_by_role("heading", name="Your final decision").wait_for()
            print("PASS: explicit human decision ownership, visible review instructions and reason guidance")
            page.get_by_role("button", name="Show documents").click()
            page.get_by_role("button", name="Run AI review").wait_for()
            with page.expect_download() as downloaded:
                page.get_by_role("button", name="Download synthetic-degree.png").click()
            assert downloaded.value.path().read_bytes() == binary
            page.screenshot(path=args.output / "01-review-queue.png")
            print("PASS: reviewer sign-in, submitted queue, document list and byte-identical download")
            page.get_by_role("button", name="Run AI review").click()
            page.get_by_text("AI recommendation: Needs Review", exact=False).wait_for()
            page.get_by_text("Advisory only; reviewer makes the final decision.", exact=False).wait_for()
            page.screenshot(path=args.output / "02-ai-fallback.png")
            print("PASS: injected service outage appears as advisory Needs Review")
            page.get_by_label("Decision").select_option("approved")
            page.get_by_label("Reason").fill("Synthetic manual review passed")
            page.get_by_role("button", name="Save decision").click()
            page.get_by_text(f"Application #{app_id} approved.").wait_for()
            page.screenshot(path=args.output / "03-human-decision.png")
            assert client.get("/applications", headers=headers).json()[0]["status"] == "approved"
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="Reviewer sign-in").wait_for()
            print("PASS: manual decision persisted, item removed, reviewer signed out")
            chromium.close()
    finally:
        server.should_exit = True
        if thread.is_alive():
            thread.join(timeout=5)
        sock.close()
        client.close()
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


if __name__ == "__main__":
    main()
