import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import linkedin
from app.main import app

client = TestClient(app, follow_redirects=False)


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "demo")
    monkeypatch.setenv("LINKEDIN_CLIENT_ID", "id")
    monkeypatch.setenv("LINKEDIN_CLIENT_SECRET", "secret")
    monkeypatch.setattr(linkedin, "TOKEN_FILE", tmp_path / "d" / "t.json")


@pytest.fixture
def signed_in():
    linkedin.TOKEN_FILE.parent.mkdir()
    linkedin.TOKEN_FILE.write_text(json.dumps(
        {"token": "t", "expires_at": time.time() + 999, "sub": "abc", "name": "Sam"}))


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake(method, url, **kw):
        calls.append((url, kw))
        return httpx.Response(201, headers={"x-restli-id": "urn:li:share:1"}, json={})
    monkeypatch.setattr(httpx, "request", fake)
    return calls


def draft():
    return client.post("/api/write", json={"topic": "Finishing things"}).json()


def test_escape_keeps_hashtags():
    assert linkedin.escape("Hi (you) @me a_b #Tag C# # x") == r"Hi \(you\) \@me a\_b #Tag C\# \# x"


def test_writing_never_publishes(signed_in, sent):
    draft()
    assert sent == []


def test_publish_sends_the_edited_text_once(signed_in, sent):
    d = draft()
    body = {"draft_id": d["draft_id"], "text": "My edit"}
    assert client.post("/api/publish", json=body).json()["url"].endswith("urn:li:share:1/")
    assert client.post("/api/publish", json=body).status_code == 409
    assert len(sent) == 1 and sent[0][1]["json"]["commentary"] == "My edit"
    assert sent[0][1]["json"]["author"] == "urn:li:person:abc"


def test_unknown_draft_is_refused(signed_in, sent):
    assert client.post("/api/publish", json={"draft_id": "x", "text": "Hi"}).status_code == 409
    assert sent == []


def test_publish_without_account_keeps_the_draft(sent):
    d = draft()
    r = client.post("/api/publish", json={"draft_id": d["draft_id"], "text": "Hi"})
    assert r.status_code == 502 and "Connect" in r.json()["detail"] and sent == []


def test_expired_token_means_signed_out():
    linkedin.TOKEN_FILE.parent.mkdir()
    linkedin.TOKEN_FILE.write_text(json.dumps({"token": "t", "expires_at": 1, "sub": "a", "name": ""}))
    assert linkedin.account() is None


def test_login_state_is_checked():
    assert client.get("/auth/login").headers["location"].startswith("https://www.linkedin.com/oauth")
    assert client.get("/auth/callback?code=c&state=forged").status_code == 502


def test_over_long_post_is_refused(signed_in, sent):
    assert client.post("/api/publish", json={"draft_id": draft()["draft_id"], "text": "👀" * 1501}).status_code == 422


def test_recheck_after_editing():
    r = client.post("/api/check", json={"text": "Only 5 words", "topic": "x"})
    assert len(r.json()["issues"]) == 2
