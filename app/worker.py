"""Restart-safe expiry sweeper. No in-memory queue or schedule is authoritative."""

import argparse
import logging
import signal
import threading

from sqlalchemy import select

from app.db import SessionLocal, now, engine
from app.config import settings
from app.models import Event, Reservation
from app.modules.reservations import expire_event


logger = logging.getLogger(__name__)


def sweep(stop=None):
    total = 0
    with SessionLocal() as db, db.begin():
        event_ids = db.scalars(
            select(Reservation.event_id)
            .where(Reservation.status == "held", Reservation.expires_at <= now())
            .distinct()
        ).all()
    for event_id in event_ids:
        if stop is not None and stop.is_set():
            break
        with SessionLocal() as db, db.begin():
            event = db.scalar(select(Event).where(Event.id == event_id).with_for_update(skip_locked=True))
            if event:
                total += expire_event(db, event.id)
    return total


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)
    if settings.worker_log_file:
        settings.worker_log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=settings.worker_log_file)
    stop = threading.Event()

    def shutdown(signum, frame):
        logger.info("Shutdown requested; finishing current transaction")
        stop.set()

    signals = (signal.SIGINT, signal.SIGTERM)
    previous = {signum: signal.signal(signum, shutdown) for signum in signals}
    try:
        while not stop.is_set():
            try:
                logger.info("Expired reservations: %s", sweep(stop))
            except Exception:
                logger.exception("Expiry sweep failed; next sweep retries persisted work")
                if args.once:
                    raise
            if args.once:
                return
            stop.wait(settings.worker_interval_seconds)
    finally:
        engine.dispose()
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    main()
