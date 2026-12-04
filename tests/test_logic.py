from app import config
from app.ai import classify, most_similar
from app.notifications import send_email
from app.rate_limit import RateLimiter
from app.security import create_token, hash_password, read_token, verify_password
from app.workflow import can_move
from ml.train import find_near_duplicates


def test_password_hashing():
    stored = hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong", stored)


def test_token_round_trip():
    assert read_token(create_token(7)) == 7


def test_workflow():
    assert can_move("open", "in_progress")
    assert not can_move("closed", "open")


def test_rate_limit():
    limiter = RateLimiter(limit=2, window=60)
    assert limiter.allow("a", 0) and limiter.allow("a", 1)
    assert not limiter.allow("a", 2)
    assert limiter.allow("a", 61)


def test_classifier_returns_known_labels():
    category, priority = classify("I was charged twice for my plan")
    assert category == "billing"
    assert priority in {"low", "medium", "high"}


def test_similarity():
    found = most_similar("password reset email missing",
                         ["invoice amount wrong", "password reset email never arrives"])
    assert found[0][0] == 1


def test_email_console_fallback(monkeypatch, capsys):
    monkeypatch.setattr(config, "SMTP_HOST", "")
    send_email("user@example.com", "Test Subject", "Test Body")
    out = capsys.readouterr().out
    assert "[EMAIL ALERT] To: user@example.com | Subject: Test Subject | Test Body" in out


def test_find_near_duplicates():
    dups = find_near_duplicates([
        "I was charged twice for my monthly plan",
        "I was charged twice for my monthly plan today",
        "How do I change my display name",
    ], threshold=0.75)
    assert len(dups) == 1
    assert dups[0][0] == 0 and dups[0][1] == 1
