from collections.abc import Generator
import os
import warnings

# Silence Starlette's upstream deprecation notice for TestClient using httpx
# (FastAPI 0.165 / Starlette 1.10 emits this on import regardless of our code).
warnings.filterwarnings(
    "ignore",
    message=r"Using `httpx` with `starlette\.testclient` is deprecated.*",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.deps import get_db
from app.core.rate_limit import login_rate_limiter, verify_rate_limiter
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.enums import UserRole
from app.main import app
from app.modules.users.models import User

# Silence Starlette's upstream deprecation notice for TestClient using httpx
# (FastAPI 0.165 / Starlette 1.10 emits this on import regardless of our code).
warnings.filterwarnings(
    "ignore",
    message=r"Using `httpx` with `starlette\.testclient` is deprecated.*",
    category=DeprecationWarning,
)

SQLALCHEMY_TEST_URL = os.getenv("TEST_DATABASE_URL") or "sqlite://"

if SQLALCHEMY_TEST_URL.startswith("sqlite"):
    engine = create_engine(
        SQLALCHEMY_TEST_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    engine = create_engine(SQLALCHEMY_TEST_URL, pool_pre_ping=True)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    import app.db.session as db_session_mod
    import app.modules.alerts.subscribers as alert_subs_mod
    import app.modules.weather.service as weather_service_mod

    monkeypatch.setattr(db_session_mod, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(weather_service_mod, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(alert_subs_mod, "SessionLocal", TestingSessionLocal)

    app.dependency_overrides[get_db] = _override_get_db
    login_rate_limiter.reset()
    verify_rate_limiter.reset()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def users_by_role(db_session: Session) -> dict[UserRole, User]:
    users: dict[UserRole, User] = {}
    for role in UserRole:
        user = User(
            full_name=f"{role.value.title()} User",
            email=f"{role.value}@pharmashield.in",
            password_hash=hash_password("Secret123!"),
            role=role,
            organisation="PharmaShield Test Org",
            is_active=True,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        users[role] = user
    return users


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(sub=user.id, role=user.role.value)
    return {"Authorization": f"Bearer {token}"}
