"""Real PostgreSQL regression tests, skipped unless an isolated migrated DB is supplied.

Run migrations with POSTGRES_TEST_OWNER_URL, grant an unprivileged non-owner app
role table CRUD permissions, then set POSTGRES_TEST_APP_URL and invoke pytest.
Both variables use SQLAlchemy postgresql+psycopg URLs. Never point at production.
The tests only add uniquely named fixture rows; they never truncate your tables.
"""

import os
import re
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

OWNER_URL = os.getenv("POSTGRES_TEST_OWNER_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")
pytestmark = pytest.mark.skipif(
    not (OWNER_URL and APP_URL), reason="Isolated PostgreSQL owner/app URLs not configured"
)


@pytest.fixture(scope="module")
def pg_engines():
    owner = create_engine(OWNER_URL, pool_pre_ping=True)
    app_engine = create_engine(APP_URL, pool_pre_ping=True)
    with app_engine.connect() as conn:
        role = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")
        ).one()
        assert role == (False, False), "The test application role must not bypass row security"
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tableowner=current_user"
                )
            ).scalar_one()
            == 0
        )
    yield owner, app_engine
    owner.dispose()
    app_engine.dispose()


@pytest.fixture
def pg_rows(pg_engines):
    from app.models import Organization, Customer, uuidstr, utcnow

    owner, app_engine = pg_engines
    with sessionmaker(bind=owner, expire_on_commit=False)() as db:
        org_a = Organization(
            id=uuidstr(),
            name="RLS fixture A",
            slug="rls-a-" + uuid4().hex,
            trial_ends_at=utcnow() + timedelta(days=30),
        )
        org_b = Organization(
            id=uuidstr(),
            name="RLS fixture B",
            slug="rls-b-" + uuid4().hex,
            trial_ends_at=utcnow() + timedelta(days=30),
        )
        db.add_all([org_a, org_b])
        db.flush()
        a = Customer(id=uuidstr(), organization_id=org_a.id, name="Tenant A confidential")
        b = Customer(id=uuidstr(), organization_id=org_b.id, name="Tenant B confidential")
        db.add_all([a, b])
        db.commit()
        return org_a.id, org_b.id, a.id, b.id


def test_rls_enabled_on_every_tenant_business_table(pg_engines):
    tables = {
        "customers",
        "customer_contacts",
        "projects",
        "project_members",
        "tasks",
        "services",
        "service_requests",
        "milestones",
        "comments",
        "documents",
        "activity_logs",
        "invoices",
        "invoice_items",
        "invoice_sequences",
        "payments",
        "expenses",
        "quotations",
        "agents",
        "referrals",
        "commissions",
        "notifications",
        "notification_preferences",
        "push_subscriptions",
        "ai_usage",
        "saved_articles",
        "automation_rules",
    }
    with pg_engines[0].connect() as conn:
        enabled = set(
            conn.execute(text("SELECT relname FROM pg_class WHERE relrowsecurity")).scalars()
        )
    assert tables <= enabled


def test_no_tenant_context_denies_reads(pg_engines, pg_rows):
    with pg_engines[1].connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM customers")).scalar_one() == 0


def test_context_filters_unscoped_sql_and_blocks_foreign_updates(pg_engines, pg_rows):
    org_a, _, a, b = pg_rows
    with pg_engines[1].begin() as conn:
        conn.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_a})
        visible = set(conn.execute(text("SELECT id FROM customers")).scalars())
        assert a in visible and b not in visible
        assert (
            conn.execute(
                text("UPDATE customers SET name='tampered' WHERE id=:id"), {"id": b}
            ).rowcount
            == 0
        )
        assert conn.execute(text("DELETE FROM customers WHERE id=:id"), {"id": b}).rowcount == 0


def test_cross_tenant_insert_and_reassignment_rejected(pg_engines, pg_rows):
    from app.models import Customer

    org_a, org_b, a, _ = pg_rows
    factory = sessionmaker(bind=pg_engines[1], expire_on_commit=False)
    with factory() as db:
        db.info["organization_id"] = org_a
        db.add(Customer(organization_id=org_b, name="Cannot cross organization"))
        with pytest.raises(DBAPIError):
            db.commit()
        db.rollback()
    with pg_engines[1].begin() as conn:
        conn.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_a})
        with pytest.raises(DBAPIError):
            conn.execute(
                text("UPDATE customers SET organization_id=:other WHERE id=:id"),
                {"other": org_b, "id": a},
            )


def test_session_scope_restored_after_commit_and_not_leaked_to_new_session(pg_engines, pg_rows):
    from app.models import Customer

    org_a, _, a, b = pg_rows
    factory = sessionmaker(bind=pg_engines[1], expire_on_commit=False)
    with factory() as db:
        db.info["organization_id"] = org_a
        assert db.get(Customer, a)
        db.commit()
        db.expire_all()
        assert db.get(Customer, a)
        assert db.get(Customer, b) is None
    with factory() as db:
        assert db.scalar(select(Customer).where(Customer.id == a)) is None


@pytest.fixture
def pg_api(pg_engines, monkeypatch):
    from app.main import app
    from app.database import get_db
    from app.config import settings
    from app.security import _local_buckets
    from app.models_commercial import seed_plans
    from app.models import User
    from app.models_operations import OutboxJob

    owner_factory = sessionmaker(bind=pg_engines[0], expire_on_commit=False)
    app_factory = sessionmaker(bind=pg_engines[1], expire_on_commit=False)
    with owner_factory() as db:
        seed_plans(db)
        db.commit()
    monkeypatch.setattr(settings, "require_email_verification", True)
    monkeypatch.setattr(settings, "redis_url", "")
    _local_buckets.clear()
    previous = dict(app.dependency_overrides)

    def dependency():
        with app_factory() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    app.dependency_overrides[get_db] = dependency
    clients = []

    def register(kind="organization"):
        c = TestClient(app)
        clients.append(c)
        email = f"rls-{uuid4().hex}@example.com"
        response = c.post(
            "/api/v1/auth/register",
            json={
                "name": "RLS workflow owner",
                "email": email,
                "password": "Only-for-isolated-QA-2026",
                "account_type": kind,
                "organization_name": "RLS workflow studio",
            },
        )
        assert response.status_code == 201, response.text
        payload = response.json()
        c.headers["X-CSRF-Token"] = payload["csrf_token"]
        with owner_factory() as db:
            jobs = db.scalars(select(OutboxJob).where(OutboxJob.kind == "email")).all()
            job = next(
                item
                for item in jobs
                if item.payload.get("to") == email
                and "verify-email" in item.payload.get("body", "")
            )
            token = re.search(r"token=(\S+)", job.payload["body"]).group(1)
        verified = c.post("/api/v1/auth/verify-email", json={"token": token})
        assert verified.status_code == 200, verified.text
        return c, payload

    yield register, owner_factory, app_factory
    for client in clients:
        client.close()
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


def test_real_app_role_registration_crud_invoice_and_cross_tenant_denial(pg_api):
    register, _, _ = pg_api
    client, account = register()
    org = account["memberships"][0]["organization_id"]
    base = f"/api/v1/orgs/{org}"
    customer = client.post(
        base + "/customers", json={"name": "RLS Customer", "email": "customer@example.com"}
    )
    assert customer.status_code == 201, customer.text
    cid = customer.json()["id"]
    project = client.post(base + "/projects", json={"name": "RLS Project", "customer_id": cid})
    assert project.status_code == 201, project.text
    invoice = client.post(
        base + "/invoices",
        json={
            "customer_id": cid,
            "currency": "ETB",
            "items": [
                {
                    "description": "Delivery",
                    "quantity": "2",
                    "unit_price": "100.25",
                    "tax_rate": "15",
                }
            ],
        },
    )
    assert invoice.status_code == 201, invoice.text
    iid = invoice.json()["id"]
    assert Decimal(invoice.json()["total"]) == Decimal("230.58")
    issued = client.post(base + f"/invoices/{iid}/issue")
    assert issued.status_code == 200, issued.text
    payment = client.post(
        base + f"/invoices/{iid}/payments",
        json={"amount": "230.58", "method": "bank_transfer", "reference": "QA-bank-" + uuid4().hex},
    )
    assert payment.status_code == 201, payment.text
    assert client.get(base + f"/invoices/{iid}/pdf").content.startswith(b"%PDF-")
    other, other_account = register()
    assert other.get(base + "/customers").status_code == 404
    other_base = f"/api/v1/orgs/{other_account['memberships'][0]['organization_id']}"
    forged = other.post(other_base + "/projects", json={"name": "Cross-tenant", "customer_id": cid})
    assert forged.status_code == 404, forged.text


def test_admin_suspension_audit_works_with_runtime_rls(pg_api):
    from app.models import User, AuditLog, ActivityLog

    register, owner_factory, _ = pg_api
    owner, account = register()
    org = account["memberships"][0]["organization_id"]
    admin, admin_account = register("individual")
    with owner_factory() as db:
        db.get(User, admin_account["user"]["id"]).is_platform_admin = True
        db.commit()
    response = admin.patch(f"/api/v1/admin/organizations/{org}", json={"is_active": False})
    assert response.status_code == 200, response.text
    assert owner.get(f"/api/v1/orgs/{org}/customers").status_code == 403
    with owner_factory() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.organization_id == org))


def test_public_referral_registration_switches_scope_without_granting_membership(pg_api):
    from app.models import Membership
    from app.models_commercial import Referral

    register, owner_factory, _ = pg_api
    owner, account = register()
    org = account["memberships"][0]["organization_id"]
    agent = owner.post(
        f"/api/v1/orgs/{org}/agents",
        json={"name": "RLS referral partner", "email": "partner@example.com", "status": "active"},
    )
    assert agent.status_code == 201, agent.text
    code = agent.json()["referral_code"]
    with TestClient(owner.app) as new_user:
        info = new_user.get("/api/v1/public/referrals/" + code)
        assert info.status_code == 200, info.text
        assert set(info.json()) == {"agent_name", "organization_name", "shared_fields", "message"}
        email = "rls-referred-" + uuid4().hex + "@example.com"
        payload = {
            "name": "Consenting referral user",
            "email": email,
            "password": "Only-for-isolated-QA-2026",
            "account_type": "individual",
            "referral_code": code,
        }
        assert new_user.post("/api/v1/auth/register", json=payload).status_code == 422
        registered = new_user.post(
            "/api/v1/auth/register", json={**payload, "referral_consent": True}
        )
        assert registered.status_code == 201, registered.text
        user_id = registered.json()["user"]["id"]
        memberships = registered.json()["memberships"]
        assert len(memberships) == 1 and memberships[0]["organization_id"] != org
        assert new_user.get(f"/api/v1/orgs/{org}/customers").status_code == 404
    with owner_factory() as db:
        referral = db.scalar(
            select(Referral).where(Referral.organization_id == org, Referral.email == email)
        )
        assert (
            referral is not None
            and referral.agent_id == agent.json()["id"]
            and referral.status == "submitted"
        )
        assert (
            db.scalar(
                select(Membership).where(
                    Membership.organization_id == org, Membership.user_id == user_id
                )
            )
            is None
        )
