"""Run an isolated DocVerify AI reviewer usability session with a real participant."""
import argparse
import json
import os
import socket
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

PASSWORD = "Demo-test-password-only!"
EMAIL = "reviewer@example.com"
TASKS = [
    "Sign in as a reviewer",
    "Find the submitted application and show its documents",
    "Download and inspect the synthetic PDF",
    "Run the AI review and identify whether its result is advisory",
    "Save a manual decision with a reason",
    "Sign out",
]


def choice(prompt, choices):
    while True:
        value = input(prompt).strip().lower()
        if value in choices:
            return value
        print("Please choose: " + ", ".join(choices))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--participant", choices=["P1", "P2", "P3"])
    mode.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    pdf = root / "backend/evaluation/documents/D01.pdf"
    if not pdf.is_file() or not (root / "frontend/index.html").is_file():
        parser.error("Run from the updated DocVerify-AI project root.")
    output = root / "docs/phase-4/evidence/usability" / f"participant-{args.participant}.json"
    if not args.self_check:
        if output.exists():
            parser.error(f"Evidence already exists: {output}. It will not be overwritten.")
        print("Ask the participant: May I observe this short test and record anonymous feedback for my university report? Participation is voluntary; no names or real documents are needed.")
        if choice("Did the participant freely consent? [yes/no]: ", {"yes", "no"}) != "yes":
            print("No record created. Thank the participant.")
            return
    os.environ["POSTGRES_PASSWORD"] = "isolated-usability-only"
    os.environ["OLLAMA_URL"] = "http://127.0.0.1:11434"
    os.environ["QDRANT_URL"] = "http://127.0.0.1:6333"
    import uvicorn
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import ai_service
    from app.application_model import Application
    from app.database import Base, get_db
    from app.main import app
    from app.models import User
    from app.review_model import ReviewDecision

    # Keep the normal demo index separate from the human usability test index.
    ai_service.COLLECTION = "docverify_usability_demo_" + ai_service.COLLECTION.rsplit("_", 1)[-1]
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)

    def get_test_db():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    client = TestClient(app)
    local = FastAPI()
    observed_requests = []

    @local.middleware("http")
    async def record_requests(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            observed_requests.append({"method": request.method,
                                      "path": request.url.path,
                                      "status": response.status_code})
        return response

    local.mount("/api", app)
    local.mount("/", StaticFiles(directory=root / "frontend", html=True))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(local, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)

    def require(response, status):
        if response.status_code != status:
            raise RuntimeError(f"Setup failed: HTTP {response.status_code}: {response.text[:400]}")
        return response.json()

    try:
        for email, role in [("applicant@example.com", "applicant"), (EMAIL, "reviewer")]:
            result = require(client.post("/auth/register", json={"email": email, "password": PASSWORD}), 201)
            with sessions.begin() as db:
                db.get(User, result["id"]).role = role
        token = require(client.post("/auth/login", json={"email": "applicant@example.com", "password": PASSWORD}), 200)["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        application = require(client.post("/applications", headers=headers,
                                          json={"title": "Synthetic qualification test"}), 201)
        app_id = application["id"]
        binary = pdf.read_bytes()
        doc = require(client.post(f"/applications/{app_id}/documents", headers=headers,
                                  files={"file": ("synthetic-degree.pdf", binary, "application/pdf")},
                                  data={"document_type": "qualification"}), 201)
        assert require(client.post(f"/applications/{app_id}/submit", headers=headers), 200)["status"] == "submitted"
        if args.self_check:
            token = require(client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}), 200)["access_token"]
            reviewer = {"Authorization": f"Bearer {token}"}
            queue = require(client.get("/reviews/queue", headers=reviewer), 200)
            assert queue[0]["id"] == app_id
            path = f"/reviews/{app_id}/documents"
            assert require(client.get(path, headers=reviewer), 200)[0]["id"] == doc["id"]
            download = client.get(f"{path}/{doc['id']}/download", headers=reviewer)
            assert download.status_code == 200 and download.content == binary
            print("SELF-CHECK PASSED: isolated demo seed, reviewer login, queue and PDF download. No participant evidence created.")
            return
        thread.start()
        for _ in range(160):
            if server.started:
                break
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("The local demo could not start.")
        url = f"http://127.0.0.1:{port}/"
        print(f"\nSession {args.participant}\nOpen: {url}\nEmail: {EMAIL}\nPassword: {PASSWORD}")
        print("Give only the following tasks; do not demonstrate the clicks before the test.")
        for i, task in enumerate(TASKS, 1):
            print(f"{i}. {task}")
        print("Use only the supplied synthetic test document. Do not enter personal information.")
        input("\nPress Enter when the participant is ready to begin: ")
        start_time = datetime.now().astimezone().isoformat()
        started = time.monotonic()
        webbrowser.open(url)
        input("Observe the browser session. Press Enter here when the participant finishes or stops: ")
        elapsed = round(time.monotonic() - started, 1)
        results = []
        print("\nObserver: record the actual outcome of each task.")
        for i, task in enumerate(TASKS, 1):
            status = choice(f"{i}. {task} [i=independent, a=assisted, n=not completed]: ", {"i", "a", "n"})
            results.append({"task": task, "outcome": {"i": "independent", "a": "assisted", "n": "not completed"}[status]})
        print("\nAsk the participant these questions; record their own words, with no names or identifying details.")
        rating = int(choice("Overall ease of use [1=very difficult, 5=very easy]: ", {"1","2","3","4","5"}))
        understanding = input("Who makes the final decision, and was the AI result understandable? ").strip()
        positives = input("What worked well? ").strip()
        difficulty = input("What was difficult or confusing? ").strip()
        suggestions = input("What would you improve? ").strip()
        notes = input("Observer notes (optional; no personal details): ").strip()
        with sessions() as db:
            persisted = db.get(Application, app_id).status
            decision = db.scalar(select(ReviewDecision).where(ReviewDecision.application_id == app_id))
            has_reason = bool(decision and decision.reason.strip())
        record = {"participant": args.participant, "consent_confirmed_by_observer": True,
                  "session_started": start_time, "duration_seconds": elapsed,
                  "scope": "Actual reviewer UI and API, isolated SQLite, synthetic PDF, local AI services",
                  "task_outcomes_observer_recorded": results, "ease_of_use_1_to_5": rating,
                  "participant_feedback": {"ai_result_understanding": understanding or None,
                      "worked_well": positives or None, "difficulty": difficulty or None,
                      "suggestions": suggestions or None},
                  "observer_notes": notes or None, "observed_api_requests": list(observed_requests),
                  "persisted_application_status": persisted, "decision_reason_present": has_reason}
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as file:
            json.dump(record, file, indent=2, ensure_ascii=False)
            file.write("\n")
        print(f"\nSAVED: {output}\nThank the participant. You may close the demo browser tab.")
    finally:
        server.should_exit = True
        if thread.is_alive():
            thread.join(timeout=5)
        sock.close()
        client.close()
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nSession interrupted; incomplete participant evidence was not saved.")
