"""Atomic idempotency: PostgreSQL transaction advisory lock + persistent response."""

import hashlib
import json

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, text

from app.errors import require
from app.models import Audit, Command


def lock_command(db, actor, scope, key):
    require(
        key and 8 <= len(key) <= 128,
        "idempotency_required",
        "Use an Idempotency-Key of 8–128 characters",
        422,
    )
    lock = int.from_bytes(
        hashlib.sha256(f"{actor.id}:{scope}:{key}".encode()).digest()[:8], "big", signed=True
    )
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock})


def execute(db, actor, scope, key, payload, operation):
    lock_command(db, actor, scope, key)
    raw = json.dumps(jsonable_encoder(payload), sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(raw.encode()).hexdigest()
    previous = db.scalar(
        select(Command).where(Command.actor_id == actor.id, Command.scope == scope, Command.key == key)
    )
    if previous:
        require(
            previous.fingerprint == fingerprint,
            "idempotency_conflict",
            "This key was used with a different request",
        )
        return previous.response
    response = jsonable_encoder(operation())
    db.add(Command(actor_id=actor.id, scope=scope, key=key, fingerprint=fingerprint, response=response))
    db.flush()
    return response


def audit(db, user, event, action, subject, **detail):
    db.add(
        Audit(
            organization_id=event.organization_id if event else user.organization_id,
            actor_id=user.id,
            action=action,
            subject_id=subject,
            detail=detail,
        )
    )
