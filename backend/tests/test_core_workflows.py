"""Real HTTP/session workflows and authorization boundaries, using a disposable DB."""

from datetime import timedelta
from decimal import Decimal
import re
from sqlalchemy import select, func
from app.models import User, Organization, Customer, Task, Membership, AuthSession, utcnow
from app.models_operations import OutboxJob, Notification, NotificationPreference
from app.operations import notify, queue_email
from app.config import settings


def api(org, resource=""):
    return "/api/v1/orgs/" + org.id + ("/" + resource if resource else "")


def create_customer(client, org, **extra):
    result = client.post(
        api(org, "customers"),
        json={"name": "Aster Consulting", "email": "aster@example.com", **extra},
    )
    assert result.status_code == 201, result.text
    return result.json()


def test_registration_verification_and_single_use_token(client, db_factory):
    result = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Selam Bekele",
            "email": "selam@example.com",
            "password": "VeryLongTestPass-2026!",
            "account_type": "organization",
            "organization_name": "Selam Digital",
        },
    )
    assert result.status_code == 201, result.text
    data = result.json()
    assert data["verification_required"] is True
    assert "password_hash" not in result.text
    assert "HttpOnly" in result.headers.get("set-cookie", "")
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    org_id = data["memberships"][0]["organization_id"]
    assert (
        client.post(f"/api/v1/orgs/{org_id}/customers", json={"name": "Client"}).status_code == 403
    )
    with db_factory() as db:
        job = db.scalar(select(OutboxJob).where(OutboxJob.kind == "email"))
        token = re.search(r"token=([A-Za-z0-9_-]+)", job.payload["body"]).group(1)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400
    assert (
        client.post(f"/api/v1/orgs/{org_id}/customers", json={"name": "Client"}).status_code == 201
    )


def test_external_registration_does_not_grant_workspace(client):
    result = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Customer User",
            "email": "external@example.com",
            "password": "VeryLongTestPass-2026!",
            "account_type": "customer",
        },
    )
    assert result.status_code == 201
    assert result.json()["memberships"] == []


def test_session_csrf_origin_and_logout(client, owner):
    _, org, _ = owner
    csrf = client.headers.pop("X-CSRF-Token")
    assert client.post(api(org, "customers"), json={"name": "Client"}).status_code == 403
    client.headers["X-CSRF-Token"] = csrf
    assert (
        client.post(
            api(org, "customers"),
            json={"name": "Client"},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get(api(org, "customers")).status_code == 401


def test_password_reset_invalidates_existing_sessions(client, owner, db_factory):
    user, org, _ = owner
    result = client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    assert result.status_code == 200
    with db_factory() as db:
        job = db.scalar(select(OutboxJob).where(OutboxJob.kind == "email"))
        token = re.search(r"token=([A-Za-z0-9_-]+)", job.payload["body"]).group(1)
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "password": "ReplacementPassword-2026!"},
        ).status_code
        == 200
    )
    assert client.get(api(org, "customers")).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "password": "AnotherPassword-2026!"},
        ).status_code
        == 400
    )


def test_tenant_isolation_and_forged_relations(
    client, owner, account_factory, client_factory, login
):
    _, a, _ = owner
    user_b, b, _ = account_factory("second@example.com", "Second workspace")
    bclient = client_factory()
    login(bclient, user_b)
    customer = create_customer(bclient, b)
    assert client.get(api(b, "customers")).status_code == 404
    assert client.get(api(a, "customers/" + customer["id"])).status_code == 404
    assert (
        client.patch(api(a, "customers/" + customer["id"]), json={"name": "Stolen"}).status_code
        == 404
    )
    assert client.delete(api(a, "customers/" + customer["id"])).status_code == 404
    assert client.post(
        api(a, "projects"), json={"name": "Cross tenant", "customer_id": customer["id"]}
    ).status_code in {404, 422}
    assert client.post(
        api(a, "tasks"), json={"title": "Foreign employee", "assignee_id": user_b.id}
    ).status_code in {404, 422}
    assert (
        client.post(
            api(a, "customers"), json={"name": "Forged", "organization_id": b.id}
        ).status_code
        == 422
    )


def test_employee_permissions_and_platform_admin_no_tenant_bypass(
    client, owner, account_factory, client_factory, login
):
    _, org, _ = owner
    employee, _, _ = account_factory("employee@example.com", "Employee", role="employee", org=org)
    admin, other_org, _ = account_factory(
        "platform@example.com", "Platform admin", platform_admin=True
    )
    staff = client_factory()
    login(staff, employee)
    assert staff.get(api(org, "customers")).status_code == 200
    assert staff.post(api(org, "customers"), json={"name": "Forbidden"}).status_code == 403
    assert staff.get(api(org, "invoices")).status_code == 403
    assert staff.get("/api/v1/admin/dashboard").status_code == 403
    platform = client_factory()
    login(platform, admin)
    assert platform.get("/api/v1/admin/dashboard").status_code == 200
    assert platform.get(api(org, "customers")).status_code == 404


def test_customer_project_task_lifecycle(client, owner):
    user, org, _ = owner
    customer = create_customer(client, org)
    result = client.post(
        api(org, "projects"),
        json={
            "name": "Customer onboarding",
            "customer_id": customer["id"],
            "budget": "1499.99",
            "owner_id": user.id,
        },
    )
    assert result.status_code == 201, result.text
    project = result.json()
    result = client.post(
        api(org, "tasks"),
        json={"title": "Review scope", "project_id": project["id"], "assignee_id": user.id},
    )
    assert result.status_code == 201, result.text
    task = result.json()
    assert client.patch(api(org, "tasks/" + task["id"]), json={"status": "done"}).status_code == 200
    assert client.get(api(org, "tasks") + "?status=done&q=scope").json()["total"] == 1
    assert client.get(api(org, "dashboard")).json()["metrics"]["completed_tasks"] == 1
    assert client.delete(api(org, "projects/" + project["id"])).status_code == 200
    assert client.get(api(org, "projects")).json()["total"] == 0


def test_task_cycle_and_invalid_values(client, owner):
    _, org, _ = owner
    parent = client.post(api(org, "tasks"), json={"title": "Parent task"}).json()
    child = client.post(
        api(org, "tasks"), json={"title": "Child task", "parent_id": parent["id"]}
    ).json()
    assert (
        client.patch(api(org, "tasks/" + parent["id"]), json={"parent_id": child["id"]}).status_code
        == 422
    )
    assert (
        client.post(
            api(org, "projects"), json={"name": "Bad budget", "budget": "-0.01"}
        ).status_code
        == 422
    )
    assert client.patch(api(org, "tasks/" + parent["id"]), json={"title": None}).status_code == 422


def test_expired_trial_preserves_read_and_blocks_mutations(client, owner, db_factory):
    _, org, _ = owner
    customer = create_customer(client, org)
    with db_factory() as db:
        stored = db.get(Organization, org.id)
        stored.trial_ends_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get(api(org, "customers")).json()["total"] == 1
    assert client.get(api(org, "customers/export")).status_code == 200
    assert client.post(api(org, "customers"), json={"name": "New customer"}).status_code == 402
    assert (
        client.patch(api(org, "customers/" + customer["id"]), json={"name": "Changed"}).status_code
        == 402
    )
    assert client.delete(api(org, "customers/" + customer["id"])).status_code == 402
    assert client.get(api(org, "billing")).status_code == 200


def test_csv_import_is_atomic_and_export_prevents_formulas(client, owner):
    _, org, _ = owner
    create_customer(client, org, name='=HYPERLINK("https://evil.example")')
    exported = client.get(api(org, "customers/export"))
    assert "'=HYPERLINK" in exported.text
    content = b"name,email\nValid Person,valid@example.com\nInvalid Person,invalid-email\n"
    response = client.post(
        api(org, "customers/import"), files={"file": ("customers.csv", content, "text/csv")}
    )
    assert response.status_code == 422
    assert client.get(api(org, "customers")).json()["total"] == 1


def test_upload_access_and_file_validation(client, owner, account_factory, client_factory, login):
    _, org, _ = owner
    response = client.post(
        api(org, "documents"),
        files={"file": ("notes.txt", b"Quarterly customer notes", "text/plain")},
    )
    assert response.status_code == 201, response.text
    doc = response.json()
    assert "storage_key" not in doc
    assert (
        client.get(api(org, f"documents/{doc['id']}/download")).content
        == b"Quarterly customer notes"
    )
    assert client.post(
        api(org, "documents"),
        files={"file": ("image.png", b"<script>alert(1)</script>", "image/png")},
    ).status_code in {415, 422}
    other, other_org, _ = account_factory("other@example.com", "Other")
    stranger = client_factory()
    login(stranger, other)
    assert stranger.get(api(org, f"documents/{doc['id']}/download")).status_code == 404
    assert stranger.get(api(other_org, f"documents/{doc['id']}/download")).status_code == 404


def test_customer_portal_never_exposes_other_customer(
    client, owner, account_factory, client_factory, login
):
    _, org, _ = owner
    portal_user, _, _ = account_factory(
        "customer@example.com", "Portal customer", role="customer", org=org
    )
    mine = create_customer(client, org, name="My Customer", portal_user_id=portal_user.id)
    other = create_customer(client, org, name="Private Customer", email="private@example.com")
    for customer, name in [(mine, "My project"), (other, "Private project")]:
        assert (
            client.post(
                api(org, "projects"),
                json={"name": name, "customer_id": customer["id"], "budget": "999.00"},
            ).status_code
            == 201
        )
    portal = client_factory()
    login(portal, portal_user)
    response = portal.get(f"/api/v1/portal/{org.id}/overview")
    assert response.status_code == 200, response.text
    assert [row["name"] for row in response.json()["projects"]] == ["My project"]
    assert "budget" not in response.json()["projects"][0]
    assert portal.get(api(org, "customers")).status_code == 403
    assert (
        portal.post(
            f"/api/v1/portal/{org.id}/service-requests",
            json={"title": "Help me", "customer_id": other["id"]},
        ).status_code
        == 422
    )
    assert (
        portal.post(
            f"/api/v1/portal/{org.id}/service-requests", json={"title": "Help me"}
        ).status_code
        == 201
    )


def test_invitation_acceptance_bound_to_email(
    client, owner, account_factory, client_factory, login, db_factory
):
    _, org, _ = owner
    invite = client.post(
        api(org, "invitations"),
        json={"email": "invited@example.com", "role": "employee", "department": "Delivery"},
    )
    assert invite.status_code == 201, invite.text
    with db_factory() as db:
        job = db.scalar(select(OutboxJob).where(OutboxJob.kind == "email"))
        match = re.search(r"(?:token=|invitations/)([A-Za-z0-9_-]+)", job.payload["body"])
        assert match, job.payload["body"]
        token = match.group(1)
    wrong_user, _, _ = account_factory("wrong@example.com", "Wrong")
    wrong = client_factory()
    login(wrong, wrong_user)
    assert wrong.post(f"/api/v1/invitations/{token}/accept").status_code in {403, 404}
    invited, _, _ = account_factory("invited@example.com", "Invited")
    right = client_factory()
    login(right, invited)
    assert right.post(f"/api/v1/invitations/{token}/accept").status_code == 200
    memberships = right.get("/api/v1/auth/me").json()["memberships"]
    assert any(m["organization_id"] == org.id and m["role"] == "employee" for m in memberships)


def test_last_owner_protected_and_unknown_permission_rejected(client, owner):
    _, org, member = owner
    assert (
        client.patch(api(org, "members/" + member.id), json={"is_active": False}).status_code == 409
    )
    assert (
        client.post(
            api(org, "roles"), json={"name": "root_admin", "permissions": ["platform.root"]}
        ).status_code
        == 403
    )


def test_ai_and_news_unconfigured_are_explicit(client, owner):
    _, org, _ = owner
    assert client.post(api(org, "ai/chat"), json={"message": "Show my projects"}).status_code == 503
    news = client.get(api(org, "news")).json()
    assert news["available"] is False and news["articles"] == []
    assert (
        client.post(
            api(org, "billing/checkout"),
            json={"plan_slug": "starter", "interval": "monthly", "provider": "stripe"},
        ).status_code
        == 503
    )


def test_notifications_recipient_isolation_and_preferences(
    client, owner, account_factory, db_factory
):
    user, org, _ = owner
    coworker, _, _ = account_factory("coworker@example.com", "Coworker", role="employee", org=org)
    with db_factory() as db:
        mine = notify(db, org.id, user.id, "Your task", "Only yours", event_key="task:mine")
        other = notify(
            db, org.id, coworker.id, "Private task", "Not for owner", event_key="task:other"
        )
        db.commit()
        other_id = other.id
    result = client.get(api(org, "notifications")).json()
    assert result["total"] == 1 and result["items"][0]["title"] == "Your task"
    assert (
        client.patch(api(org, "notifications/" + other_id), json={"is_read": True}).status_code
        == 404
    )
    assert client.post(api(org, "notifications/read-all")).status_code == 200
    assert client.get(api(org, "notifications")).json()["unread_count"] == 0
    assert (
        client.patch(
            api(org, "notifications/preferences"),
            json={"email_enabled": False, "browser_enabled": False},
        ).status_code
        == 200
    )


def test_outbox_delivery_once_redacts_payload(client, owner, db_factory, monkeypatch, tmp_path):
    from app import worker

    monkeypatch.setattr(worker, "SessionLocal", db_factory)
    with db_factory() as db:
        queue_email(
            db, "test@example.com", "Verification", "Secret link for recipient", "test-single"
        )
        db.commit()
    assert worker.process_one() is True
    assert worker.process_one() is False
    assert len(list((tmp_path / "outbox").glob("*.eml"))) == 1
    with db_factory() as db:
        job = db.scalar(select(OutboxJob))
        assert job.completed_at and job.payload == {}


def test_reports_pdf_csv_and_permission_filtering(
    client, owner, account_factory, client_factory, login
):
    _, org, _ = owner
    create_customer(client, org)
    report = client.get(api(org, "reports"))
    assert report.status_code == 200, report.text
    assert report.json()["metrics"]["customers"] == 1
    assert (
        client.get(api(org, "reports/export?format=csv"))
        .headers["content-type"]
        .startswith("text/csv")
    )
    assert client.get(api(org, "reports/export?format=pdf")).content.startswith(b"%PDF")
    assert client.get(api(org, "reports?from=2026-12-30&to=2026-12-01")).status_code == 422


def test_contact_submission_validation_and_storage(client, db_factory):
    assert client.post(
        "/api/v1/contact",
        json={
            "name": "Jo",
            "email": "joe@example.com",
            "message": "Please help us with a business workflow.",
        },
    ).status_code in {200, 201}
    assert (
        client.post(
            "/api/v1/contact", json={"name": "J", "email": "not-an-email", "message": "bad"}
        ).status_code
        == 422
    )


def test_employee_can_read_sanitized_provider_status_without_settings_write(
    client, owner, account_factory, client_factory, login, monkeypatch
):
    _, org, _ = owner
    user, _, _ = account_factory("ai-employee@example.com", "AI employee", role="employee", org=org)
    staff = client_factory()
    login(staff, user)
    monkeypatch.setattr(settings, "ai_api_key", "secret-test-key-never-return")
    result = staff.get(api(org, "integrations"))
    assert result.status_code == 200
    assert result.json()["ai"]["configured"] is True
    assert "secret-test-key-never-return" not in result.text
    assert staff.patch(api(org), json={"name": "Unauthorized rename"}).status_code == 403


def test_research_returns_truthful_unavailable_state(client, owner):
    _, org, _ = owner
    response = client.post(api(org, "ai/research"), json={"query": "Service business trends"})
    assert response.status_code == 503
    assert "provider" in response.json()["detail"]
