import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select

from app.config import settings
from app.db import get_db, now
from app.errors import require
from app.models import AuthSession, Event, User


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password):
    salt = secrets.token_hex(16)
    return (
        f"pbkdf2$600000${salt}$"
        + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()
    )


def verify_password(password, encoded):
    _, rounds, salt, expected = encoded.split("$")
    return hmac.compare_digest(
        hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds)).hex(), expected
    )


def login(db, email, password):
    user = db.scalar(select(User).where(User.email == email.lower()))
    # Keep missing-account and wrong-password work comparable.
    dummy = "pbkdf2$600000$stagepass$" + "0" * 64
    valid = verify_password(password, user.password_hash if user else dummy)
    require(user and valid, "invalid_credentials", "Email or password is incorrect", 401)
    token = secrets.token_urlsafe(32)
    auth = AuthSession(
        user_id=user.id,
        token_hash=digest(token),
        csrf=secrets.token_urlsafe(24),
        expires_at=now() + timedelta(seconds=settings.session_seconds),
    )
    db.add(auth)
    db.flush()
    return user, auth, token


def current_user(
    request: Request,
    db: Annotated[object, Depends(get_db, scope="function")],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
):
    cookie_auth = credentials is None
    token = request.cookies.get("session") if cookie_auth else credentials.credentials
    require(token, "unauthenticated", "Please sign in", 401)
    auth = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == digest(token), AuthSession.expires_at > now())
    )
    require(auth, "unauthenticated", "Session expired; please sign in again", 401)
    if cookie_auth and request.method not in ("GET", "HEAD", "OPTIONS"):
        require(
            hmac.compare_digest(request.headers.get("x-csrf-token", ""), auth.csrf),
            "csrf",
            "Refresh the page and try again",
            403,
        )
    request.state.auth = auth
    return db.get(User, auth.user_id)


def roles(user, *allowed):
    require(
        user.role == "superadmin" or user.role in allowed,
        "forbidden",
        "Your role cannot perform this action",
        403,
    )


def tenant(user, organization_id):
    require(
        user.role == "superadmin" or user.organization_id == organization_id,
        "not_found",
        "Resource not found",
        404,
    )


def event_access(db, user, event_id, *, public=False, lock=False):
    query = select(Event).where(Event.id == event_id)
    if lock:
        query = query.with_for_update()
    event = db.scalar(query)
    require(event, "not_found", "Event not found", 404)
    if not public or event.status != "published":
        tenant(user, event.organization_id)
    return event
