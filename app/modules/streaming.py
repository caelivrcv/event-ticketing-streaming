"""Local independently playable WebM segment catalog; JSON playlist, no encoder/CDN."""

import secrets
import hashlib
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.db import now
from app.errors import require, DomainError
from app.models import Event, Playback, Segment, Stream, Ticket
from app.security import digest


def open_playback(db, user, event_id):
    event = db.scalar(select(Event).where(Event.id == event_id).with_for_update())
    require(
        event and event.status == "published" and event.kind in ("virtual", "hybrid"),
        "stream_unavailable",
        "Virtual event is unavailable",
        404,
    )
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.event_id == event_id, Ticket.user_id == user.id, Ticket.status.in_(["valid", "used"])
        )
    )
    require(ticket, "ticket_required", "A valid ticket is required", 403)
    stream = db.scalar(select(Stream).where(Stream.event_id == event_id))
    require(stream and stream.state in ("ready", "live"), "stream_unavailable", "Stream has ended")
    require(
        db.scalar(select(Segment.id).where(Segment.stream_id == stream.id).limit(1)),
        "media_unavailable",
        "No media is available yet",
    )
    token = secrets.token_urlsafe(32)
    playback = Playback(
        stream_id=stream.id,
        ticket_id=ticket.id,
        user_id=user.id,
        token_hash=digest(token),
        expires_at=now() + timedelta(hours=2),
    )
    db.add(playback)
    db.flush()
    return {
        "id": playback.id,
        "token": token,
        "expires_at": playback.expires_at,
        "manifest_url": f"/api/v1/playback/{playback.id}/manifest",
    }


def authorize(db, user, playback_id, token):
    playback = db.get(Playback, playback_id)
    require(
        playback
        and playback.user_id == user.id
        and secrets.compare_digest(playback.token_hash, digest(token))
        and playback.expires_at > now(),
        "playback_expired",
        "Playback authorization is invalid or expired",
        403,
    )
    ticket = db.get(Ticket, playback.ticket_id)
    stream = db.get(Stream, playback.stream_id)
    event = db.get(Event, stream.event_id)
    require(
        ticket.status in ("valid", "used")
        and stream.state in ("ready", "live")
        and event.status == "published",
        "playback_revoked",
        "Playback access has been revoked",
        403,
    )
    return playback


def manifest(db, playback):
    segments = db.scalars(
        select(Segment).where(Segment.stream_id == playback.stream_id).order_by(Segment.sequence)
    ).all()
    return {
        "format": "stagepass-webm-playlist-v1",
        "mime_type": "video/webm",
        "segments": [
            {
                "id": s.id,
                "sequence": s.sequence,
                "duration_ms": s.duration_ms,
                "sha256": s.sha256,
                "url": f"/api/v1/playback/{playback.id}/segments/{s.id}",
            }
            for s in segments
        ],
    }


def segment_path(segment):
    root = settings.media_root.resolve()
    try:
        path = (root / segment.filename).resolve()
        require(
            path.is_relative_to(root) and path.is_file(), "media_missing", "Media fixture is unavailable", 404
        )
    except OSError as exc:
        raise DomainError("media_unreadable", "Media fixture cannot be read", 503) from exc
    return Path(path)


def checksum(path):
    """Bounded memory regardless of segment size; handle POSIX read failures."""
    try:
        with path.open("rb") as media:
            return hashlib.file_digest(media, "sha256").hexdigest()
    except OSError as exc:
        raise DomainError("media_unreadable", "Media fixture cannot be read", 503) from exc
