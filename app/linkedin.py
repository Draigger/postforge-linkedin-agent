"""LinkedIn sign-in and publishing through the official API."""
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx

TOKEN_FILE = Path(__file__).parent.parent / ".data" / "linkedin.json"
_states: dict[str, float] = {}


class LinkedInError(Exception):
    pass


def configured() -> bool:
    return bool(os.getenv("LINKEDIN_CLIENT_ID") and os.getenv("LINKEDIN_CLIENT_SECRET"))


def _redirect() -> str:
    return os.getenv("LINKEDIN_REDIRECT_URI") or "http://localhost:8102/auth/callback"


def account() -> dict | None:
    try:
        data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        return data if data["expires_at"] > time.time() + 60 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def login_url() -> str:
    if not configured():
        raise LinkedInError("Add LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET to .env first.")
    state = secrets.token_urlsafe(24)
    _states[state] = time.time()
    return "https://www.linkedin.com/oauth/v2/authorization?" + urlencode({
        "response_type": "code", "client_id": os.environ["LINKEDIN_CLIENT_ID"],
        "redirect_uri": _redirect(), "state": state, "scope": "openid profile w_member_social"})


def _request(method: str, url: str, **kwargs) -> httpx.Response:
    try:
        r = httpx.request(method, url, timeout=30, **kwargs)
    except httpx.HTTPError as e:
        raise LinkedInError("Could not confirm a response from LinkedIn. Check your profile before trying again.") from e
    if r.status_code == 401:
        raise LinkedInError("LinkedIn sign-in has expired. Connect again.")
    if r.status_code == 426:
        raise LinkedInError("LinkedIn retired this API version. Update LINKEDIN_VERSION in .env.")
    if r.status_code >= 400:
        raise LinkedInError(f"LinkedIn refused the request ({r.status_code}): {r.text[:200]}")
    return r


def finish_login(code: str, state: str) -> None:
    started = _states.pop(state, None)
    if started is None or time.time() - started > 600:
        raise LinkedInError("That sign-in link is no longer valid. Connect again.")
    token = _request("POST", "https://www.linkedin.com/oauth/v2/accessToken", data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": _redirect(),
        "client_id": os.environ["LINKEDIN_CLIENT_ID"],
        "client_secret": os.environ["LINKEDIN_CLIENT_SECRET"]}).json()
    me = _request("GET", "https://api.linkedin.com/v2/userinfo",
                  headers={"Authorization": f"Bearer {token['access_token']}"}).json()
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(json.dumps({
        "token": token["access_token"], "expires_at": time.time() + token["expires_in"],
        "sub": me["sub"], "name": me.get("name", "")}), encoding="utf-8")


def escape(text: str) -> str:
    """Escape LinkedIn's reserved characters but keep #hashtags working.

    Without this, a post containing "(" can be rejected or cut short.
    """
    text = re.sub(r"([\\|{}@\[\]()<>*_~])", r"\\\1", text)
    return re.sub(r"#(?!\w)|(?<=\w)#", r"\\#", text)


def publish(text: str) -> str:
    who = account()
    if who is None:
        raise LinkedInError("Connect your LinkedIn account first.")
    r = _request("POST", "https://api.linkedin.com/rest/posts", headers={
        "Authorization": f"Bearer {who['token']}",
        "Linkedin-Version": os.getenv("LINKEDIN_VERSION") or "202611",
        "X-Restli-Protocol-Version": "2.0.0"}, json={
        "author": f"urn:li:person:{who['sub']}", "commentary": escape(text), "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False})
    post_id = r.headers.get("x-restli-id", "")
    return f"https://www.linkedin.com/feed/update/{post_id}/" if post_id else ""
