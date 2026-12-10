"""Fail closed before migration or TRUNCATE; URLs are never printed."""

from sqlalchemy.engine import make_url


def target(url):
    value = make_url(url)
    host = value.query.get("host", value.host) or "localhost"
    if host in ("localhost", "127.0.0.1", "::1") or str(host).startswith("/"):
        host = "local"
    return host, int(value.query.get("port", value.port or 5432)), value.database


def validate_test_database(test_url, configured_urls, allow_reset):
    value = make_url(test_url)
    if not value.drivername.startswith("postgresql") or not (value.database or "").endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must name a dedicated PostgreSQL database ending in _test")
    if any(target(test_url) == target(url) for url in configured_urls if url):
        raise RuntimeError("Test database must differ from DATABASE_URL and the configured .env database")
    if allow_reset != "1":
        raise RuntimeError(
            "Set TEST_ALLOW_DATABASE_RESET=1 only for a disposable test database; fixtures TRUNCATE it"
        )
