"""Read-only database/media preflight; creates only the configured runtime directory."""

import shutil
import tempfile
from sqlalchemy import text
from app.config import settings, PROJECT_ROOT
from app.db import engine
from app.modules.streaming import checksum


def main():
    failures = []
    for name in ("bootstrap.min.css", "swagger-ui.css", "swagger-ui-bundle.js"):
        path = PROJECT_ROOT / "app/static/vendor" / name
        try:
            with path.open("rb") as asset:
                assert asset.read(1), "empty asset"
            print(f"Local asset readable: {name}")
        except (OSError, AssertionError):
            failures.append(f"Missing/unreadable local asset: {name}")
    try:
        fixture = settings.media_root / "welcome.webm"
        expected = (PROJECT_ROOT / "fixtures/media/SHA256SUMS").read_text().split()[0]
        if checksum(fixture) != expected:
            failures.append("Synthetic fixture checksum mismatch")
        else:
            print(f"Synthetic WebM readable; SHA-256 verified ({fixture.stat().st_size} bytes)")
    except Exception as exc:
        failures.append(f"Media check failed: {type(exc).__name__}")
    try:
        settings.runtime_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=settings.runtime_dir):
            pass
        print(f"Writable runtime directory: {settings.runtime_dir}")
        print(f"Temporary directory: {tempfile.gettempdir()} (override using TMPDIR on Linux)")
    except OSError:
        failures.append("RUNTIME_DIR is not writable")
    try:
        with engine.connect() as db:
            version = int(db.scalar(text("SHOW server_version_num")))
            if version < 160000:
                failures.append("PostgreSQL 16+ is required by this repository's support policy")
            print(f"PostgreSQL reachable: {version}; SELECT 1 = {db.scalar(text('SELECT 1'))}")
    except Exception as exc:
        failures.append(f"Database unreachable: {type(exc).__name__}; check DATABASE_URL and server status")
    finally:
        engine.dispose()
    print(
        "Local Chrome: "
        + (
            shutil.which("google-chrome")
            or shutil.which("chromium")
            or "use CHROME_EXECUTABLE / Playwright chrome channel"
        )
    )
    for failure in failures:
        print("FAIL: " + failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
