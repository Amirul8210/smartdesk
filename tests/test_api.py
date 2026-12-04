from datetime import datetime, timedelta, timezone
import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import ai, config
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Ticket, User, now
from app.routers.auth import login_limit


def setup_db():
    Base.metadata.drop_all(engine)
    login_limit.calls.clear()


def register_and_login(client, email, role="customer"):
    reg = client.post("/auth/register", json={"email": email, "password": "password123"})
    assert reg.status_code == 201
    if role != "customer":
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email))
            user.role = role
            db.commit()
    token = client.post("/auth/login", data={"username": email, "password": "password123"})
    assert token.status_code == 200
    return {"Authorization": f"Bearer {token.json()['access_token']}"}


def test_customers_only_see_their_own_tickets():
    setup_db()
    with TestClient(app) as client:
        alice = register_and_login(client, "alice@example.com")
        bob = register_and_login(client, "bob@example.com")
        made = client.post("/tickets", headers=alice, json={
            "title": "Charged twice", "description": "I was charged twice this month"})
        assert made.status_code == 201
        url = f"/tickets/{made.json()['id']}"
        assert client.get(url, headers=alice).status_code == 200
        assert client.get(url, headers=bob).status_code == 404
        assert client.get("/dashboard", headers=bob).status_code == 403


def test_auth_me_duplicate_and_rate_limit():
    setup_db()
    with TestClient(app) as client:
        headers = register_and_login(client, "user@example.com")
        me = client.get("/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == "user@example.com"
        assert me.json()["role"] == "customer"

        dup = client.post("/auth/register", json={"email": "user@example.com", "password": "password123"})
        assert dup.status_code == 409

        for _ in range(4):
            bad = client.post("/auth/login", data={"username": "user@example.com", "password": "wrongpassword"})
            assert bad.status_code == 401
        limited = client.post("/auth/login", data={"username": "user@example.com", "password": "wrongpassword"})
        assert limited.status_code == 429


def test_ticket_list_filter_and_search():
    setup_db()
    with TestClient(app) as client:
        alice = register_and_login(client, "alice@example.com")
        bob = register_and_login(client, "bob@example.com")
        agent = register_and_login(client, "agent@example.com", role="agent")

        client.post("/tickets", headers=alice, json={
            "title": "Invoice wrong", "description": "The invoice shows the wrong amount"})
        client.post("/tickets", headers=bob, json={
            "title": "App crash", "description": "The app crashes every time we open it"})

        assert len(client.get("/tickets", headers=alice).json()) == 1
        all_staff = client.get("/tickets", headers=agent).json()
        assert len(all_staff) == 2

        searched = client.get("/tickets?search=invoice", headers=agent).json()
        assert len(searched) == 1
        assert searched[0]["title"] == "Invoice wrong"


def test_workflow_comments_similar_draft_and_dashboard(monkeypatch, capsys):
    monkeypatch.setattr(ai, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SMTP_HOST", "")
    setup_db()
    with TestClient(app) as client:
        alice = register_and_login(client, "alice@example.com")
        agent = register_and_login(client, "agent@example.com", role="agent")
        agent_id = client.get("/auth/me", headers=agent).json()["id"]
        alice_id = client.get("/auth/me", headers=alice).json()["id"]

        # Create a solved ticket first for similarity matching
        solved = client.post("/tickets", headers=alice, json={
            "title": "Password reset email missing",
            "description": "Password reset email never arrives in my inbox",
        }).json()
        client.patch(f"/tickets/{solved['id']}", headers=agent, json={"status": "resolved"})
        client.post(f"/tickets/{solved['id']}/comments", headers=agent, json={
            "body": "Checked spam filter and re-sent reset link.",
        })

        # Create a new ticket and exercise workflow, comments, similar, draft, dashboard
        t = client.post("/tickets", headers=alice, json={
            "title": "No password reset email",
            "description": "Password reset email never arrives when I click forgot password",
        }).json()

        bad_assign = client.patch(f"/tickets/{t['id']}", headers=agent, json={"agent_id": alice_id})
        assert bad_assign.status_code == 400

        updated = client.patch(f"/tickets/{t['id']}", headers=agent, json={
            "status": "in_progress", "agent_id": agent_id, "priority": "high",
        })
        assert updated.status_code == 200
        assert updated.json()["status"] == "in_progress"
        assert updated.json()["agent_id"] == agent_id

        # Close via resolved -> closed, then verify closed -> open is rejected
        assert client.patch(f"/tickets/{t['id']}", headers=agent, json={"status": "resolved"}).status_code == 200
        assert client.patch(f"/tickets/{t['id']}", headers=agent, json={"status": "closed"}).status_code == 200
        assert client.patch(f"/tickets/{t['id']}", headers=agent, json={"status": "open"}).status_code == 400

        similar = client.get(f"/tickets/{t['id']}/similar", headers=agent)
        assert similar.status_code == 200
        assert similar.json()[0]["id"] == solved["id"]

        draft = client.post(f"/tickets/{t['id']}/draft-reply", headers=agent)
        assert draft.status_code == 200
        assert draft.json()["source"] == "template"
        assert "No password reset email" in draft.json()["draft"]

        dash = client.get("/dashboard", headers=agent)
        assert dash.status_code == 200
        assert dash.json()["by_status"]["closed"] == 1
        assert dash.json()["by_status"]["resolved"] == 1

        captured = capsys.readouterr().out
        assert "[EMAIL ALERT] To: alice@example.com" in captured
        assert "[EMAIL ALERT] To: agent@example.com" in captured


def test_frontend_routes():
    with TestClient(app) as client:
        index = client.get("/")
        assert index.status_code == 200
        assert "SmartDesk Support" in index.text
        assert client.get("/static/styles.css").status_code == 200
        assert client.get("/static/app.js").status_code == 200


def test_utc_datetimes_and_overdue_count(monkeypatch):
    monkeypatch.setattr(config, "SMTP_HOST", "")
    setup_db()
    with TestClient(app) as client:
        alice = register_and_login(client, "alice@example.com")
        agent = register_and_login(client, "agent@example.com", role="agent")

        created = client.post("/tickets", headers=alice, json={
            "title": "Urgent outage",
            "description": "The whole website is down and nobody can work",
        })
        assert created.status_code == 201
        t = created.json()
        assert t["created_at"].endswith("Z")
        assert t["due_at"].endswith("Z")
        created_dt = datetime.fromisoformat(t["created_at"])
        due_dt = datetime.fromisoformat(t["due_at"])
        assert created_dt.tzinfo == timezone.utc
        assert abs((due_dt - created_dt) - timedelta(hours=4)) < timedelta(seconds=5)

        comment = client.post(f"/tickets/{t['id']}/comments", headers=alice, json={"body": "Checking in"})
        assert comment.status_code == 201
        assert comment.json()["created_at"].endswith("Z")

        # Not overdue yet
        assert client.get("/dashboard", headers=agent).json()["overdue"] == 0

        # Move due_at into the past in UTC and verify overdue count increments
        with SessionLocal() as db:
            row = db.get(Ticket, t["id"])
            row.due_at = now() - timedelta(hours=1)
            db.commit()
        assert client.get("/dashboard", headers=agent).json()["overdue"] == 1
