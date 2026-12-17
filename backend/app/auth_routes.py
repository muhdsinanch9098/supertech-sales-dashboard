"""Google OpenID Connect (Authorization Code flow) + logout. No registration, roles or user admin."""
from __future__ import annotations

import logging
from urllib.parse import urlencode

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import AppSession
from app.security import (
    audit,
    clear_session_cookie,
    create_session,
    current_session,
    hash_token,
    require_csrf,
    set_session_cookie,
)

log = logging.getLogger("supertech.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
_oauth: OAuth | None = None


def get_google_client(settings: Settings = Depends(get_settings)):
    """Dependency returning the registered Google client (replaced by a fake in tests)."""
    global _oauth
    if _oauth is None:
        _oauth = OAuth()
        _oauth.register(
            name="google",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            server_metadata_url=settings.google_discovery_url,
            client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
        )
    return _oauth.google


def _login_error(settings: Settings, code: str) -> RedirectResponse:
    """Send the browser back to the login page with a public error code."""
    return RedirectResponse(f"{settings.frontend_url}/login?{urlencode({'error': code})}", status_code=302)


@router.get("/google/login")
async def google_login(request: Request, client=Depends(get_google_client), settings: Settings = Depends(get_settings)):
    """Begin the authorization-code flow only when Google credentials are configured."""
    # Authlib stores state (+ nonce, PKCE verifier) in the signed temporary cookie and validates them on return.
    if not settings.google_client_id or not settings.google_client_secret:
        log.error("Google OAuth is not configured (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET missing)")
        return _login_error(settings, "auth_failed")
    return await client.authorize_redirect(request, settings.google_redirect_uri)


@router.get("/google/callback")
async def google_callback(
    request: Request,
    client=Depends(get_google_client),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Issue a local session only after Google identity and allowlist checks pass."""
    try:
        # Validates state, exchanges the code (with PKCE), verifies the ID token signature, nonce, exp, iss and aud.
        token = await client.authorize_access_token(request)
    except OAuthError as exc:
        log.warning("OAuth callback rejected: %s", exc.error)
        audit(db, None, "login_failed", detail_error=exc.error)
        return _login_error(settings, "auth_failed")
    except Exception:  # network / JWKS problems must not leak details to the browser
        log.exception("OAuth callback failure")
        return _login_error(settings, "auth_failed")
    finally:
        request.session.clear()

    claims = token.get("userinfo") or {}
    # Defence in depth: re-check issuer and audience explicitly.
    aud = claims.get("aud")
    aud_list = aud if isinstance(aud, list) else [aud]
    if claims.get("iss") not in GOOGLE_ISSUERS or settings.google_client_id not in aud_list:
        audit(db, None, "login_failed", reason="bad_issuer_or_audience")
        return _login_error(settings, "auth_failed")

    email = str(claims.get("email", "")).strip().lower()
    if not email or claims.get("email_verified") is not True:
        audit(db, email or None, "login_denied", reason="email_unverified")
        return _login_error(settings, "email_unverified")
    if email not in settings.allowed_email_set:
        audit(db, email, "login_denied", reason="not_in_allowlist")
        return _login_error(settings, "unauthorized")

    session_token = create_session(db, settings, email, claims.get("name"), claims.get("picture"))
    audit(db, email, "login")
    response = RedirectResponse(f"{settings.frontend_url}/", status_code=302)
    set_session_cookie(response, settings, session_token)
    return response


@router.get("/me")
def me(sess: AppSession = Depends(current_session)):
    """Return the signed-in profile and the token needed for mutating requests."""
    return {"email": sess.email, "name": sess.name, "picture": sess.picture, "csrf_token": sess.csrf_token}


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
def logout(
    request: Request,
    sess: AppSession = Depends(current_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Revoke the server-side session before clearing the browser cookie."""
    row = db.scalar(select(AppSession).where(AppSession.token_hash == hash_token(request.cookies[settings.session_cookie_name])))
    if row:
        row.revoked = True
        db.commit()
    audit(db, sess.email, "logout")
    response = Response(status_code=204)
    clear_session_cookie(response, settings)
    return response


@router.get("/config-check", include_in_schema=False)
def config_check(settings: Settings = Depends(get_settings)):
    """Tells the login page nothing sensitive; used only to surface a missing OAuth configuration."""
    return JSONResponse({"google_configured": bool(settings.google_client_id and settings.google_client_secret)})
