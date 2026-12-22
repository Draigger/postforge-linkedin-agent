import secrets
import threading
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import linkedin, writer
from .llm import LLMError, from_env

load_dotenv()
app = FastAPI(title="PostForge")
# This app has no login, so it answers only to this computer.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
STATIC = Path(__file__).parent.parent / "static"

# Publishing needs an id from a draft made here, and each id works once.
_drafts: set[str] = set()
_lock = threading.Lock()


class Idea(BaseModel):
    topic: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    cta: bool = False
    proof: str = Field("", max_length=4000)


class Approved(BaseModel):
    draft_id: str
    text: str = Field(min_length=1, max_length=6000, pattern=r"\S")


class Edited(BaseModel):
    text: str = Field(max_length=6000)
    topic: str = Field("", max_length=4000)
    cta: bool = False
    proof: str = Field("", max_length=4000)


@app.exception_handler(LLMError)
@app.exception_handler(linkedin.LinkedInError)
def friendly_error(_: Request, exc: Exception):
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    llm, who = from_env(), linkedin.account()
    return {"mode": llm.provider if llm else "demo", "model": llm.model if llm else "",
            "linkedin_ready": linkedin.configured(), "account": who["name"] if who else None}


@app.post("/api/write")
def write(idea: Idea):
    result = writer.write_post(from_env(), idea.topic.strip(), idea.cta, idea.proof.strip())
    draft_id = secrets.token_urlsafe(16)
    _drafts.add(draft_id)
    return {**result, "draft_id": draft_id}


@app.post("/api/check")
def recheck(e: Edited):
    return {"issues": writer.check(e.text, e.cta, f"{e.topic}\n{e.proof}")}


@app.post("/api/publish")
def publish(a: Approved):
    if writer.linkedin_length(a.text) > writer.MAX_CHARS:
        return JSONResponse({"detail": "The post is over LinkedIn's 3000 character limit."}, status_code=422)
    if linkedin.account() is None:
        raise linkedin.LinkedInError("Connect your LinkedIn account first.")
    with _lock:
        if a.draft_id not in _drafts:
            return JSONResponse({"detail": "This draft was already sent to LinkedIn. Write a new one to post again."},
                                status_code=409)
        _drafts.discard(a.draft_id)
    return {"url": linkedin.publish(a.text)}


@app.get("/auth/login")
def login():
    return RedirectResponse(linkedin.login_url())


@app.get("/auth/callback")
def callback(code: str = "", state: str = "", error: str = ""):
    if error or not code:
        return HTMLResponse('<p>LinkedIn was not connected. <a href="/">Back to PostForge</a></p>', status_code=400)
    linkedin.finish_login(code, state)
    return RedirectResponse("/")
