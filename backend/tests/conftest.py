from contextlib import ExitStack
from datetime import timedelta
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.database import Base, get_db
from app.config import settings
from app.models import User, Organization, Membership, utcnow
from app.models_commercial import seed_plans
from app.security import hash_password, _local_buckets

PASSWORD = "CorrectHorse-2026!"


@pytest.fixture(scope="session")
def password_hash():
    return hash_password(PASSWORD)


@pytest.fixture
def db_factory(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "test.db"), connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def fk(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    with factory() as db:
        seed_plans(db)
        db.commit()

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "dev_outbox_dir", str(tmp_path / "outbox"))
    monkeypatch.setattr(settings, "redis_url", "")
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "ai_api_key", "")
    monkeypatch.setattr(settings, "news_api_key", "")
    monkeypatch.setattr(settings, "stripe_secret_key", "")
    monkeypatch.setattr(settings, "chapa_secret_key", "")
    _local_buckets.clear()
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def db_session(db_factory):
    with db_factory() as db:
        yield db


@pytest.fixture
def client_factory(db_factory):
    with ExitStack() as stack:

        def make():
            return stack.enter_context(TestClient(app, headers={"Origin": "http://localhost:5173"}))

        yield make


@pytest.fixture
def client(client_factory):
    return client_factory()


@pytest.fixture
def account_factory(db_factory, password_hash):
    def make(
        email="owner@example.com",
        name="Workspace owner",
        role="owner",
        org=None,
        platform_admin=False,
    ):
        with db_factory() as db:
            user = User(
                email=email,
                name=name,
                password_hash=password_hash,
                email_verified=True,
                is_platform_admin=platform_admin,
                account_type=role if role in {"customer", "agent"} else "organization",
            )
            db.add(user)
            if org is None:
                org = Organization(
                    name=name + " company",
                    slug="org-" + uuid.uuid4().hex[:12],
                    currency="ETB",
                    plan_slug="professional",
                    subscription_status="trialing",
                    trial_ends_at=utcnow() + timedelta(days=30),
                )
                db.add(org)
            db.flush()
            member = Membership(organization_id=org.id, user_id=user.id, role=role)
            db.add(member)
            db.commit()
            return user, org, member

    return make


@pytest.fixture
def login():
    def do(client, user, password=PASSWORD):
        result = client.post("/api/v1/auth/login", json={"email": user.email, "password": password})
        assert result.status_code == 200, result.text
        token = result.json()["csrf_token"]
        client.headers["X-CSRF-Token"] = token
        return token

    return do


@pytest.fixture
def owner(client, account_factory, login):
    user, org, member = account_factory()
    login(client, user)
    return user, org, member
