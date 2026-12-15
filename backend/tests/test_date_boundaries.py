"""Reports use UTC activity ranges even when server and workspace dates differ."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.models import Customer, Organization, Task, User
from app.routers import admin, reports


@pytest.mark.parametrize(
    "clock,host_day,workspace_timezone,overdue_count",
    [
        (
            datetime(2027, 1, 1, 0, 30, tzinfo=timezone.utc),
            date(2026, 12, 31),
            "America/Bogota",
            0,
        ),
        (
            datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc),
            date(2027, 1, 2),
            "Africa/Addis_Ababa",
            1,
        ),
    ],
)
def test_utc_activity_boundaries_do_not_follow_server_local_date(
    owner, client, db_factory, monkeypatch, clock, host_day, workspace_timezone, overdue_count
):
    user, org, _ = owner

    class ServerLocalDate(date):
        @classmethod
        def today(cls):
            return host_day

    monkeypatch.setattr(reports, "date", ServerLocalDate)
    monkeypatch.setattr(reports, "utcnow", lambda: clock)
    monkeypatch.setattr(admin, "date", ServerLocalDate)
    monkeypatch.setattr(admin, "now", lambda: clock)
    with db_factory() as db:
        db.get(Organization, org.id).timezone = workspace_timezone
        stored_user = db.get(User, user.id)
        stored_user.is_platform_admin = True
        stored_user.created_at = clock - timedelta(minutes=1)
        for name, created_at in [
            ("Previous UTC day", datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)),
            ("Current UTC day", clock - timedelta(minutes=1)),
            ("Next UTC day", datetime(2027, 1, 2, tzinfo=timezone.utc)),
        ]:
            db.add(Customer(organization_id=org.id, name=name, created_at=created_at))
        db.add(
            Task(
                organization_id=org.id,
                title="Workspace-local due date",
                due_date=date(2026, 12, 31),
                created_at=clock - timedelta(minutes=1),
            )
        )
        db.commit()

    base = f"/api/v1/orgs/{org.id}"
    default_report = client.get(base + "/reports")
    assert default_report.status_code == 200, default_report.text
    assert default_report.json()["to"] == "2027-01-01"
    assert default_report.json()["metrics"]["customers"] == 2
    assert default_report.json()["metrics"]["overdue_tasks"] == overdue_count

    # Explicit date filters use inclusive UTC calendar days on both endpoints.
    selected_day = "?from=2027-01-01&to=2027-01-01"
    for endpoint in ("reports", "dashboard"):
        response = client.get(base + "/" + endpoint + selected_day)
        assert response.status_code == 200, response.text
        assert response.json()["metrics"]["customers"] == 1
    assert client.get(base + "/dashboard").json()["metrics"]["customers"] == 3

    for suffix in ("", selected_day):
        response = client.get("/api/v1/admin/dashboard" + suffix)
        assert response.status_code == 200, response.text
        assert response.json()["metrics"]["new_registrations"] == 1
        assert response.json()["registrations"] == [{"date": "2027-01-01", "count": 1}]


def test_report_overdue_fallback_uses_utc_for_invalid_imported_timezone(
    owner, client, db_factory, monkeypatch
):
    _, org, _ = owner
    clock = datetime(2027, 1, 1, 0, 30, tzinfo=timezone.utc)

    class ServerLocalDate(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 31)

    monkeypatch.setattr(reports, "date", ServerLocalDate)
    monkeypatch.setattr(reports, "utcnow", lambda: clock)
    with db_factory() as db:
        db.get(Organization, org.id).timezone = "Invalid/Imported-Timezone"
        db.add(
            Task(
                organization_id=org.id,
                title="Overdue in UTC",
                due_date=date(2026, 12, 31),
                created_at=clock - timedelta(minutes=1),
            )
        )
        db.commit()
    response = client.get(f"/api/v1/orgs/{org.id}/reports")
    assert response.status_code == 200, response.text
    assert response.json()["metrics"]["overdue_tasks"] == 1
