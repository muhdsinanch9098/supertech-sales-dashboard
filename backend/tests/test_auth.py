from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi.responses import Response

from app import auth_routes
from app.config import get_settings
from app.db import new_session
from app.main import app
from app.models import AppSession, AuditLog, utcnow
from app.security import set_session_cookie
from tests.conftest import login

PROTECTED_GETS = ["/api/auth/me", "/api/dashboard/summary", "/api/dashboard/sales-trend", "/api/analytics/salespeople",
                  "/api/transactions", "/api/imports/history", "/api/reports/catalog", "/api/filters/options",
                  "/api/reports/transactions/export"]


@pytest.mark.parametrize("path", PROTECTED_GETS)
def test_api_requires_login(client, path):
    assert client.get(path).status_code == 401


def test_mutating_routes_require_login(client):
    assert client.post("/api/auth/logout").status_code == 401
    assert client.post("/api/imports/1/confirm", json={}).status_code == 401


class FakeGoogle:
    """Stands in for the Authlib client; returns whatever claims a test supplies."""

    def __init__(self, claims=None, error=None):
        self.claims, self.error = claims, error

    async def authorize_redirect(self, request, redirect_uri):
        return Response(status_code=302, headers={"location": "https://accounts.google.com/o/oauth2/v2/auth"})

    async def authorize_access_token(self, request):
        if self.error:
            raise self.error
        return {"userinfo": self.claims}


def claims(email="boss@example.com", **over):
    base = {"iss": "https://accounts.google.com", "aud": "test-client-id", "email": email, "email_verified": True, "name": "Boss"}
    base.update(over)
    return base


def use_fake(client_obj):
    app.dependency_overrides[auth_routes.get_google_client] = lambda: client_obj


def test_authorize_url_has_state_nonce_and_pkce(client):
    """Real Authlib client (no network): the redirect must carry state, nonce and a PKCE challenge."""
    oauth = OAuth()
    oauth.register(name="g", client_id="test-client-id", client_secret="x", authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
                   access_token_url="https://oauth2.googleapis.com/token", jwks_uri="https://www.googleapis.com/oauth2/v3/certs",
                   client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"})
    app.dependency_overrides[auth_routes.get_google_client] = lambda: oauth.g
    r = client.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 302
    qs = parse_qs(urlparse(r.headers["location"]).query)
    assert qs["response_type"] == ["code"] and qs["scope"] == ["openid email profile"]
    assert qs["state"][0] and qs["nonce"][0] and qs["code_challenge_method"] == ["S256"]


def test_callback_allowed_email_creates_secure_session(client):
    use_fake(FakeGoogle(claims()))
    r = client.get("/api/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/")
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/api/auth/me").json()["email"] == "boss@example.com"
    with new_session() as db:
        assert db.query(AuditLog).filter_by(action="login").count() == 1


def test_callback_email_not_on_allowlist_is_rejected(client):
    use_fake(FakeGoogle(claims(email="stranger@example.com")))
    r = client.get("/api/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert "error=unauthorized" in r.headers["location"]
    assert "set-cookie" not in r.headers
    assert client.get("/api/auth/me").status_code == 401


def test_allowlist_is_case_insensitive(client):
    use_fake(FakeGoogle(claims(email="BOSS@Example.com")))
    r = client.get("/api/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert r.headers["location"].endswith("/")


def test_unverified_email_rejected(client):
    use_fake(FakeGoogle(claims(email_verified=False)))
    r = client.get("/api/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert "error=email_unverified" in r.headers["location"]


@pytest.mark.parametrize("bad", [{"aud": "someone-elses-client"}, {"iss": "https://evil.example.com"}])
def test_wrong_audience_or_issuer_rejected(client, bad):
    use_fake(FakeGoogle(claims(**bad)))
    r = client.get("/api/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert "error=auth_failed" in r.headers["location"]
    assert client.get("/api/auth/me").status_code == 401


def test_invalid_state_or_token_error_rejected(client):
    use_fake(FakeGoogle(error=OAuthError(error="mismatching_state")))
    r = client.get("/api/auth/google/callback?code=x&state=forged", follow_redirects=False)
    assert "error=auth_failed" in r.headers["location"]


def test_logout_requires_csrf_and_invalidates_session(client):
    headers = login(client)
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_revoked_session_cannot_be_reused_after_logout(client):
    headers = login(client)
    token = client.cookies.get(get_settings().session_cookie_name)
    client.post("/api/auth/logout", headers=headers)
    client.cookies.set(get_settings().session_cookie_name, token)
    assert client.get("/api/dashboard/summary").status_code == 401


def test_session_expires_when_idle(client):
    login(client)
    with new_session() as db:
        s = db.query(AppSession).one()
        s.last_seen_at = utcnow() - timedelta(hours=5)
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_session_expires_absolutely(client):
    login(client)
    with new_session() as db:
        s = db.query(AppSession).one()
        s.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_removing_email_from_allowlist_revokes_existing_session(client):
    login(client)
    s = get_settings()
    original = s.allowed_emails
    try:
        s.allowed_emails = ["someone-else@example.com"]
        assert client.get("/api/auth/me").status_code == 401
    finally:
        s.allowed_emails = original


def test_session_cookie_is_secure_when_configured():
    s = get_settings().model_copy(update={"cookie_secure": True})
    resp = Response()
    set_session_cookie(resp, s, "tok")
    c = resp.headers["set-cookie"].lower()
    assert "secure" in c and "httponly" in c and "samesite=lax" in c


def test_session_token_not_stored_in_clear(client):
    login(client)
    token = client.cookies.get(get_settings().session_cookie_name)
    with new_session() as db:
        assert db.query(AppSession).one().token_hash != token


def test_no_user_admin_or_registration_routes():
    paths = set(app.openapi()["paths"])
    banned = ("register", "signup", "password", "invite", "roles", "users", "permissions")
    assert not [p for p in paths if any(b in p.lower() for b in banned)]
