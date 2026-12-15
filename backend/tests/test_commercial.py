"""Commercial boundary tests. Provider HTTP is mocked; no live charges occur.

Authentication itself is covered by the core suite. Tenant and role dependencies
are real; this fixture only selects a test identity at the authentication boundary.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import time
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import FastAPI, Request, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.deps import current_user
from app.models import User, Organization, Membership, Customer, Project, ServiceRequest, aware
from app.models_commercial import (
    Agent,
    Referral,
    Quotation,
    Subscription,
    SubscriptionPlan,
    BillingCheckout,
    BillingTransaction,
    PaymentEvent,
    seed_plans,
)
from app.providers.payments import (
    verify_stripe_signature,
    verify_chapa_signature,
    minor_units,
    StripeProvider,
    ChapaProvider,
)
from app.routers import finance, billing, portals, admin


@pytest.fixture
def commercial():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    future = datetime.now(timezone.utc) + timedelta(days=30)
    users = {
        n: User(
            id=str(uuid4()),
            name=n,
            email=n + "@example.com",
            password_hash="fixture",
            email_verified=True,
            is_platform_admin=(n == "platform"),
        )
        for n in [
            "owner_a",
            "owner_b",
            "client_a",
            "client_b",
            "agent_a",
            "agent_b",
            "employee",
            "platform",
        ]
    }
    db.add_all(users.values())
    db.flush()
    orgs = {
        n: Organization(id=str(uuid4()), name=n, slug=n, currency="USD", trial_ends_at=future)
        for n in ["alpha", "beta"]
    }
    db.add_all(orgs.values())
    db.flush()
    for username, orgname, role in [
        ("owner_a", "alpha", "owner"),
        ("owner_b", "beta", "owner"),
        ("client_a", "alpha", "customer"),
        ("client_b", "alpha", "customer"),
        ("agent_a", "alpha", "agent"),
        ("agent_b", "alpha", "agent"),
        ("employee", "alpha", "employee"),
    ]:
        db.add(Membership(organization_id=orgs[orgname].id, user_id=users[username].id, role=role))
    customers = {
        n: Customer(
            id=str(uuid4()),
            organization_id=orgs[o].id,
            name=n,
            email=n + "@example.com",
            portal_user_id=users[u].id if u else None,
        )
        for n, o, u in [
            ("acme", "alpha", "client_a"),
            ("other", "alpha", "client_b"),
            ("beta_client", "beta", None),
        ]
    }
    db.add_all(customers.values())
    db.flush()
    agents = {
        n: Agent(
            id=str(uuid4()),
            organization_id=orgs["alpha"].id,
            user_id=users[n].id,
            name=n,
            email=users[n].email,
            status="active",
        )
        for n in ["agent_a", "agent_b"]
    }
    db.add_all(agents.values())
    seed_plans(db)
    db.commit()
    api = FastAPI()
    for module in [finance, billing, portals, admin]:
        api.include_router(module.router, prefix="/api/v1")

    def override_user(request: Request):
        return users[request.headers.get("x-test-user", "owner_a")]

    api.dependency_overrides[current_user] = override_user

    def override_db():
        try:
            yield db
        except Exception:
            db.rollback()
            raise

    api.dependency_overrides[get_db] = override_db
    with TestClient(api) as client:
        yield SimpleNamespace(
            db=db,
            client=client,
            users=users,
            orgs=orgs,
            customers=customers,
            agents=agents,
            path="/api/v1/orgs/" + orgs["alpha"].id,
            portal="/api/v1/portal/" + orgs["alpha"].id,
        )
    db.close()
    engine.dispose()


def create_invoice(e, **changes):
    payload = {
        "customer_id": e.customers["acme"].id,
        "currency": "USD",
        "items": [
            {
                "description": "Implementation",
                "quantity": "2.5",
                "unit_price": "10.01",
                "tax_rate": "15",
            }
        ],
    }
    payload.update(changes)
    return e.client.post(e.path + "/invoices", json=payload)


def test_invoice_rounding_and_immutable_issued_financials(commercial):
    e = commercial
    response = create_invoice(e)
    assert response.status_code == 201, response.text
    invoice = response.json()
    id_ = invoice["id"]
    assert Decimal(invoice["subtotal"]) == Decimal("25.03")
    assert Decimal(invoice["tax"]) == Decimal("3.75")
    assert Decimal(invoice["total"]) == Decimal("28.78")
    issue = e.client.post(e.path + "/invoices/" + id_ + "/issue")
    assert issue.status_code == 200, issue.text
    assert issue.json()["number"] == "MF-000001"
    assert (
        e.client.patch(
            e.path + "/invoices/" + id_,
            json={"items": [{"description": "Tamper", "quantity": 1, "unit_price": 1}]},
        ).status_code
        == 409
    )
    assert e.client.patch(e.path + "/invoices/" + id_, json={"status": "paid"}).status_code == 422
    assert e.client.delete(e.path + "/invoices/" + id_).status_code == 409
    pdf = e.client.get(e.path + "/invoices/" + id_ + "/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_invoice_cross_tenant_and_role_boundaries(commercial):
    e = commercial
    assert create_invoice(e, customer_id=e.customers["beta_client"].id).status_code == 404
    created = create_invoice(e).json()
    assert (
        e.client.get(
            e.path + "/invoices/" + created["id"], headers={"x-test-user": "owner_b"}
        ).status_code
        == 404
    )
    assert (
        e.client.get(e.path + "/invoices", headers={"x-test-user": "employee"}).status_code == 403
    )
    assert (
        e.client.get(e.path + "/invoices", headers={"x-test-user": "client_a"}).status_code == 403
    )
    assert (
        e.client.get(e.path + "/invoices", headers={"x-test-user": "platform"}).status_code == 404
    )


def test_manual_payment_is_explicit_idempotent_and_bounded(commercial):
    e = commercial
    id_ = create_invoice(e).json()["id"]
    path = e.path + "/invoices/" + id_ + "/payments"
    assert e.client.post(path, json={"amount": "10", "reference": "bank-001"}).status_code == 409
    e.client.post(e.path + "/invoices/" + id_ + "/issue")
    first = e.client.post(path, json={"amount": "10", "reference": "bank-001"})
    assert first.status_code == 201, first.text
    assert (
        e.client.post(path, json={"amount": "10", "reference": "bank-001"}).json()["id"]
        == first.json()["id"]
    )
    assert e.client.post(path, json={"amount": "11", "reference": "bank-001"}).status_code == 409
    assert e.client.post(path, json={"amount": "100", "reference": "bank-002"}).status_code == 422
    assert e.client.post(path, json={"amount": "18.78", "reference": "bank-003"}).status_code == 201
    result = e.client.get(e.path + "/invoices/" + id_).json()
    assert (
        result["status"] == "paid"
        and Decimal(result["balance"]) == 0
        and len(result["payments"]) == 2
    )


def test_portal_filters_own_customer_and_agent_data(commercial):
    e = commercial
    e.db.add_all(
        [
            Project(
                organization_id=e.orgs["alpha"].id,
                name="Shared project",
                customer_id=e.customers["acme"].id,
                budget=Decimal("99999"),
            ),
            Project(
                organization_id=e.orgs["alpha"].id,
                name="Other customer private",
                customer_id=e.customers["other"].id,
            ),
        ]
    )
    e.db.add_all(
        [
            Referral(
                organization_id=e.orgs["alpha"].id, agent_id=a.id, name=n, email=n + "@example.com"
            )
            for n, a in e.agents.items()
        ]
    )
    e.db.commit()
    data = e.client.get(e.portal + "/overview", headers={"x-test-user": "client_a"}).json()
    assert [p["name"] for p in data["projects"]] == ["Shared project"] and "budget" not in data[
        "projects"
    ][0]
    assert data["referrals"] == [] and data["commissions"] == []
    agent = e.client.get(e.portal + "/overview", headers={"x-test-user": "agent_a"}).json()
    assert (
        [r["name"] for r in agent["referrals"]] == ["agent_a"]
        and agent["projects"] == []
        and agent["invoices"] == []
    )
    assert (
        e.client.post(
            e.portal + "/referrals",
            headers={"x-test-user": "agent_a"},
            json={"name": "Lead", "email": "lead@example.com", "agent_id": e.agents["agent_b"].id},
        ).status_code
        == 422
    )


def test_portal_cannot_spoof_customer_or_decide_other_quote(commercial):
    e = commercial
    headers = {"x-test-user": "client_a"}
    assert (
        e.client.post(
            e.portal + "/service-requests",
            headers=headers,
            json={"title": "Request", "customer_id": e.customers["other"].id},
        ).status_code
        == 422
    )
    response = e.client.post(
        e.portal + "/service-requests", headers=headers, json={"title": "Request"}
    )
    assert response.status_code == 201, response.text
    assert e.db.get(ServiceRequest, response.json()["id"]).customer_id == e.customers["acme"].id
    other = Quotation(
        organization_id=e.orgs["alpha"].id,
        customer_id=e.customers["other"].id,
        title="Private quote",
        amount=10,
        currency="USD",
        status="sent",
    )
    e.db.add(other)
    e.db.commit()
    assert (
        e.client.post(
            e.portal + "/quotations/" + other.id + "/decision",
            headers=headers,
            json={"decision": "approved"},
        ).status_code
        == 404
    )


def test_commission_approval_and_payout_cannot_be_spoofed(commercial):
    e = commercial
    created = e.client.post(
        e.path + "/commissions",
        json={
            "agent_id": e.agents["agent_a"].id,
            "amount": "25",
            "currency": "USD",
            "rule_description": "Referral fee based on signed agreement.",
        },
    )
    assert created.status_code == 201, created.text
    id_ = created.json()["id"]
    assert (
        e.client.patch(e.path + "/commissions/" + id_, json={"status": "paid"}).status_code == 422
    )
    assert (
        e.client.post(
            e.path + "/commissions/" + id_ + "/payouts", json={"reference": "bank-abc"}
        ).status_code
        == 409
    )
    assert e.client.post(e.path + "/commissions/" + id_ + "/approve").status_code == 200
    assert (
        e.client.patch(e.path + "/commissions/" + id_, json={"amount": "1000"}).status_code == 409
    )
    assert (
        e.client.post(
            e.path + "/commissions/" + id_ + "/payouts", json={"reference": "bank-abc"}
        ).status_code
        == 200
    )
    assert e.client.delete(e.path + "/commissions/" + id_).status_code == 409


def test_expired_trial_preserves_reads_and_blocks_writes(commercial):
    e = commercial
    e.orgs["alpha"].trial_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    e.db.commit()
    assert create_invoice(e).status_code == 402
    assert e.client.get(e.path + "/invoices").status_code == 200
    assert e.client.get(e.path + "/billing").json()["read_only"] is True


def test_admin_authorization_and_sensitive_field_omission(commercial):
    e = commercial
    assert e.client.get("/api/v1/admin/users").status_code == 403
    response = e.client.get("/api/v1/admin/users", headers={"x-test-user": "platform"})
    assert response.status_code == 200, response.text
    assert all("password_hash" not in row for row in response.json()["items"])
    orgs = e.client.get("/api/v1/admin/organizations", headers={"x-test-user": "platform"}).json()
    assert all("settings_json" not in row for row in orgs["items"])
    assert (
        e.client.patch(
            "/api/v1/admin/users/" + e.users["platform"].id,
            headers={"x-test-user": "platform"},
            json={"is_active": False},
        ).status_code
        == 409
    )


def test_payment_signatures_require_exact_raw_bytes_and_fresh_timestamp():
    raw = b'{"id":"evt_test","type":"invoice.paid"}'
    secret = "test-signature-secret"
    timestamp = int(time.time())
    sig = hmac.new(
        secret.encode(), str(timestamp).encode() + b"." + raw, hashlib.sha256
    ).hexdigest()
    header = f"t={timestamp},v1={sig}"
    assert verify_stripe_signature(raw, header, secret)["id"] == "evt_test"
    with pytest.raises(HTTPException):
        verify_stripe_signature(raw + b" ", header, secret)
    with pytest.raises(HTTPException):
        verify_stripe_signature(raw, header, secret, now=timestamp + 301)
    with pytest.raises(HTTPException):
        verify_stripe_signature(raw, "", secret)
    chapa = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    assert verify_chapa_signature(raw, chapa, secret)["id"] == "evt_test"
    with pytest.raises(HTTPException):
        verify_chapa_signature(raw + b" ", chapa, secret)
    assert minor_units(Decimal("39.99")) == 3999
    with pytest.raises(HTTPException):
        minor_units(Decimal("39.999"))


def stripe_fixture(e):
    plan = e.db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == "professional"))
    plan.stripe_monthly_price_id = "price_professional"
    attempt = BillingCheckout(
        organization_id=e.orgs["alpha"].id,
        user_id=e.users["owner_a"].id,
        provider="stripe",
        plan_slug="professional",
        interval="monthly",
        amount=Decimal("39"),
        currency="USD",
        reference="mf-stripe-test",
        provider_id="cs_test",
        status="pending",
    )
    e.db.add(attempt)
    e.db.commit()
    timestamp = int(time.time())
    live = {
        "id": "sub_test",
        "livemode": False,
        "customer": "cus_test",
        "metadata": {
            "organization_id": e.orgs["alpha"].id,
            "checkout_reference": attempt.reference,
        },
        "status": "active",
        "items": {
            "data": [
                {
                    "quantity": 1,
                    "current_period_start": timestamp,
                    "current_period_end": timestamp + 30 * 86400,
                    "price": {
                        "id": plan.stripe_monthly_price_id,
                        "unit_amount": 3900,
                        "currency": "usd",
                        "recurring": {"interval": "month", "interval_count": 1},
                    },
                }
            ]
        },
        "latest_invoice": {
            "id": "in_test",
            "status": "paid",
            "paid": True,
            "amount_paid": 3900,
            "amount_due": 3900,
            "currency": "usd",
        },
    }
    event = {
        "id": "evt_test",
        "livemode": False,
        "type": "customer.subscription.updated",
        "created": timestamp,
        "data": {"object": {"id": "sub_test"}},
    }
    return live, event


def test_stripe_verified_event_and_replay_are_atomic(commercial, monkeypatch):
    e = commercial
    live, event = stripe_fixture(e)
    monkeypatch.setattr(StripeProvider, "subscription", lambda self, identifier: live)
    assert billing.apply_stripe_event(event, e.db)["received"]
    assert (
        e.orgs["alpha"].subscription_status == "active"
        and e.db.scalar(select(Subscription)).status == "active"
    )
    assert (
        billing.apply_stripe_event(event, e.db)["duplicate"]
        and len(e.db.scalars(select(BillingTransaction)).all()) == 1
    )
    live["status"] = "canceled"
    event["id"] = "evt_old"
    event["created"] -= 100
    billing.apply_stripe_event(event, e.db)
    assert e.orgs["alpha"].subscription_status == "canceled"


def test_stripe_amount_mismatch_does_not_grant_access(commercial, monkeypatch):
    e = commercial
    live, event = stripe_fixture(e)
    live["items"]["data"][0]["price"]["unit_amount"] = 1
    monkeypatch.setattr(StripeProvider, "subscription", lambda self, identifier: live)
    with pytest.raises(HTTPException):
        billing.apply_stripe_event(event, e.db)
    e.db.rollback()
    assert e.orgs["alpha"].subscription_status == "trialing" and not e.db.scalar(
        select(PaymentEvent)
    )


def test_chapa_verified_prepaid_period_and_duplicate_fulfillment(commercial, monkeypatch):
    e = commercial
    attempt = BillingCheckout(
        organization_id=e.orgs["alpha"].id,
        user_id=e.users["owner_a"].id,
        provider="chapa",
        plan_slug="professional",
        interval="monthly",
        amount=Decimal("39"),
        currency="USD",
        reference="mfchapa",
        provider_id="CHtest",
        status="pending",
    )
    e.db.add(attempt)
    e.db.commit()
    live = {
        "status": "SUCCESS",
        "merchant_reference": attempt.reference,
        "chapa_reference": attempt.provider_id,
        "currency": "USD",
        "amount": 3900,
    }
    event = {
        "mode": "test",
        "webhook_type": "payment",
        "event": "payment.success",
        "status": "success",
        "merchant_reference": attempt.reference,
        "chapa_reference": attempt.provider_id,
        "currency": "USD",
        "amount": "3900",
    }
    monkeypatch.setattr(ChapaProvider, "verify", lambda self, reference: live)
    billing.apply_chapa_event(event, "body1", e.db)
    end = e.orgs["alpha"].subscription_ends_at
    assert e.orgs["alpha"].subscription_status == "active"
    assert billing.apply_chapa_event(event, "body1", e.db)["duplicate"]
    assert billing.apply_chapa_event(event, "body2", e.db)["duplicate"]
    assert (
        e.orgs["alpha"].subscription_ends_at == end
        and len(e.db.scalars(select(BillingTransaction)).all()) == 1
    )


def test_chapa_value_mismatch_rejected(commercial, monkeypatch):
    e = commercial
    attempt = BillingCheckout(
        organization_id=e.orgs["alpha"].id,
        user_id=e.users["owner_a"].id,
        provider="chapa",
        plan_slug="professional",
        interval="monthly",
        amount=Decimal("39"),
        currency="USD",
        reference="mfchapa",
        provider_id="CHtest",
        status="pending",
    )
    e.db.add(attempt)
    e.db.commit()
    event = {
        "mode": "test",
        "webhook_type": "payment",
        "event": "payment.success",
        "status": "success",
        "merchant_reference": "mfchapa",
        "chapa_reference": "CHtest",
        "currency": "USD",
        "amount": "3900",
    }
    monkeypatch.setattr(
        ChapaProvider,
        "verify",
        lambda self, reference: {
            "status": "SUCCESS",
            "merchant_reference": "mfchapa",
            "chapa_reference": "CHtest",
            "currency": "USD",
            "amount": 1,
        },
    )
    with pytest.raises(HTTPException):
        billing.apply_chapa_event(event, "hash", e.db)
    e.db.rollback()
    assert e.orgs["alpha"].subscription_status == "trialing"


def test_calendar_billing_period_handles_month_end():
    assert billing.add_period(
        datetime(2026, 1, 31, 12, 0, tzinfo=timezone.utc), "monthly"
    ) == datetime(2026, 2, 28, 12, 0, tzinfo=timezone.utc)


def active_chapa_fixture(e, interval="monthly"):
    org = e.orgs["alpha"]
    end = datetime.now(timezone.utc) + timedelta(days=45)
    org.plan_slug, org.subscription_status, org.subscription_ends_at = "professional", "active", end
    sub = Subscription(
        organization_id=org.id,
        provider="chapa",
        plan_slug="professional",
        status="active",
        interval=interval,
        currency="USD",
        unit_amount=Decimal("468" if interval == "annual" else "39"),
        current_period_start=datetime.now(timezone.utc),
        current_period_end=end,
        cancel_at_period_end=True,
    )
    e.db.add(sub)
    e.db.commit()
    return sub, end


def chapa_event_fixture(e, plan_slug="professional", interval="monthly"):
    amount = Decimal("468" if interval == "annual" else ("15" if plan_slug == "starter" else "39"))
    attempt = BillingCheckout(
        organization_id=e.orgs["alpha"].id,
        user_id=e.users["owner_a"].id,
        provider="chapa",
        plan_slug=plan_slug,
        interval=interval,
        amount=amount,
        currency="USD",
        reference="mf-delayed-chapa",
        provider_id="CHdelayed",
        status="pending",
        created_at=datetime.now(timezone.utc) - timedelta(days=2),
    )
    e.db.add(attempt)
    e.db.commit()
    live = {
        "status": "SUCCESS",
        "merchant_reference": attempt.reference,
        "chapa_reference": attempt.provider_id,
        "currency": attempt.currency,
        "amount": minor_units(attempt.amount),
    }
    event = {
        "mode": "test",
        "webhook_type": "payment",
        "event": "payment.success",
        "status": "success",
        "merchant_reference": attempt.reference,
        "chapa_reference": attempt.provider_id,
        "currency": attempt.currency,
        "amount": str(minor_units(attempt.amount)),
    }
    return attempt, live, event


def test_active_chapa_checkout_blocks_provider_switch_but_allows_matching_renewal(
    commercial, monkeypatch
):
    e = commercial
    sub, end = active_chapa_fixture(e)
    monkeypatch.setattr(
        billing,
        "provider_status",
        lambda: {"stripe": {"configured": True}, "chapa": {"configured": True}},
    )
    initialized = []

    def stripe_must_not_initialize(*args, **kwargs):
        pytest.fail("An active prepaid period must be protected before contacting Stripe")

    monkeypatch.setattr(StripeProvider, "initialize", stripe_must_not_initialize)

    def initialize_chapa(self, attempt, plan, user, subscription):
        initialized.append(attempt.reference)
        return SimpleNamespace(
            url="https://checkout.chapa.global/CHrenewal", provider_id="CHrenewal"
        )

    monkeypatch.setattr(ChapaProvider, "initialize", initialize_chapa)
    selection = {"plan_slug": "professional", "interval": "monthly", "provider": "stripe"}
    response = e.client.post(e.path + "/billing/checkout", json=selection)
    assert response.status_code == 409 and "active Chapa prepaid access" in response.text
    assert not e.db.scalar(select(BillingCheckout)) and sub.provider == "chapa"
    selection["provider"] = "chapa"
    response = e.client.post(e.path + "/billing/checkout", json=selection)
    assert response.status_code == 200, response.text
    assert (
        response.json()["url"] == "https://checkout.chapa.global/CHrenewal"
        and len(initialized) == 1
    )
    assert aware(e.orgs["alpha"].subscription_ends_at) == end


def test_delayed_stripe_cannot_replace_active_prepaid_but_can_start_after_expiry(
    commercial, monkeypatch
):
    e = commercial
    live, event = stripe_fixture(e)
    sub, end = active_chapa_fixture(e)
    monkeypatch.setattr(StripeProvider, "subscription", lambda self, identifier: live)
    with pytest.raises(HTTPException) as rejected:
        billing.apply_stripe_event(event, e.db)
    assert rejected.value.status_code == 409
    e.db.rollback()
    assert sub.provider == "chapa" and aware(e.orgs["alpha"].subscription_ends_at) == end
    assert not e.db.scalar(select(BillingTransaction)) and not e.db.scalar(select(PaymentEvent))
    expired = datetime.now(timezone.utc) - timedelta(seconds=1)
    sub.current_period_end = e.orgs["alpha"].subscription_ends_at = expired
    e.db.commit()
    assert billing.apply_stripe_event(event, e.db)["received"]
    assert sub.provider == "stripe" and sub.external_subscription_id == "sub_test"
    assert billing.apply_stripe_event(event, e.db)["duplicate"]
    assert len(e.db.scalars(select(BillingTransaction)).all()) == 1


@pytest.mark.parametrize(
    ("old_plan", "old_interval"), [("starter", "monthly"), ("professional", "annual")]
)
def test_delayed_chapa_payment_cannot_replace_current_prepaid_selection(
    commercial, monkeypatch, old_plan, old_interval
):
    e = commercial
    sub, end = active_chapa_fixture(e)
    attempt, live, event = chapa_event_fixture(e, old_plan, old_interval)
    monkeypatch.setattr(ChapaProvider, "verify", lambda self, reference: live)
    with pytest.raises(HTTPException) as rejected:
        billing.apply_chapa_event(event, "delayed-body", e.db)
    assert rejected.value.status_code == 409
    e.db.rollback()
    assert sub.plan_slug == "professional" and sub.interval == "monthly"
    assert (
        aware(sub.current_period_end) == end and aware(e.orgs["alpha"].subscription_ends_at) == end
    )
    assert attempt.status == "pending" and not e.db.scalar(select(BillingTransaction))
    assert not e.db.scalar(select(PaymentEvent))


@pytest.mark.parametrize("interval", ["monthly", "annual"])
def test_matching_chapa_renewal_extends_paid_time_only_once(commercial, monkeypatch, interval):
    e = commercial
    sub, end = active_chapa_fixture(e, interval)
    attempt, live, event = chapa_event_fixture(e, interval=interval)
    monkeypatch.setattr(ChapaProvider, "verify", lambda self, reference: live)
    assert billing.apply_chapa_event(event, "renewal-body", e.db)["received"]
    expected = billing.add_period(end, interval)
    assert (
        aware(sub.current_period_end) == expected
        and aware(e.orgs["alpha"].subscription_ends_at) == expected
    )
    assert billing.apply_chapa_event(event, "renewal-body", e.db)["duplicate"]
    # A fulfilled old payment stays a duplicate even after a later reviewed plan
    # change. It must not be treated as a newly conflicting paid transaction.
    sub.plan_slug = e.orgs["alpha"].plan_slug = "business"
    e.db.commit()
    assert billing.apply_chapa_event(event, "different-delivery-body", e.db)["duplicate"]
    assert sub.plan_slug == "business" and aware(sub.current_period_end) == expected
    assert len(e.db.scalars(select(BillingTransaction)).all()) == 1
