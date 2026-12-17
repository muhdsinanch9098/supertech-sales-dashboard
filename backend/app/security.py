"""Server-side sessions, CSRF protection and audit helper."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import AppSession, AuditLog, utcnow

log = logging.getLogger("supertech.security")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_token(token: str) -> str:
    """Derive the session lookup key without storing the raw cookie token."""
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    """Restore UTC when the database driver returns a naive timestamp."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def create_session(db: Session, settings: Settings, email: str, name: str | None, picture: str | None) -> str:
    """Create a new session row and return the raw token to put in the cookie."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.add(
        AppSession(
            token_hash=hash_token(token),
            email=email.lower(),
            name=name,
            picture=picture,
            csrf_token=secrets.token_urlsafe(32),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(minutes=settings.session_absolute_minutes),
        )
    )
    db.commit()
    return token


def audit(db: Session, actor: str | None, action: str, entity: str | None = None, entity_id: Any = None, **detail: Any) -> None:
    """Record the event and commit the supplied session."""
    db.add(AuditLog(actor=actor, action=action, entity=entity, entity_id=None if entity_id is None else str(entity_id), detail=detail))
    db.commit()


def current_session(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AppSession:
    """Authenticate the cookie, enforce expiry and the allowlist, and refresh recent activity."""
    token = request.cookies.get(settings.session_cookie_name)
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    if not token:
        raise unauthorized
    sess = db.scalar(select(AppSession).where(AppSession.token_hash == hash_token(token)))
    if sess is None or sess.revoked:
        raise unauthorized
    now = utcnow()
    idle_limit = _aware(sess.last_seen_at) + timedelta(minutes=settings.session_idle_minutes)
    if now >= _aware(sess.expires_at) or now >= idle_limit:
        sess.revoked = True
        db.commit()
        raise unauthorized
    # The allowlist is re-checked on every request so removing an address takes effect immediately.
    if sess.email.lower() not in settings.allowed_email_set:
        sess.revoked = True
        db.commit()
        raise unauthorized
    if (now - _aware(sess.last_seen_at)).total_seconds() > 60:
        sess.last_seen_at = now
        db.commit()
    request.state.user_email = sess.email
    return sess


def require_csrf(request: Request, sess: AppSession = Depends(current_session)) -> None:
    """Require the session's CSRF token for non-read-only requests."""
    if request.method in SAFE_METHODS:
        return
    sent = request.headers.get("X-CSRF-Token", "")
    if not sent or not hmac.compare_digest(sent, sess.csrf_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing or invalid CSRF token")


# Use as `dependencies=PROTECTED` on every router that needs a signed-in user.
PROTECTED = [Depends(current_session), Depends(require_csrf)]


def set_session_cookie(response, settings: Settings, token: str) -> None:
    """Set an HTTP-only cookie bounded by the session's absolute lifetime."""
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_absolute_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_session_cookie(response, settings: Settings) -> None:
    """Expire the cookie at the same path used at sign-in."""
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )
