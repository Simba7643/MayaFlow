
"""Typed, tenant-scoped CRUD for the operational core."""

import csv
import io
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from pydantic import ValidationError

from ..database import get_db
from ..deps import TenantContext, require_tenant, ensure_writable, check_permission, EXTERNAL_ROLES
from ..models import (
    Customer,
    Project,
    Task,
    Service,
    ServiceRequest,
    Membership,
    User,
    serialize,
    utcnow,
)
from ..schemas import (
    CustomerInput,
    CustomerPatch,
    ProjectInput,
    ProjectPatch,
    TaskInput,
    TaskPatch,
    ServiceInput,
    ServicePatch,
    ServiceRequestInput,
    ServiceRequestPatch,
)
from ..security import audit

router = APIRouter(tags=["Workspace records"])


def tenant_record(db: Session, model, org_id, record_id, *, archived=False):
    query = select(model).where(model.id == record_id, model.organization_id == org_id)
    if hasattr(model, "archived_at") and not archived:
        query = query.where(model.archived_at.is_(None))
    obj = db.scalar(query)
    if not obj:
        raise HTTPException(404, "Record not found.")
    return obj


def internal_member(db, org_id, user_id):
    membership = db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == org_id,
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    if not membership or membership.role in EXTERNAL_ROLES:
        raise HTTPException(422, "Choose an active team member from this workspace.")
    return membership


def validate_relations(db, org_id, data, model, existing=None):
    for field, related in (
        ("customer_id", Customer),
        ("project_id", Project),
        ("service_id", Service),
    ):
        if data.get(field):
            tenant_record(db, related, org_id, data[field])

    for field in ("assignee_id", "owner_id", "account_manager_id"):
        if data.get(field):
            internal_member(db, org_id, data[field])

    if data.get("portal_user_id"):
        member = db.scalar(
            select(Membership).where(
                Membership.organization_id == org_id,
                Membership.user_id == data["portal_user_id"],
                Membership.role == "customer",
                Membership.is_active.is_(True),
            )
        )
        if not member:
            raise HTTPException(
                422,
                "Portal access requires an accepted customer invitation in this workspace.",
            )

    if model == Project:
        start = data.get("start_date", existing.start_date if existing else None)
        end = data.get("due_date", existing.due_date if existing else None)
        if start and end and end < start:
            raise HTTPException(422, "Project deadline cannot precede the start date.")

    parent_id = data.get("parent_id", existing.parent_id if existing and model == Task else None)
    if model == Task and parent_id:
        parent = tenant_record(db, Task, org_id, parent_id)
        project_id = data.get("project_id", existing.project_id if existing else None)
        if parent.project_id != project_id:
            raise HTTPException(422, "A subtask must belong to its parent's project.")

        seen = {existing.id} if existing else set()
        while parent:
            if parent.id in seen:
                raise HTTPException(422, "Subtask hierarchy cannot contain a cycle.")
            seen.add(parent.id)
            parent = tenant_record(db, Task, org_id, parent.parent_id) if parent.parent_id else None

    nullable = {column.name for column in model.__table__.columns if column.nullable}
    for field, value in data.items():
        if value is None and field not in nullable:
            raise HTTPException(
                422,
                f"{field.replace('_', ' ').capitalize()} cannot be empty.",
            )
        if field in {"name", "title"} and not (value or "").strip():
            raise HTTPException(422, f"{field.capitalize()} is required.")


def enriched(db, obj):
    result = serialize(obj)

    for field, related, label in (
        ("customer_id", Customer, "customer_name"),
        ("project_id", Project, "project_name"),
        ("service_id", Service, "service_name"),
        ("assignee_id", User, "assignee_name"),
        ("owner_id", User, "owner_name"),
        ("account_manager_id", User, "account_manager_name"),
    ):
        value = getattr(obj, field, None)
        if value:
            entity = db.get(related, value)
            result[label] = getattr(entity, "name", "") if entity else ""

    return result


def csv_safe(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.get("/orgs/{org_id}/customers/export")
def export_customers(
    ctx: TenantContext = Depends(require_tenant("customers.read")),
    db: Session = Depends(get_db),
):
    stream = io.StringIO(newline="")
    fields = ["name", "email", "phone", "company", "kind", "category", "status", "notes"]
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()

    rows = db.scalars(
        select(Customer)
        .where(
            Customer.organization_id == ctx.organization.id,
            Customer.archived_at.is_(None),
        )
        .order_by(Customer.name)
    ).yield_per(500)

    for row in rows:
        writer.writerow({field: csv_safe(getattr(row, field)) for field in fields})

    return Response(
        stream.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="mayaflow-customers.csv"'},
    )


@router.post("/orgs/{org_id}/customers/import")
async def import_customers(
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_tenant("customers.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    raw = await file.read(10 * 1024 * 1024 + 1)

    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "CSV upload exceeds 10 MiB.")

    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        fields = {"name", "email", "phone", "company", "kind", "category", "status", "notes"}

        if (
            not reader.fieldnames
            or "name" not in reader.fieldnames
            or set(reader.fieldnames) - fields
        ):
            raise HTTPException(
                422,
                "Use CSV columns: name, email, phone, company, kind, category, status, notes. Only name is required.",
            )

        rows = []

        for line, row in enumerate(reader, 2):
            if None in row:
                raise HTTPException(422, f"CSV row {line} has too many columns.")

            data = {k: v for k, v in row.items() if v not in {"", None}}

            try:
                parsed = CustomerInput.model_validate(data)
            except ValidationError as exc:
                raise HTTPException(
                    422,
                    f"CSV row {line}: {exc.errors()[0]['msg']}",
                ) from exc

            rows.append(
                Customer(
                    organization_id=ctx.organization.id,
                    **parsed.model_dump(),
                )
            )

        if not rows:
            raise HTTPException(422, "CSV contains no customer records.")

        db.add_all(rows)

        audit(
            db,
            ctx.user.id,
            "customers.imported",
            ctx.organization.id,
            "customer",
            details={"count": len(rows)},
        )

        db.commit()

        return {
            "message": f"Imported {len(rows)} customers.",
            "created": len(rows),
        }

    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Save the CSV using UTF-8 encoding.") from exc
    except csv.Error as exc:
        raise HTTPException(422, "The CSV could not be parsed.") from exc


def register_resource(path, model, create_schema, patch_schema, module):

    def list_records(
        q: str = Query(default="", max_length=200),
        status: str | None = None,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
        sort: str = "created_at",
        order: str = "desc",
        project_id: str | None = None,
        customer_id: str | None = None,
        assignee_id: str | None = None,
        ctx: TenantContext = Depends(require_tenant(f"{module}.read")),
        db: Session = Depends(get_db),
    ):
        query = select(model).where(
            model.organization_id == ctx.organization.id,
            model.archived_at.is_(None),
        )

        if q:
            search = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            columns = [
                getattr(model, key)
                for key in ("name", "title", "email", "company")
                if hasattr(model, key)
            ]
            query = query.where(
                or_(*(column.ilike(f"%{search}%", escape="\\") for column in columns))
            )

        if status and hasattr(model, "status"):
            query = query.where(model.status == status)

        for key, value in (
            ("project_id", project_id),
            ("customer_id", customer_id),
            ("assignee_id", assignee_id),
        ):
            if value and hasattr(model, key):
                query = query.where(getattr(model, key) == value)

        total = db.scalar(select(func.count()).select_from(query.subquery()))

        allowed_sort = {
            "name",
            "title",
            "status",
            "created_at",
            "updated_at",
            "due_date",
            "priority",
            "price",
            "progress",
            "company",
            "email",
        }

        column = (
            getattr(model, sort, model.created_at)
            if sort in allowed_sort
            else model.created_at
        )

        query = (
            query.order_by(
                column.asc() if order == "asc" else column.desc(),
                model.id,
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return {
            "items": [enriched(db, obj) for obj in db.scalars(query)],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def create_record(
        body,
        ctx: TenantContext = Depends(require_tenant(f"{module}.write")),
        db: Session = Depends(get_db),
    ):
        ensure_writable(db, ctx.organization)
        data = body.model_dump()
        validate_relations(db, ctx.organization.id, data, model)

        obj = model(organization_id=ctx.organization.id, **data)
        db.add(obj)
        db.flush()

        # Notify active workspace owners when an employee creates a customer.
        if model == Customer:
            from ..operations import notify

            owners = db.scalars(
                select(Membership.user_id).where(
                    Membership.organization_id == ctx.organization.id,
                    Membership.role == "owner",
                    Membership.is_active.is_(True),
                    Membership.user_id != ctx.user.id,
                )
            ).all()

            for owner_id in owners:
                notify(
                    db,
                    ctx.organization.id,
                    owner_id,
                    "New customer added",
                    f"{obj.name} was added to your workspace.",
                    "/workspace/customers",
                    event_key=f"customer_created:{obj.id}:{owner_id}",
                )

        # Preserve existing assignment notifications.
        if getattr(obj, "assignee_id", None):
            from ..operations import notify

            notify(
                db,
                ctx.organization.id,
                obj.assignee_id,
                "New assignment",
                getattr(obj, "title", path),
                f"/workspace/{path}",
                f"assigned-{obj.id}-{obj.assignee_id}",
            )

        audit(
            db,
            ctx.user.id,
            f"{path}.created",
            ctx.organization.id,
            path,
            obj.id,
        )

        db.commit()
        return enriched(db, obj)

    create_record.__annotations__["body"] = create_schema

    def get_record(
        record_id: str,
        ctx: TenantContext = Depends(require_tenant(f"{module}.read")),
        db: Session = Depends(get_db),
    ):
        return enriched(
            db,
            tenant_record(db, model, ctx.organization.id, record_id),
        )

    def patch_record(
        record_id: str,
        body,
        ctx: TenantContext = Depends(require_tenant(f"{module}.write")),
        db: Session = Depends(get_db),
    ):
        ensure_writable(db, ctx.organization)
        obj = tenant_record(db, model, ctx.organization.id, record_id)

        data = body.model_dump(exclude_unset=True)
        validate_relations(db, ctx.organization.id, data, model, existing=obj)

        old_assignee = getattr(obj, "assignee_id", None)

        for field, value in data.items():
            setattr(obj, field, value)

        if getattr(obj, "assignee_id", None) and obj.assignee_id != old_assignee:
            from ..operations import notify

            notify(
                db,
                ctx.organization.id,
                obj.assignee_id,
                "Assignment updated",
                getattr(obj, "title", path),
                f"/workspace/{path}",
                f"assigned-{obj.id}-{obj.assignee_id}-{utcnow().isoformat()}",
            )

        audit(
            db,
            ctx.user.id,
            f"{path}.updated",
            ctx.organization.id,
            path,
            obj.id,
            {"fields": list(data)},
        )

        db.commit()
        return enriched(db, obj)

    patch_record.__annotations__["body"] = patch_schema

    def delete_record(
        record_id: str,
        ctx: TenantContext = Depends(require_tenant(f"{module}.write")),
        db: Session = Depends(get_db),
    ):
        ensure_writable(db, ctx.organization)
        obj = tenant_record(db, model, ctx.organization.id, record_id)
        obj.archived_at = utcnow()

        audit(
            db,
            ctx.user.id,
            f"{path}.archived",
            ctx.organization.id,
            path,
            obj.id,
        )

        db.commit()
        return {"message": "Record archived.", "id": obj.id}

    prefix = f"/orgs/{{org_id}}/{path}"

    for handler, methods, suffix, status_code in (
        (list_records, ["GET"], "", 200),
        (create_record, ["POST"], "", 201),
        (get_record, ["GET"], "/{record_id}", 200),
        (patch_record, ["PATCH"], "/{record_id}", 200),
        (delete_record, ["DELETE"], "/{record_id}", 200),
    ):
        router.add_api_route(
            prefix + suffix,
            handler,
            methods=methods,
            status_code=status_code,
            name=f"{handler.__name__}_{path}",
        )


for config in (
    ("customers", Customer, CustomerInput, CustomerPatch, "customers"),
    ("projects", Project, ProjectInput, ProjectPatch, "projects"),
    ("tasks", Task, TaskInput, TaskPatch, "tasks"),
    ("services", Service, ServiceInput, ServicePatch, "services"),
    ("service-requests", ServiceRequest, ServiceRequestInput, ServiceRequestPatch, "services"),
):
    register_resource(*config)
