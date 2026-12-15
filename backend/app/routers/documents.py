from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..deps import TenantContext, require_tenant, ensure_writable
from ..models import Document, Organization, serialize, utcnow
from ..security import audit
from .resources import tenant_record
from .collaboration import validate_entity, ENTITY_MODELS

router = APIRouter(tags=["Documents"])
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def document_path(document):
    root = Path(settings.upload_dir).resolve()
    path = (root / document.storage_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "Document content is unavailable.")
    return path


def validate_upload(raw, suffix):
    expected = ALLOWED_TYPES.get(suffix)
    if not expected:
        raise HTTPException(422, "Supported files: PDF, TXT, CSV, PNG, JPEG, WebP.")
    if not raw:
        raise HTTPException(422, "The uploaded file is empty.")
    if suffix == ".pdf" and not raw.startswith(b"%PDF-"):
        raise HTTPException(422, "The file content is not a valid PDF.")
    if expected.startswith("image/"):
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(BytesIO(raw)) as image:
                if image.width * image.height > 40_000_000:
                    raise HTTPException(422, "Image dimensions exceed the safety limit.")
                expected_format = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}[
                    suffix
                ]
                if image.format != expected_format:
                    raise HTTPException(422, "Image extension does not match its content.")
                image.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, "Image data is invalid or unsafe.") from exc
    elif suffix in {".txt", ".csv"}:
        try:
            decoded = raw.decode("utf-8-sig")
            if "\x00" in decoded:
                raise ValueError("null byte")
        except (UnicodeDecodeError, ValueError) as exc:
            raise HTTPException(
                422, "Text documents must be UTF-8 without binary content."
            ) from exc
    return expected


@router.get("/orgs/{org_id}/documents")
def list_documents(
    entity_type: str | None = None,
    entity_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_tenant("documents.read")),
    db: Session = Depends(get_db),
):
    query = select(Document).where(
        Document.organization_id == ctx.organization.id, Document.archived_at.is_(None)
    )
    if entity_type or entity_id:
        if not (entity_type and entity_id):
            raise HTTPException(422, "Both entity type and ID are required.")
        validate_entity(db, ctx, entity_type, entity_id)
        query = query.where(Document.entity_type == entity_type, Document.entity_id == entity_id)
    else:
        allowed = [
            kind
            for kind, (_, module) in ENTITY_MODELS.items()
            if f"{module}.read" in ctx.permissions
        ]
        query = query.where(Document.entity_type.is_(None) | Document.entity_type.in_(allowed))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": serialize(rows), "total": total, "page": page, "page_size": page_size}


@router.post("/orgs/{org_id}/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    entity_type: str | None = Form(default=None),
    entity_id: str | None = Form(default=None),
    portal_visible: bool = Form(default=False),
    ctx: TenantContext = Depends(require_tenant("documents.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    if entity_type or entity_id:
        if not (entity_type and entity_id):
            raise HTTPException(422, "Both entity type and ID are required.")
        validate_entity(db, ctx, entity_type, entity_id, "write")
    if portal_visible and entity_type not in {"customer", "project", "request"}:
        raise HTTPException(
            422,
            "Portal-visible documents must be associated with a customer, project or service request.",
        )
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(
            413, f"Upload exceeds {settings.max_upload_bytes // (1024 * 1024)} MiB."
        )
    filename = re.sub(
        r"[\x00-\x1f\x7f]", "", Path((file.filename or "document").replace("\\", "/")).name
    )[:240]
    suffix = Path(filename).suffix.lower()
    content_type = validate_upload(raw, suffix)
    from ..models_commercial import SubscriptionPlan

    db.scalar(select(Organization).where(Organization.id == ctx.organization.id).with_for_update())
    plan = db.scalar(
        select(SubscriptionPlan).where(SubscriptionPlan.slug == ctx.organization.plan_slug)
    )
    used = db.scalar(
        select(func.coalesce(func.sum(Document.size_bytes), 0)).where(
            Document.organization_id == ctx.organization.id
        )
    )
    if plan and used + len(raw) > plan.storage_limit_mb * 1024 * 1024:
        raise HTTPException(
            402,
            "Workspace storage allowance reached. Change your plan or request a review of retained documents. Archiving does not remove retained file bytes.",
        )
    storage_key = f"{ctx.organization.id}/{secrets.token_hex(24)}{suffix}"
    destination = Path(settings.upload_dir).resolve() / storage_key
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as target:
        target.write(raw)
    document = Document(
        organization_id=ctx.organization.id,
        uploaded_by=ctx.user.id,
        filename=filename,
        content_type=content_type,
        size_bytes=len(raw),
        storage_key=storage_key,
        sha256=sha256(raw).hexdigest(),
        entity_type=entity_type,
        entity_id=entity_id,
        portal_visible=portal_visible,
    )
    try:
        db.add(document)
        db.flush()
        audit(db, ctx.user.id, "document.uploaded", ctx.organization.id, "documents", document.id)
        db.commit()
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return serialize(document)


@router.get("/orgs/{org_id}/documents/{document_id}/download")
def download_document(
    document_id: str,
    ctx: TenantContext = Depends(require_tenant("documents.read")),
    db: Session = Depends(get_db),
):
    document = tenant_record(db, Document, ctx.organization.id, document_id)
    if document.entity_type and document.entity_id:
        validate_entity(db, ctx, document.entity_type, document.entity_id)
    return FileResponse(
        document_path(document),
        media_type=document.content_type,
        filename=document.filename,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.delete("/orgs/{org_id}/documents/{document_id}")
def delete_document(
    document_id: str,
    ctx: TenantContext = Depends(require_tenant("documents.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    document = tenant_record(db, Document, ctx.organization.id, document_id)
    if document.entity_type and document.entity_id:
        validate_entity(db, ctx, document.entity_type, document.entity_id, "write")
    document.archived_at = utcnow()
    audit(db, ctx.user.id, "document.archived", ctx.organization.id, "documents", document.id)
    db.commit()
    return {
        "message": "Document archived. The retained copy is protected by the workspace retention policy."
    }
