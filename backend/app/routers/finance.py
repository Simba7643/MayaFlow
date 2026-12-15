"""Tenant-scoped finance and agency workflows with immutable issued invoices."""

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Annotated, Literal
from uuid import uuid4
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, create_model
from sqlalchemy import func, or_, select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import TenantContext, require_tenant, ensure_writable
from ..models import Customer, Membership, Organization, ServiceRequest, User, serialize
from ..models_commercial import (
    Agent,
    Commission,
    Expense,
    Invoice,
    InvoiceItem,
    InvoiceSequence,
    Payment,
    Quotation,
    Referral,
)
from ..security import audit

router = APIRouter(tags=["Finance and agents"])
Money = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2, allow_inf_nan=False)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Id = Annotated[str, Field(min_length=1, max_length=36)]


def now():
    return datetime.now(timezone.utc)


def cents(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class ItemInput(StrictBody):
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(default=Decimal("1"), gt=0, le=1000000, decimal_places=3)
    unit_price: Money
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, decimal_places=3)


class InvoiceInput(StrictBody):
    customer_id: Id
    title: str = Field(default="Invoice", min_length=1, max_length=200)
    currency: Currency = "USD"
    due_date: date | None = None
    notes: str = Field(default="", max_length=10000)
    items: list[ItemInput] = Field(min_length=1, max_length=200)


class InvoicePatch(StrictBody):
    customer_id: Id | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    currency: Currency | None = None
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=10000)
    items: list[ItemInput] | None = Field(default=None, min_length=1, max_length=200)


class PaymentInput(StrictBody):
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    method: Literal["bank_transfer", "cash", "cheque", "external_gateway"] = "bank_transfer"
    reference: str = Field(min_length=3, max_length=200)
    note: str = Field(default="", max_length=2000)


class ExpenseInput(StrictBody):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default="General", max_length=100)
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    currency: Currency = "USD"
    expense_date: date = Field(default_factory=date.today)
    vendor: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=5000)


class QuotationInput(StrictBody):
    customer_id: Id
    service_request_id: Id | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10000)
    amount: Money
    currency: Currency = "USD"
    status: Literal["draft", "sent"] = "draft"
    valid_until: date | None = None
    terms: str = Field(default="", max_length=10000)


class AgentInput(StrictBody):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    user_id: Id | None = None
    phone: str = Field(default="", max_length=40)
    bio: str = Field(default="", max_length=3000)
    status: Literal["invited", "pending", "active", "suspended"] = "invited"
    commission_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, decimal_places=3)
    notes: str = Field(default="", max_length=5000)


class ReferralInput(StrictBody):
    agent_id: Id
    customer_id: Id | None = None
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=5000)
    status: Literal["submitted", "qualified", "converted", "rejected"] = "submitted"


class CommissionInput(StrictBody):
    agent_id: Id
    referral_id: Id | None = None
    invoice_id: Id | None = None
    amount: Money
    currency: Currency = "USD"
    rule_description: str = Field(min_length=1, max_length=5000)


class PayoutInput(StrictBody):
    reference: str = Field(min_length=3, max_length=200)


def scoped(db, model, org_id, identifier, lock=False):
    statement = select(model).where(
        model.id == identifier, model.organization_id == org_id, model.archived_at.is_(None)
    )
    if lock:
        statement = statement.with_for_update()
    obj = db.scalar(statement)
    if obj is None:
        raise HTTPException(404, "Record not found.")
    return obj


def collection(db, statement, model, q, status, sort, order, page, page_size, serializer=serialize):
    if q:
        searchable = [
            getattr(model, attr).ilike(
                "%" + q.replace("%", "\\%").replace("_", "\\_") + "%", escape="\\"
            )
            for attr in ["name", "title", "email", "number"]
            if hasattr(model, attr)
        ]
        if searchable:
            statement = statement.where(or_(*searchable))
    if status and hasattr(model, "status"):
        statement = statement.where(model.status == status)
    allowed = {
        c.name: getattr(model, c.name)
        for c in model.__table__.columns
        if c.name
        in {
            "name",
            "title",
            "email",
            "number",
            "status",
            "amount",
            "total",
            "created_at",
            "due_date",
            "expense_date",
        }
    }
    col = allowed.get(sort, model.created_at)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = db.scalars(
        statement.order_by(col.asc() if order == "asc" else col.desc(), model.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [serializer(x) for x in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def invoice_json(db, invoice):
    result = serialize(invoice)
    result["items"] = [
        serialize(x)
        for x in db.scalars(
            select(InvoiceItem).where(
                InvoiceItem.invoice_id == invoice.id,
                InvoiceItem.organization_id == invoice.organization_id,
            )
        ).all()
    ]
    result["balance"] = str(cents(invoice.total - invoice.paid_amount))
    result["amount"] = str(invoice.total)
    return result


def assign_items(db, invoice, items):
    db.execute(
        delete(InvoiceItem).where(
            InvoiceItem.invoice_id == invoice.id,
            InvoiceItem.organization_id == invoice.organization_id,
        )
    )
    subtotal, tax = Decimal("0.00"), Decimal("0.00")
    for item in items:
        raw = item.model_dump() if isinstance(item, BaseModel) else item
        line_subtotal = cents(raw["quantity"] * raw["unit_price"])
        line_tax = cents(line_subtotal * raw["tax_rate"] / Decimal("100"))
        line_total = line_subtotal + line_tax
        subtotal += line_subtotal
        tax += line_tax
        if subtotal + tax >= Decimal("10000000000000000"):
            raise HTTPException(422, "Invoice total is outside the supported amount range.")
        db.add(
            InvoiceItem(
                organization_id=invoice.organization_id,
                invoice_id=invoice.id,
                **raw,
                subtotal=line_subtotal,
                tax=line_tax,
                total=line_total,
            )
        )
    invoice.subtotal, invoice.tax, invoice.total = subtotal, tax, subtotal + tax


def currency_guard(ctx, currency):
    # Separate currencies are allowed; reporting never sums different currencies together.
    if len(currency) != 3 or not currency.isalpha() or not currency.isupper():
        raise HTTPException(422, "Use a three-letter uppercase currency code.")


@router.get("/orgs/{org_id}/invoices")
def list_invoices(
    org_id: str,
    ctx: TenantContext = Depends(require_tenant("finance.read")),
    db: Session = Depends(get_db),
    q: str = "",
    status: str = "",
    sort: str = "created_at",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    return collection(
        db,
        select(Invoice).where(Invoice.organization_id == org_id, Invoice.archived_at.is_(None)),
        Invoice,
        q,
        status,
        sort,
        order,
        page,
        page_size,
        lambda x: invoice_json(db, x),
    )


@router.post("/orgs/{org_id}/invoices", status_code=201)
def create_invoice(
    org_id: str,
    payload: InvoiceInput,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    customer = scoped(db, Customer, org_id, payload.customer_id)
    values = payload.model_dump(exclude={"items"})
    invoice = Invoice(
        id=str(uuid4()),
        organization_id=org_id,
        **values,
        created_by=ctx.user.id,
        customer_name=customer.name,
        customer_email=customer.email,
    )
    db.add(invoice)
    db.flush()
    assign_items(db, invoice, payload.items)
    audit(db, ctx.user.id, "invoice.created", org_id, "invoice", invoice.id)
    db.commit()
    return invoice_json(db, invoice)


@router.get("/orgs/{org_id}/invoices/{identifier}")
def get_invoice(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.read")),
    db: Session = Depends(get_db),
):
    invoice = scoped(db, Invoice, org_id, identifier)
    result = invoice_json(db, invoice)
    result["payments"] = [
        serialize(x)
        for x in db.scalars(
            select(Payment).where(
                Payment.organization_id == org_id, Payment.invoice_id == identifier
            )
        ).all()
    ]
    return result


@router.patch("/orgs/{org_id}/invoices/{identifier}")
def update_invoice(
    org_id: str,
    identifier: str,
    payload: InvoicePatch,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    invoice = scoped(db, Invoice, org_id, identifier, lock=True)
    if invoice.status != "draft":
        raise HTTPException(
            409,
            "Issued invoices are immutable. Create a corrected invoice or record an audited payment.",
        )
    values = payload.model_dump(exclude_unset=True, exclude={"items"})
    for key, value in values.items():
        if value is None and key != "due_date":
            raise HTTPException(422, f"{key} cannot be empty.")
    if values.get("customer_id"):
        customer = scoped(db, Customer, org_id, values["customer_id"])
        invoice.customer_name, invoice.customer_email = customer.name, customer.email
    for key, value in values.items():
        setattr(invoice, key, value)
    if payload.items is not None:
        assign_items(db, invoice, payload.items)
    audit(db, ctx.user.id, "invoice.updated", org_id, "invoice", invoice.id)
    db.commit()
    return invoice_json(db, invoice)


@router.delete("/orgs/{org_id}/invoices/{identifier}")
def archive_invoice(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    invoice = scoped(db, Invoice, org_id, identifier, lock=True)
    if invoice.status != "draft":
        raise HTTPException(
            409, "Issued invoices are retained for financial history and cannot be archived."
        )
    invoice.archived_at = now()
    audit(db, ctx.user.id, "invoice.archived", org_id, "invoice", identifier)
    db.commit()
    return {"ok": True}


@router.post("/orgs/{org_id}/invoices/{identifier}/issue")
def issue_invoice(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    # Lock the organization even before the first sequence row exists: concurrent first issues serialize.
    db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    invoice = scoped(db, Invoice, org_id, identifier, lock=True)
    if invoice.status != "draft":
        return invoice_json(db, invoice)
    if invoice.total <= 0:
        raise HTTPException(422, "An issued invoice must have a positive total.")
    sequence = db.get(InvoiceSequence, org_id)
    if sequence is None:
        sequence = InvoiceSequence(organization_id=org_id, next_number=1)
        db.add(sequence)
        db.flush()
    invoice.number = f"MF-{sequence.next_number:06d}"
    sequence.next_number += 1
    invoice.status, invoice.issued_at = "issued", now()
    audit(
        db, ctx.user.id, "invoice.issued", org_id, "invoice", identifier, {"number": invoice.number}
    )
    db.commit()
    return invoice_json(db, invoice)


@router.post("/orgs/{org_id}/invoices/{identifier}/payments", status_code=201)
def record_payment(
    org_id: str,
    identifier: str,
    payload: PaymentInput,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    invoice = scoped(db, Invoice, org_id, identifier, lock=True)
    existing = db.scalar(
        select(Payment).where(
            Payment.organization_id == org_id, Payment.reference == payload.reference
        )
    )
    if existing:
        if (
            existing.invoice_id == identifier
            and existing.amount == payload.amount
            and existing.method == payload.method
        ):
            return serialize(existing)
        raise HTTPException(
            409, "This payment reference was already recorded for another operation."
        )
    if invoice.status not in {"issued", "partially_paid"}:
        raise HTTPException(409, "Only outstanding issued invoices accept a payment record.")
    if payload.amount > invoice.total - invoice.paid_amount:
        raise HTTPException(422, "Payment exceeds the outstanding invoice balance.")
    payment = Payment(
        organization_id=org_id,
        invoice_id=identifier,
        currency=invoice.currency,
        recorded_by=ctx.user.id,
        **payload.model_dump(),
    )
    db.add(payment)
    invoice.paid_amount = cents(invoice.paid_amount + payload.amount)
    invoice.status = "paid" if invoice.paid_amount == invoice.total else "partially_paid"
    audit(
        db,
        ctx.user.id,
        "payment.manually_recorded",
        org_id,
        "invoice",
        identifier,
        {"amount": str(payload.amount), "reference": payload.reference, "method": payload.method},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "This payment reference was already recorded. Refresh the invoice."
        )
    return serialize(payment)


def render_invoice_pdf(db, invoice, organization):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    stream = BytesIO()
    document = SimpleDocTemplate(
        stream,
        pagesize=(210 * mm, 297 * mm),
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Invoice {invoice.number or 'Draft'}",
    )
    styles = getSampleStyleSheet()
    para = lambda s: Paragraph(escape(str(s)).replace("\n", "<br/>"), styles["BodyText"])
    story = [
        Paragraph(escape(organization.name), styles["Title"]),
        Spacer(1, 8 * mm),
        Paragraph(f"Invoice {escape(invoice.number or 'DRAFT')}", styles["Heading1"]),
        para(invoice.title),
        Spacer(1, 5 * mm),
        para(f"Bill to: {invoice.customer_name}"),
        para(invoice.customer_email),
        para(
            f"Status: {invoice.status} | Currency: {invoice.currency} | Due: {invoice.due_date or 'Not set'}"
        ),
        Spacer(1, 7 * mm),
    ]
    rows = [["Description", "Qty", "Unit price", "Tax %", "Total"]]
    for item in db.scalars(
        select(InvoiceItem).where(
            InvoiceItem.organization_id == invoice.organization_id,
            InvoiceItem.invoice_id == invoice.id,
        )
    ).all():
        rows.append(
            [
                para(item.description),
                str(item.quantity),
                str(item.unit_price),
                str(item.tax_rate),
                str(item.total),
            ]
        )
    rows.extend(
        [
            ["Subtotal", "", "", "", str(invoice.subtotal)],
            ["Tax", "", "", "", str(invoice.tax)],
            ["Total", "", "", "", str(invoice.total)],
            ["Paid", "", "", "", str(invoice.paid_amount)],
            ["Balance", "", "", "", str(cents(invoice.total - invoice.paid_amount))],
        ]
    )
    table = Table(
        rows, colWidths=[82 * mm, 16 * mm, 27 * mm, 20 * mm, 29 * mm], repeatRows=1, hAlign="LEFT"
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#082630")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -5), (-1, -1), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#00c5a3")),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#e1e6ea")),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 7 * mm),
            para(invoice.notes or ""),
            Spacer(1, 5 * mm),
            para(
                "Generated by MayaFlow. This document records operational billing and is not a statutory accounting filing."
            ),
        ]
    )
    document.build(story)
    return stream.getvalue()


@router.get("/orgs/{org_id}/invoices/{identifier}/pdf")
def invoice_pdf(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.read")),
    db: Session = Depends(get_db),
):
    invoice = scoped(db, Invoice, org_id, identifier)
    return Response(
        render_invoice_pdf(db, invoice, ctx.organization),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="invoice-{invoice.number or invoice.id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


def validate_relations(db, org_id, model, values, current=None):
    merged = {**(serialize(current) if current else {}), **values}
    if merged.get("customer_id"):
        scoped(db, Customer, org_id, merged["customer_id"])
    if merged.get("service_request_id"):
        request = scoped(db, ServiceRequest, org_id, merged["service_request_id"])
        if request.customer_id != merged.get("customer_id"):
            raise HTTPException(
                422, "The quotation customer must match the service request customer."
            )
    if model is Agent:
        if values.get("email"):
            values["email"] = str(values["email"]).lower()
        if merged.get("user_id"):
            member = db.scalar(
                select(Membership).where(
                    Membership.organization_id == org_id,
                    Membership.user_id == merged["user_id"],
                    Membership.role == "agent",
                )
            )
            user = db.get(User, merged["user_id"])
            if not member or not user or user.email.lower() != str(merged["email"]).lower():
                raise HTTPException(
                    422,
                    "Link only an invited agent account with a matching email in this organization.",
                )
    if merged.get("agent_id"):
        scoped(db, Agent, org_id, merged["agent_id"])
    if merged.get("referral_id"):
        referral = scoped(db, Referral, org_id, merged["referral_id"])
        if referral.agent_id != merged.get("agent_id"):
            raise HTTPException(422, "The commission must belong to the referral’s agent.")
    if merged.get("invoice_id"):
        invoice = scoped(db, Invoice, org_id, merged["invoice_id"])
        if invoice.currency != merged.get("currency"):
            raise HTTPException(422, "Commission currency must match the associated invoice.")
        if merged.get("referral_id"):
            referral = scoped(db, Referral, org_id, merged["referral_id"])
            if referral.customer_id and referral.customer_id != invoice.customer_id:
                raise HTTPException(422, "The invoice customer must match the referral customer.")
    return values


def sync_agent_membership(db, agent):
    if agent.user_id:
        member = db.scalar(
            select(Membership).where(
                Membership.organization_id == agent.organization_id,
                Membership.user_id == agent.user_id,
                Membership.role == "agent",
            )
        )
        if member:
            member.is_active = agent.status == "active"


def install_crud(resource, model, schema, permission):
    patch_schema = create_model(
        schema.__name__ + "Patch",
        __base__=StrictBody,
        **{name: (field.annotation | None, None) for name, field in schema.model_fields.items()},
    )

    # Revalidate a merged full schema on PATCH to retain all original field constraints.
    def listing(
        org_id: str,
        ctx: TenantContext = Depends(require_tenant(permission + ".read")),
        db: Session = Depends(get_db),
        q: str = "",
        status: str = "",
        sort: str = "created_at",
        order: Literal["asc", "desc"] = "desc",
        page: int = Query(1, ge=1),
        page_size: int = Query(25, ge=1, le=200),
    ):
        return collection(
            db,
            select(model).where(model.organization_id == org_id, model.archived_at.is_(None)),
            model,
            q,
            status,
            sort,
            order,
            page,
            page_size,
        )

    def get_one(
        org_id: str,
        identifier: str,
        ctx: TenantContext = Depends(require_tenant(permission + ".read")),
        db: Session = Depends(get_db),
    ):
        return serialize(scoped(db, model, org_id, identifier))

    def creating(
        org_id: str,
        payload: schema,
        ctx: TenantContext = Depends(require_tenant(permission + ".write")),
        db: Session = Depends(get_db),
    ):
        ensure_writable(db, ctx.organization)
        values = validate_relations(db, org_id, model, payload.model_dump())
        if model is Expense:
            values["recorded_by"] = ctx.user.id
        record = model(**values, organization_id=org_id)
        db.add(record)
        try:
            db.flush()
            if model is Agent:
                sync_agent_membership(db, record)
            audit(db, ctx.user.id, resource + ".created", org_id, resource, record.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                409, "This record already exists or its associated record is no longer available."
            )
        return serialize(record)

    def updating(
        org_id: str,
        identifier: str,
        payload: patch_schema,
        ctx: TenantContext = Depends(require_tenant(permission + ".write")),
        db: Session = Depends(get_db),
    ):
        from pydantic import ValidationError

        ensure_writable(db, ctx.organization)
        record = scoped(db, model, org_id, identifier, lock=True)
        if model is Commission and record.status != "pending":
            raise HTTPException(
                409, "Approved commissions cannot be edited. Record a separate correction."
            )
        if model is Quotation and record.status in {"approved", "rejected"}:
            raise HTTPException(409, "Decided quotations cannot be edited. Create a new quotation.")
        changes = payload.model_dump(exclude_unset=True)
        combined = {key: getattr(record, key) for key in schema.model_fields}
        combined.update(changes)
        try:
            values = schema.model_validate(combined).model_dump()
        except ValidationError as exc:
            raise HTTPException(422, str(exc.errors()[0]["msg"]))
        values = validate_relations(db, org_id, model, values, record)
        for key, value in values.items():
            setattr(record, key, value)
        if model is Agent:
            sync_agent_membership(db, record)
        audit(db, ctx.user.id, resource + ".updated", org_id, resource, record.id)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This record conflicts with an existing record.")
        return serialize(record)

    def archiving(
        org_id: str,
        identifier: str,
        ctx: TenantContext = Depends(require_tenant(permission + ".write")),
        db: Session = Depends(get_db),
    ):
        ensure_writable(db, ctx.organization)
        record = scoped(db, model, org_id, identifier, lock=True)
        if model is Commission and record.status in {"approved", "paid"}:
            raise HTTPException(409, "Approved or paid commission records are retained for audit.")
        if model is Quotation and record.status == "approved":
            raise HTTPException(409, "Approved quotations are retained for audit.")
        record.archived_at = now()
        if model is Agent:
            record.status = "suspended"
            sync_agent_membership(db, record)
        audit(db, ctx.user.id, resource + ".archived", org_id, resource, record.id)
        db.commit()
        return {"ok": True}

    for func_, suffix, method, code in [
        (listing, "", "GET", 200),
        (creating, "", "POST", 201),
        (get_one, "/{identifier}", "GET", 200),
        (updating, "/{identifier}", "PATCH", 200),
        (archiving, "/{identifier}", "DELETE", 200),
    ]:
        func_.__name__ = (
            method.lower() + "_" + resource.replace("-", "_") + ("_item" if suffix else "")
        )
        router.add_api_route(
            "/orgs/{org_id}/" + resource + suffix, func_, methods=[method], status_code=code
        )


install_crud("expenses", Expense, ExpenseInput, "finance")
install_crud("quotations", Quotation, QuotationInput, "finance")
install_crud("agents", Agent, AgentInput, "agents")
install_crud("referrals", Referral, ReferralInput, "agents")
install_crud("commissions", Commission, CommissionInput, "finance")


@router.post("/orgs/{org_id}/quotations/{identifier}/approve")
def approve_quotation(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    quotation = scoped(db, Quotation, org_id, identifier, lock=True)
    if quotation.status == "approved":
        return serialize(quotation)
    if quotation.status != "sent":
        raise HTTPException(409, "Only sent quotations can be approved.")
    if quotation.valid_until and quotation.valid_until < date.today():
        raise HTTPException(409, "This quotation has expired.")
    quotation.status, quotation.decided_by, quotation.decided_at = "approved", ctx.user.id, now()
    if quotation.service_request_id:
        request = scoped(db, ServiceRequest, org_id, quotation.service_request_id)
        if request.status in {"submitted", "quoted"}:
            request.status = "approved"
    audit(db, ctx.user.id, "quotation.approved", org_id, "quotation", identifier)
    db.commit()
    return serialize(quotation)


@router.post("/orgs/{org_id}/commissions/{identifier}/approve")
def approve_commission(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    commission = scoped(db, Commission, org_id, identifier, lock=True)
    if commission.status != "pending":
        raise HTTPException(409, "Only pending commissions can be approved.")
    commission.status, commission.approved_by, commission.approved_at = (
        "approved",
        ctx.user.id,
        now(),
    )
    audit(
        db,
        ctx.user.id,
        "commission.approved",
        org_id,
        "commission",
        identifier,
        {"amount": str(commission.amount), "rule": commission.rule_description},
    )
    db.commit()
    return serialize(commission)


@router.post("/orgs/{org_id}/commissions/{identifier}/payouts")
def record_payout(
    org_id: str,
    identifier: str,
    payload: PayoutInput,
    ctx: TenantContext = Depends(require_tenant("finance.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    commission = scoped(db, Commission, org_id, identifier, lock=True)
    if commission.status != "approved":
        raise HTTPException(
            409, "Approve the commission before recording a completed external payout."
        )
    commission.status, commission.payout_reference, commission.paid_at = (
        "paid",
        payload.reference,
        now(),
    )
    audit(
        db,
        ctx.user.id,
        "commission.external_payout_recorded",
        org_id,
        "commission",
        identifier,
        {"reference": payload.reference},
    )
    db.commit()
    return {
        **serialize(commission),
        "notice": "External payout recorded. MayaFlow did not transfer funds.",
    }
