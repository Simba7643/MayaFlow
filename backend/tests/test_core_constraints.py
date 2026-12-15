"""Regression tests for retained storage and task hierarchy invariants."""

from sqlalchemy import select
from app.models import Document, utcnow
from app.models_commercial import SubscriptionPlan


def test_archived_documents_still_count_toward_retained_storage(owner, client, db_factory):
    user, org, _ = owner
    with db_factory() as db:
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == org.plan_slug))
        plan.storage_limit_mb = 1
        db.add(
            Document(
                organization_id=org.id,
                uploaded_by=user.id,
                filename="retained.txt",
                content_type="text/plain",
                size_bytes=1024 * 1024,
                storage_key="fixture/retained.txt",
                sha256="0" * 64,
                archived_at=utcnow(),
            )
        )
        db.commit()
    response = client.post(
        f"/api/v1/orgs/{org.id}/documents", files={"file": ("new.txt", b"more", "text/plain")}
    )
    assert response.status_code == 402
    assert "Archiving does not remove" in response.json()["detail"]


def test_subtask_cannot_move_to_another_project_without_detaching(owner, client):
    _, org, _ = owner
    base = f"/api/v1/orgs/{org.id}"
    project_a = client.post(base + "/projects", json={"name": "Project alpha"}).json()
    project_b = client.post(base + "/projects", json={"name": "Project beta"}).json()
    parent = client.post(
        base + "/tasks", json={"title": "Parent task", "project_id": project_a["id"]}
    ).json()
    child_response = client.post(
        base + "/tasks",
        json={"title": "Child task", "project_id": project_a["id"], "parent_id": parent["id"]},
    )
    assert child_response.status_code == 201, child_response.text
    child = child_response.json()
    rejected = client.patch(base + "/tasks/" + child["id"], json={"project_id": project_b["id"]})
    assert rejected.status_code == 422
    detached = client.patch(
        base + "/tasks/" + child["id"], json={"project_id": project_b["id"], "parent_id": None}
    )
    assert detached.status_code == 200, detached.text


def test_expired_workspace_allows_revocation_but_not_reactivation_or_last_owner_removal(
    owner, client, db_factory, account_factory
):
    from datetime import timedelta
    from app.models import Organization, Membership

    _, org, owner_member = owner
    _, _, employee_member = account_factory(email="revoke@example.com", role="employee", org=org)
    with db_factory() as db:
        db.get(Organization, org.id).trial_ends_at = utcnow() - timedelta(days=1)
        db.commit()
    base = f"/api/v1/orgs/{org.id}/members"
    revoked = client.patch(base + "/" + employee_member.id, json={"is_active": False})
    assert revoked.status_code == 200, revoked.text
    with db_factory() as db:
        assert db.get(Membership, employee_member.id).is_active is False
    assert (
        client.patch(base + "/" + employee_member.id, json={"is_active": True}).status_code == 402
    )
    assert (
        client.patch(
            base + "/" + employee_member.id, json={"is_active": False, "department": "Changed"}
        ).status_code
        == 402
    )
    last_owner = client.patch(base + "/" + owner_member.id, json={"is_active": False})
    assert last_owner.status_code == 409, last_owner.text
    assert "active owner" in last_owner.json()["detail"]
