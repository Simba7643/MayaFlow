from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import TenantContext, require_tenant, ensure_writable, check_permission
from ..models import (
    Comment,
    Milestone,
    CustomerContact,
    Customer,
    Project,
    ProjectMember,
    Task,
    ServiceRequest,
    User,
    serialize,
    utcnow,
)
from ..models_commercial import Invoice, Quotation
from ..schemas import CommentInput, MilestoneInput, MilestonePatch, StrictModel, partial_model
from ..security import audit
from .resources import tenant_record, internal_member

router = APIRouter(tags=["Collaboration"])
ENTITY_MODELS = {
    "customer": (Customer, "customers"),
    "project": (Project, "projects"),
    "task": (Task, "tasks"),
    "request": (ServiceRequest, "services"),
    "invoice": (Invoice, "finance"),
    "quotation": (Quotation, "finance"),
}


def validate_entity(db, ctx, kind, entity_id, action="read"):
    if kind not in ENTITY_MODELS:
        raise HTTPException(422, "Choose a supported record type.")
    model, permission = ENTITY_MODELS[kind]
    check_permission(ctx, f"{permission}.{action}")
    return tenant_record(db, model, ctx.organization.id, entity_id)


@router.get("/orgs/{org_id}/comments")
def list_comments(
    entity_type: str,
    entity_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_tenant("overview.read")),
    db: Session = Depends(get_db),
):
    from sqlalchemy import func

    validate_entity(db, ctx, entity_type, entity_id)
    query = select(Comment).where(
        Comment.organization_id == ctx.organization.id,
        Comment.entity_type == entity_type,
        Comment.entity_id == entity_id,
        Comment.archived_at.is_(None),
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    comments = db.scalars(
        query.order_by(Comment.created_at).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {**serialize(c), "author_name": db.get(User, c.author_id).name} for c in comments
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/orgs/{org_id}/comments", status_code=201)
def add_comment(
    body: CommentInput,
    ctx: TenantContext = Depends(require_tenant("overview.read")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    entity = validate_entity(db, ctx, body.entity_type, body.entity_id, "write")
    comment = Comment(
        organization_id=ctx.organization.id, author_id=ctx.user.id, **body.model_dump()
    )
    db.add(comment)
    db.flush()
    recipient = getattr(entity, "assignee_id", None) or getattr(entity, "owner_id", None)
    if recipient and recipient != ctx.user.id:
        from ..operations import notify

        notify(
            db,
            ctx.organization.id,
            recipient,
            "New comment",
            f"{ctx.user.name} commented on a {body.entity_type}.",
            f"/workspace/{ENTITY_MODELS[body.entity_type][1]}",
            f"comment-{comment.id}",
        )
    audit(db, ctx.user.id, "comment.created", ctx.organization.id, body.entity_type, body.entity_id)
    db.commit()
    return {**serialize(comment), "author_name": ctx.user.name}


@router.delete("/orgs/{org_id}/comments/{comment_id}")
def archive_comment(
    comment_id: str,
    ctx: TenantContext = Depends(require_tenant("overview.read")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    comment = tenant_record(db, Comment, ctx.organization.id, comment_id)
    validate_entity(db, ctx, comment.entity_type, comment.entity_id, "write")
    if comment.author_id != ctx.user.id and ctx.membership.role not in {"owner", "admin"}:
        raise HTTPException(
            403, "Only the author or workspace administrator may remove this comment."
        )
    comment.archived_at = utcnow()
    audit(db, ctx.user.id, "comment.archived", ctx.organization.id, "comment", comment.id)
    db.commit()
    return {"message": "Comment archived."}


@router.get("/orgs/{org_id}/projects/{project_id}/milestones")
def list_milestones(
    project_id: str,
    ctx: TenantContext = Depends(require_tenant("projects.read")),
    db: Session = Depends(get_db),
):
    tenant_record(db, Project, ctx.organization.id, project_id)
    rows = db.scalars(
        select(Milestone)
        .where(
            Milestone.organization_id == ctx.organization.id,
            Milestone.project_id == project_id,
            Milestone.archived_at.is_(None),
        )
        .order_by(Milestone.due_date)
    ).all()
    return {"items": serialize(rows), "total": len(rows), "page": 1, "page_size": len(rows)}


@router.post("/orgs/{org_id}/projects/{project_id}/milestones", status_code=201)
def add_milestone(
    project_id: str,
    body: MilestoneInput,
    ctx: TenantContext = Depends(require_tenant("projects.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    tenant_record(db, Project, ctx.organization.id, project_id)
    milestone = Milestone(
        organization_id=ctx.organization.id, project_id=project_id, **body.model_dump()
    )
    db.add(milestone)
    db.flush()
    audit(db, ctx.user.id, "milestone.created", ctx.organization.id, "projects", project_id)
    db.commit()
    return serialize(milestone)


@router.patch("/orgs/{org_id}/projects/{project_id}/milestones/{milestone_id}")
def update_milestone(
    project_id: str,
    milestone_id: str,
    body: MilestonePatch,
    ctx: TenantContext = Depends(require_tenant("projects.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    milestone = tenant_record(db, Milestone, ctx.organization.id, milestone_id)
    if milestone.project_id != project_id:
        raise HTTPException(404, "Milestone not found.")
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None and key != "due_date":
            raise HTTPException(422, f"{key} cannot be empty.")
        setattr(milestone, key, value)
    audit(db, ctx.user.id, "milestone.updated", ctx.organization.id, "projects", project_id)
    db.commit()
    return serialize(milestone)


@router.delete("/orgs/{org_id}/projects/{project_id}/milestones/{milestone_id}")
def delete_milestone(
    project_id: str,
    milestone_id: str,
    ctx: TenantContext = Depends(require_tenant("projects.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    milestone = tenant_record(db, Milestone, ctx.organization.id, milestone_id)
    if milestone.project_id != project_id:
        raise HTTPException(404, "Milestone not found.")
    milestone.archived_at = utcnow()
    db.commit()
    return {"message": "Milestone archived."}


class ProjectMembersInput(StrictModel):
    user_ids: list[str] = Field(max_length=10000)


@router.get("/orgs/{org_id}/projects/{project_id}/members")
def project_members(
    project_id: str,
    ctx: TenantContext = Depends(require_tenant("projects.read")),
    db: Session = Depends(get_db),
):
    tenant_record(db, Project, ctx.organization.id, project_id)
    rows = db.execute(
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(
            ProjectMember.organization_id == ctx.organization.id,
            ProjectMember.project_id == project_id,
        )
    ).all()
    return {
        "items": [
            {"user_id": member.user_id, "name": user.name, "email": user.email}
            for member, user in rows
        ],
        "total": len(rows),
        "page": 1,
        "page_size": len(rows),
    }


@router.put("/orgs/{org_id}/projects/{project_id}/members")
def set_project_members(
    project_id: str,
    body: ProjectMembersInput,
    ctx: TenantContext = Depends(require_tenant("projects.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    tenant_record(db, Project, ctx.organization.id, project_id)
    for user_id in set(body.user_ids):
        internal_member(db, ctx.organization.id, user_id)
    db.execute(
        delete(ProjectMember).where(
            ProjectMember.organization_id == ctx.organization.id,
            ProjectMember.project_id == project_id,
        )
    )
    db.add_all(
        [
            ProjectMember(
                project_id=project_id, organization_id=ctx.organization.id, user_id=user_id
            )
            for user_id in set(body.user_ids)
        ]
    )
    audit(db, ctx.user.id, "project.members_updated", ctx.organization.id, "projects", project_id)
    db.commit()
    return {"message": "Project team updated.", "user_ids": body.user_ids}


class CustomerContactInput(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=60)
    job_title: str = Field(default="", max_length=160)


CustomerContactPatch = partial_model("CustomerContactPatch", CustomerContactInput)


@router.get("/orgs/{org_id}/customers/{customer_id}/contacts")
def customer_contacts(
    customer_id: str,
    ctx: TenantContext = Depends(require_tenant("customers.read")),
    db: Session = Depends(get_db),
):
    tenant_record(db, Customer, ctx.organization.id, customer_id)
    rows = db.scalars(
        select(CustomerContact).where(
            CustomerContact.organization_id == ctx.organization.id,
            CustomerContact.customer_id == customer_id,
            CustomerContact.archived_at.is_(None),
        )
    ).all()
    return {"items": serialize(rows), "total": len(rows), "page": 1, "page_size": len(rows)}


@router.post("/orgs/{org_id}/customers/{customer_id}/contacts", status_code=201)
def add_customer_contact(
    customer_id: str,
    body: CustomerContactInput,
    ctx: TenantContext = Depends(require_tenant("customers.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    tenant_record(db, Customer, ctx.organization.id, customer_id)
    contact = CustomerContact(
        organization_id=ctx.organization.id, customer_id=customer_id, **body.model_dump()
    )
    db.add(contact)
    db.commit()
    return serialize(contact)


@router.patch("/orgs/{org_id}/customers/{customer_id}/contacts/{contact_id}")
def update_customer_contact(
    customer_id: str,
    contact_id: str,
    body: CustomerContactPatch,
    ctx: TenantContext = Depends(require_tenant("customers.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    contact = tenant_record(db, CustomerContact, ctx.organization.id, contact_id)
    if contact.customer_id != customer_id:
        raise HTTPException(404, "Contact not found.")
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None:
            raise HTTPException(422, f"{key} cannot be empty.")
        setattr(contact, key, value)
    db.commit()
    return serialize(contact)


@router.delete("/orgs/{org_id}/customers/{customer_id}/contacts/{contact_id}")
def delete_customer_contact(
    customer_id: str,
    contact_id: str,
    ctx: TenantContext = Depends(require_tenant("customers.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    contact = tenant_record(db, CustomerContact, ctx.organization.id, contact_id)
    if contact.customer_id != customer_id:
        raise HTTPException(404, "Contact not found.")
    contact.archived_at = utcnow()
    db.commit()
    return {"message": "Contact archived."}
