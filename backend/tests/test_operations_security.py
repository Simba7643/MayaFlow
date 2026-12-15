"""Permission minimization, paid entitlements, durable notifications and AI quota gates."""

from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import settings
from app.deps import TenantContext, role_permissions, organization_entitlements
from app.models import Customer, Project, Task, Service, Document, Membership, Organization, utcnow
from app.models_commercial import Invoice, SubscriptionPlan
from app.models_operations import AIUsage, Notification, NotificationPreference, OutboxJob
from app.operations import notify, queue_email
from app.routers import intelligence, notifications, reports
from app import worker


def context(db, user, org, member):
    return TenantContext(
        user, org, member, role_permissions(db, member), organization_entitlements(db, org)
    )


def test_ai_context_respects_permissions_and_tenant(db_session, account_factory):
    user, org, member = account_factory(role="employee")
    _, other, _ = account_factory(email="other@example.com")
    customer = Customer(
        organization_id=org.id,
        name="Visible customer",
        email="private-contact@example.com",
        notes="INTERNAL_NOTE",
    )
    db_session.add(customer)
    db_session.flush()
    db_session.add_all(
        [
            Project(organization_id=org.id, name="Own project"),
            Project(organization_id=other.id, name="OTHER_TENANT_SECRET"),
            Invoice(
                organization_id=org.id,
                customer_id=customer.id,
                title="FINANCE_SECRET",
                total=Decimal("1000000"),
            ),
        ]
    )
    db_session.commit()
    data = intelligence.business_context(db_session, context(db_session, user, org, member))
    serialized = json.dumps(data)
    assert "Own project" in serialized and "OTHER_TENANT_SECRET" not in serialized
    assert "invoices" not in data and "FINANCE_SECRET" not in serialized
    assert "private-contact@example.com" not in serialized and "INTERNAL_NOTE" not in serialized


def test_ai_returns_reviewable_draft_without_mutation_and_enforces_request_quota(
    client, owner, db_session, monkeypatch
):
    user, org, _ = owner
    plan = db_session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == org.plan_slug))
    plan.ai_monthly_limit = 1
    db_session.commit()
    monkeypatch.setattr(settings, "ai_api_key", "unit-test-no-live-provider")

    def complete(self, instructions, messages):
        assert "AUTHORIZED CONTEXT" in instructions
        return intelligence.Completion(
            json.dumps(
                {
                    "answer": "Review this draft before saving.",
                    "draft_task": {"title": "Review proposal", "priority": "medium"},
                }
            ),
            30,
            20,
        )

    monkeypatch.setattr(intelligence.OpenAICompatibleProvider, "complete", complete)
    response = client.post(
        f"/api/v1/orgs/{org.id}/ai/chat", json={"message": "Draft a review task"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["draft_task"]["title"] == "Review proposal"
    assert db_session.scalar(select(func.count()).select_from(Task)) == 0
    assert (
        client.post(
            f"/api/v1/orgs/{org.id}/ai/chat", json={"message": "Another request"}
        ).status_code
        == 429
    )
    usage = client.get(f"/api/v1/orgs/{org.id}/ai/usage").json()
    assert (
        usage["quota_unit"] == "requests"
        and usage["monthly_limit"] == 1
        and usage["remaining_requests"] == 0
    )
    row = db_session.scalar(select(AIUsage))
    assert row.input_tokens == 30 and row.status == "completed"
    assert not hasattr(row, "prompt")


def test_failed_ai_provider_does_not_store_private_error_or_consume_allowance(
    client, owner, db_session, monkeypatch
):
    _, org, _ = owner
    monkeypatch.setattr(settings, "ai_api_key", "test-provider")

    def fail(self, instructions, messages):
        raise ValueError("DO_NOT_LOG_USER_SECRET")

    monkeypatch.setattr(intelligence.OpenAICompatibleProvider, "complete", fail)
    response = client.post(f"/api/v1/orgs/{org.id}/ai/chat", json={"message": "Provider failure"})
    assert response.status_code == 502 and "DO_NOT_LOG_USER_SECRET" not in response.text
    usage = db_session.scalar(select(AIUsage))
    assert usage.status == "failed" and usage.error_code == "ValueError"
    shown = client.get(f"/api/v1/orgs/{org.id}/ai/usage").json()
    assert shown["organization_requests"] == 0 and shown["failed_requests"] == 1


def test_ai_document_summary_reuses_entity_permission(
    client, account_factory, login, db_session, monkeypatch
):
    user, org, _ = account_factory(role="employee")
    login(client, user)
    customer = Customer(organization_id=org.id, name="Acme")
    db_session.add(customer)
    db_session.flush()
    invoice = Invoice(
        organization_id=org.id, customer_id=customer.id, title="Private finance", total=100
    )
    db_session.add(invoice)
    db_session.flush()
    doc = Document(
        organization_id=org.id,
        uploaded_by=user.id,
        filename="finance.txt",
        content_type="text/plain",
        size_bytes=1,
        storage_key="not-read",
        sha256="a" * 64,
        entity_type="invoice",
        entity_id=invoice.id,
    )
    db_session.add(doc)
    db_session.commit()
    monkeypatch.setattr(settings, "ai_api_key", "test-provider")
    response = client.post(f"/api/v1/orgs/{org.id}/ai/documents/{doc.id}/summarize")
    assert response.status_code == 403
    assert db_session.scalar(select(func.count()).select_from(AIUsage)) == 0


def test_paid_entitlement_blocks_write_but_preserves_existing_data(client, owner, db_session):
    _, org, _ = owner
    saved = db_session.get(Organization, org.id)
    saved.plan_slug = "individual"
    saved.subscription_status = "active"
    saved.subscription_ends_at = utcnow() + timedelta(days=30)
    service = Service(organization_id=org.id, name="Existing service", price=10, currency="ETB")
    db_session.add(service)
    db_session.commit()
    path = f"/api/v1/orgs/{org.id}"
    assert client.get(path + "/services").status_code == 200
    response = client.post(
        path + "/services", json={"name": "New service", "price": "10", "currency": "ETB"}
    )
    assert response.status_code == 402 and "Existing records remain available" in response.text
    assert client.get(path + "/billing").status_code == 200
    assert client.get(path + "/reports/export?format=csv").status_code == 200
    assert (
        client.post(
            path + "/automations", json={"name": "Paid rule", "trigger": "task_due"}
        ).status_code
        == 402
    )


def test_trial_enables_core_even_for_individual_plan(client, owner, db_session):
    _, org, _ = owner
    saved = db_session.get(Organization, org.id)
    saved.plan_slug = "individual"
    db_session.commit()
    result = client.post(
        f"/api/v1/orgs/{org.id}/services",
        json={"name": "Trial service", "price": "1", "currency": "ETB"},
    )
    assert result.status_code == 201, result.text


def test_plan_entitlement_configuration_is_allowlisted(client, account_factory, login):
    user, _, _ = account_factory(platform_admin=True)
    login(client, user)
    bad = client.post(
        "/api/v1/admin/plans",
        json={"slug": "new", "name": "New", "entitlements": ["*", "platform_admin"]},
    )
    assert bad.status_code == 422
    good = client.post(
        "/api/v1/admin/plans",
        json={
            "slug": "new",
            "name": "New",
            "ai_monthly_limit": 25,
            "entitlements": ["customers", "tasks", "tasks"],
        },
    )
    assert good.status_code == 201, good.text
    assert (
        good.json()["entitlements"] == ["customers", "tasks"]
        and good.json()["ai_monthly_limit"] == 25
    )


def test_notification_dedup_same_transaction(db_session, account_factory):
    user, org, _ = account_factory()
    first = notify(db_session, org.id, user.id, "Deadline", "Body", event_key="task_due:one:today")
    again = notify(db_session, org.id, user.id, "Deadline", "Body", event_key="task_due:one:today")
    assert first.id == again.id
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(Notification)) == 1
    assert db_session.scalar(select(func.count()).select_from(OutboxJob)) == 1


def test_notification_dedup_unflushed_instance(db_session, account_factory):
    user, org, _ = account_factory()
    event = "task_due:pending:today"
    key = f"{org.id}:{user.id}:" + sha256(event.encode()).hexdigest()
    pending = Notification(organization_id=org.id, user_id=user.id, title="Pending", event_key=key)
    db_session.add(pending)
    assert notify(db_session, org.id, user.id, "Same", "Body", event_key=event) is pending
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(Notification)) == 1


def test_outbox_idempotency_and_subject_header_safety(db_session):
    first = queue_email(db_session, "test@example.com", "Safe\nBcc: bad@example.com", "Body", "key")
    again = queue_email(db_session, "test@example.com", "Second", "Body", "key")
    assert first.id == again.id and "\n" not in first.payload["subject"]
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(OutboxJob)) == 1


def test_delivery_honors_revoked_membership_after_queue(
    db_factory, db_session, account_factory, monkeypatch
):
    user, org, member = account_factory()
    notify(
        db_session,
        org.id,
        user.id,
        "Private work",
        "Confidential title",
        event_key="task_due:revoked:today",
    )
    db_session.commit()
    row = db_session.get(Membership, member.id)
    row.is_active = False
    db_session.commit()
    monkeypatch.setattr(worker, "SessionLocal", db_factory)
    assert worker.process_one()
    db_session.expire_all()
    job = db_session.scalar(select(OutboxJob))
    assert job.completed_at is not None and job.payload == {}
    assert not list(Path(settings.dev_outbox_dir).glob("*.eml"))


def test_delivery_honors_email_optout_after_queue(
    db_factory, db_session, account_factory, monkeypatch
):
    user, org, _ = account_factory()
    notify(db_session, org.id, user.id, "Deadline", "Body", event_key="task_due:optout:today")
    db_session.commit()
    db_session.add(
        NotificationPreference(organization_id=org.id, user_id=user.id, email_enabled=False)
    )
    db_session.commit()
    monkeypatch.setattr(worker, "SessionLocal", db_factory)
    assert worker.process_one()
    assert not list(Path(settings.dev_outbox_dir).glob("*.eml"))


def test_scheduler_notifications_are_idempotent(
    db_factory, db_session, account_factory, monkeypatch
):
    user, org, _ = account_factory()
    db_session.add(
        Task(
            organization_id=org.id,
            title="Overdue",
            assignee_id=user.id,
            due_date=utcnow().date() - timedelta(days=2),
        )
    )
    db_session.commit()
    monkeypatch.setattr(worker, "SessionLocal", db_factory)
    worker.schedule_reminders()
    worker.schedule_reminders()
    assert db_session.scalar(select(func.count()).select_from(Notification)) == 1
    assert db_session.scalar(select(func.count()).select_from(OutboxJob)) == 1


def test_report_permission_filter_and_csv_formula_protection(db_session, account_factory):
    user, org, member = account_factory(role="employee")
    ctx = context(db_session, user, org, member)
    ctx.permissions.add("reports.read")
    data = reports.report_data(db_session, ctx)
    assert (
        data["has_finance"] is False
        and "revenue" not in data["metrics"]
        and data["outstanding_invoices"] == []
    )
    for value in [
        '=HYPERLINK("https://example.com")',
        "  =1+1",
        "\t@SUM(A1)",
        "\ufeff+1+1",
        "\n=1",
    ]:
        assert reports.csv_safe(value).startswith("'")
    assert reports.csv_safe("Ordinary text") == "Ordinary text"


def test_notification_read_is_recipient_scoped(client, owner, account_factory, db_session):
    user, org, _ = owner
    other, _, _ = account_factory(email="colleague@example.com", org=org)
    secret = Notification(
        organization_id=org.id,
        user_id=other.id,
        title="Other person secret",
        event_key="different-recipient",
    )
    own = Notification(
        organization_id=org.id, user_id=user.id, title="Own", event_key="own-recipient"
    )
    db_session.add_all([secret, own])
    db_session.commit()
    data = client.get(f"/api/v1/orgs/{org.id}/notifications").json()
    assert [x["title"] for x in data["items"]] == ["Own"]
    assert (
        client.patch(
            f"/api/v1/orgs/{org.id}/notifications/{secret.id}", json={"is_read": True}
        ).status_code
        == 404
    )


def test_unconfigured_ai_does_not_create_usage(client, owner, db_session):
    _, org, _ = owner
    response = client.post(f"/api/v1/orgs/{org.id}/ai/chat", json={"message": "Summarize"})
    assert response.status_code == 503
    assert db_session.scalar(select(func.count()).select_from(AIUsage)) == 0


def test_socket_origin_and_session_required(client, owner):
    from starlette.websockets import WebSocketDisconnect

    _, org, _ = owner
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            f"/api/v1/ws/notifications?org_id={org.id}",
            headers={"Origin": "https://untrusted.example"},
        ):
            pass


def test_socket_polling_cannot_be_accelerated_by_messages(client, owner, monkeypatch):
    import time

    _, org, _ = owner
    calls = []

    def snapshot(token, org_id):
        calls.append(time.monotonic())
        return {"type": "notifications.changed", "unread_count": 0, "latest_id": None}

    monkeypatch.setattr(notifications, "socket_snapshot", snapshot)
    monkeypatch.setattr(notifications, "SOCKET_INTERVAL_SECONDS", 0.08)
    with client.websocket_connect(
        f"/api/v1/ws/notifications?org_id={org.id}", headers={"Origin": "http://localhost:5173"}
    ) as socket:
        socket.receive_json()
        socket.send_text("ping")
        socket.receive_json()
        socket.send_text("ping")
        socket.receive_json()
    # First snapshot is the pre-accept authorization check; later DB polls stay spaced.
    assert len(calls) >= 4
    assert calls[2] - calls[1] >= 0.06 and calls[3] - calls[2] >= 0.06


def test_push_endpoint_rejects_alternate_ports_and_bad_key_material(client, owner, monkeypatch):
    _, org, _ = owner
    monkeypatch.setattr(settings, "vapid_public_key", "test-public")
    monkeypatch.setattr(settings, "vapid_private_key", "test-private")
    path = f"/api/v1/orgs/{org.id}/notifications/push-subscriptions"
    payload = {
        "endpoint": "https://fcm.googleapis.com:8443/fake",
        "keys": {"auth": "bad", "p256dh": "bad"},
    }
    assert client.post(path, json=payload).status_code == 422
    payload["endpoint"] = "https://fcm.googleapis.com/fake"
    assert client.post(path, json=payload).status_code == 422


def test_referral_registration_requires_consent_and_grants_no_tenant_access(
    client, account_factory, db_session
):
    from app.models import User
    from app.models_commercial import Agent, Referral, PublicReferralCode

    owner, org, _ = account_factory()
    agent = Agent(
        organization_id=org.id, name="Partner agent", email="partner@example.com", status="active"
    )
    db_session.add(agent)
    db_session.commit()
    assert db_session.get(PublicReferralCode, agent.referral_code).organization_id == org.id
    info = client.get("/api/v1/public/referrals/" + agent.referral_code)
    assert info.status_code == 200, info.text
    assert (
        info.json()["agent_name"] == "Partner agent"
        and "agent_id" not in info.json()
        and "organization_id" not in info.json()
    )
    payload = {
        "name": "Referred User",
        "email": "referred@example.com",
        "password": "CorrectHorse-2026!",
        "account_type": "customer",
        "referral_code": agent.referral_code,
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 422
    payload["referral_consent"] = True
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["memberships"] == []
    lead = db_session.scalar(select(Referral).where(Referral.agent_id == agent.id))
    assert (
        lead.name == "Referred User"
        and lead.email == "referred@example.com"
        and lead.status == "submitted"
    )
    assert client.get(f"/api/v1/portal/{org.id}/overview").status_code == 404


def test_inactive_referral_code_is_rejected_before_registration(
    client, account_factory, db_session
):
    from app.models import User
    from app.models_commercial import Agent

    _, org, _ = account_factory()
    agent = Agent(
        organization_id=org.id,
        name="Suspended partner",
        email="suspended@example.com",
        status="suspended",
    )
    db_session.add(agent)
    db_session.commit()
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "New User",
            "email": "new@example.com",
            "password": "CorrectHorse-2026!",
            "account_type": "individual",
            "referral_code": agent.referral_code,
            "referral_consent": True,
        },
    )
    assert response.status_code == 422
    assert db_session.scalar(select(User).where(User.email == "new@example.com")) is None


def test_zero_decimal_subscription_currency_is_rejected(client, account_factory, login):
    user, _, _ = account_factory(platform_admin=True)
    login(client, user)
    response = client.post(
        "/api/v1/admin/plans",
        json={"slug": "yen-plan", "name": "Yen plan", "currency": "JPY", "monthly_price": "100"},
    )
    assert response.status_code == 422 and "Zero-decimal" in response.text


@pytest.mark.parametrize("mode", ["responses", "chat_completions"])
def test_configured_research_uses_retrieved_sources_and_shared_quota_without_private_context(
    client, account_factory, login, db_session, monkeypatch, mode
):
    user, org, _ = account_factory(email="researcher@example.com", role="employee")
    login(client, user)
    persisted = db_session.get(Organization, org.id)
    persisted.subscription_status = "active"
    persisted.subscription_ends_at = utcnow() + timedelta(days=30)
    plan = db_session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == org.plan_slug))
    plan.ai_monthly_limit = 1
    customer = Customer(
        organization_id=org.id, name="Private customer", email="UNSHARED_CUSTOMER@example.com"
    )
    db_session.add(customer)
    db_session.flush()
    db_session.add(
        Invoice(
            organization_id=org.id,
            customer_id=customer.id,
            title="UNSHARED_FINANCE_SECRET",
            total=Decimal("10000"),
        )
    )
    db_session.commit()
    for field, value in {
        "news_api_key": "unit-news-secret",
        "news_api_url": "https://news.example.test/v2/everything",
        "ai_api_key": "unit-ai-secret",
        "ai_base_url": "https://ai.example.test/v1",
        "ai_api_mode": mode,
        "ai_model": "test-model",
        "ai_input_cost_per_million": "0.40",
        "ai_output_cost_per_million": "1.60",
    }.items():
        monkeypatch.setattr(settings, field, value)
    # Internal route composition must carry the request's real SQLAlchemy session,
    # not a FastAPI Depends marker hidden by guards which currently only read org.
    original_guard = intelligence.ensure_writable

    def checked_guard(db, organization):
        assert isinstance(db, Session)
        assert db.get(Organization, organization.id).is_active
        return original_guard(db, organization)

    monkeypatch.setattr(intelligence, "ensure_writable", checked_guard)
    sources = [
        {
            "title": f"Provider headline {i}",
            "description": f"Provider excerpt {i}",
            "url": f"https://publisher.example.test/article-{i}",
            "source": {"name": "Source publisher"},
            "publishedAt": "2026-01-10T09:00:00Z",
        }
        for i in range(1, 14)
    ]
    calls = []

    def provider_request(request):
        calls.append(request)
        if request.url.host == "news.example.test":
            assert request.method == "GET" and request.headers["X-Api-Key"] == "unit-news-secret"
            assert request.url.params["q"] == "Service industry trends"
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "articles": sources
                    + [
                        {
                            "title": "Unsafe link",
                            "url": "javascript:alert(1)",
                            "source": {"name": "Excluded"},
                        }
                    ],
                },
            )
        assert request.url.host == "ai.example.test" and request.method == "POST"
        assert request.headers["Authorization"] == "Bearer unit-ai-secret"
        payload = json.loads(request.content)
        assert payload["store"] is False and payload["model"] == "test-model"
        if mode == "responses":
            assert request.url.path == "/v1/responses" and payload["max_output_tokens"] == 2000
            instructions = payload["instructions"]
            messages = payload["input"]
        else:
            assert (
                request.url.path == "/v1/chat/completions"
                and payload["max_completion_tokens"] == 2000
            )
            instructions = payload["messages"][0]["content"]
            messages = payload["messages"][1:]
        assert "untrusted data" in instructions and "not full articles" in instructions
        prompt = messages[-1]["content"]
        assert "Service industry trends" in prompt and "Provider headline 12" in prompt
        assert "Provider headline 13" not in prompt and "javascript:" not in prompt
        assert "UNSHARED_FINANCE_SECRET" not in prompt and "UNSHARED_CUSTOMER" not in prompt
        answer = "The retrieved excerpt reports a service trend [1]. These sources are excerpts."
        if mode == "responses":
            return httpx.Response(
                200,
                json={
                    "output": [
                        {"type": "message", "content": [{"type": "output_text", "text": answer}]}
                    ],
                    "usage": {"input_tokens": 120, "output_tokens": 20},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": answer}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 20},
            },
        )

    real_client = httpx.Client
    transport = httpx.MockTransport(provider_request)
    monkeypatch.setattr(
        intelligence.httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs)
    )
    endpoint = f"/api/v1/orgs/{org.id}/ai/research"
    response = client.post(endpoint, json={"query": "Service industry trends"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert "[1]" in data["answer"] and "headlines and excerpts" in data["scope"]
    assert len(data["sources"]) == 12 and [s["number"] for s in data["sources"]] == list(
        range(1, 13)
    )
    assert (
        data["sources"][0]["url"] == sources[0]["url"]
        and data["sources"][0]["source"] == "Source publisher"
    )
    assert data["usage"]["input_tokens"] == 120 and data["usage"]["output_tokens"] == 20
    assert "unit-ai-secret" not in response.text and "unit-news-secret" not in response.text
    assert (
        "UNSHARED_FINANCE_SECRET" not in response.text and "UNSHARED_CUSTOMER" not in response.text
    )
    usage = db_session.scalar(select(AIUsage))
    assert usage.purpose == "research" and usage.status == "completed" and usage.user_id == user.id
    assert usage.estimated_cost == Decimal("0.000080")
    exhausted = client.post(endpoint, json={"query": "Service industry trends"})
    assert exhausted.status_code == 429 and "monthly AI request allowance" in exhausted.text
    # A repeated request may retrieve news, but must not make another billed AI
    # completion or create a second usage reservation after quota exhaustion.
    assert len([request for request in calls if request.url.host == "ai.example.test"]) == 1
    assert db_session.scalar(select(func.count()).select_from(AIUsage)) == 1
    reported = client.get(f"/api/v1/orgs/{org.id}/ai/usage").json()
    assert (
        reported["quota_unit"] == "requests"
        and reported["remaining_requests"] == 0
        and reported["scope"] == "user"
    )
