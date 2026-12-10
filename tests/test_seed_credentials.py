import secrets

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app import seed as demo
from app.config import Settings, settings
from app.errors import DomainError
from app.models import AuthSession, Order, User
from app.security import digest, login, verify_password
from conftest import TEST_PASSWORD


@pytest.mark.parametrize("value", [None, "short", "x" * 257, " " + "x" * 20])
def test_fresh_seed_requires_explicit_valid_password(monkeypatch, value):
    monkeypatch.delenv("STAGEPASS_DEMO_PASSWORD", raising=False)
    if value is not None:
        monkeypatch.setenv("STAGEPASS_DEMO_PASSWORD", value)

    class EmptyDatabase:
        def scalar(self, query):
            return None

    with pytest.raises(DomainError, match="STAGEPASS_DEMO_PASSWORD"):
        demo.seed(EmptyDatabase())


@pytest.mark.parametrize("operation", ["seed", "reset_demo_passwords"])
def test_demo_operations_are_forbidden_in_production(db, monkeypatch, operation):
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(DomainError, match="APP_ENV=development"):
        getattr(demo, operation)(db)


def test_rotation_revokes_sessions_and_preserves_business_data(db, monkeypatch, capsys):
    before = db.scalar(select(func.count()).select_from(Order))
    _, _, token = login(db, "customer@demo.test", TEST_PASSWORD)
    db.commit()
    replacement = secrets.token_urlsafe(24)
    monkeypatch.setenv("STAGEPASS_DEMO_PASSWORD", replacement)
    assert demo.reset_demo_passwords(db) == len(demo.DEMO_EMAILS)
    db.commit()
    db.expire_all()
    user = db.scalar(select(User).where(User.email == "customer@demo.test"))
    assert verify_password(replacement, user.password_hash)
    assert not verify_password(TEST_PASSWORD, user.password_hash)
    assert db.scalar(select(AuthSession).where(AuthSession.token_hash == digest(token))) is None
    assert db.scalar(select(func.count()).select_from(Order)) == before
    assert login(db, user.email, replacement)
    assert replacement not in capsys.readouterr().out


def test_database_configuration_has_no_embedded_credentials(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
