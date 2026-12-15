"""Tenant-scoped, permission-filtered operational reports and exports."""

import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from io import BytesIO, StringIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import TenantContext, require_tenant
from ..models import Customer, Project, Task, ServiceRequest, Membership, User, serialize, utcnow
from ..models_commercial import Invoice, Expense, Payment, Agent, Referral

router = APIRouter(tags=["Reports"])


def period(from_date: date | None, to_date: date | None):
    # Creation timestamps and date-filter boundaries are UTC. Server-local
    # calendar dates can otherwise exclude today's records after UTC midnight.
    end = to_date or utcnow().date()
    start = from_date or end.replace(day=1) - timedelta(days=150)
    start = start if from_date else start.replace(day=1)
    if start > end:
        raise HTTPException(422, "Start date must be on or before end date.")
    if (end - start).days > 3653:
        raise HTTPException(
            422,
            "Choose a report period of ten years or less; use consecutive exports for longer histories.",
        )
    return (
        start,
        end,
        datetime.combine(start, time.min, timezone.utc),
        datetime.combine(end + timedelta(days=1), time.min, timezone.utc),
    )


def month_expr(db, column):
    return (
        func.strftime("%Y-%m", column)
        if db.bind.dialect.name == "sqlite"
        else func.to_char(column, "YYYY-MM")
    )


def report_data(
    db: Session, ctx: TenantContext, from_date: date | None = None, to_date: date | None = None
):
    start, end, start_dt, end_dt = period(from_date, to_date)
    org_id = ctx.organization.id
    try:
        today = utcnow().astimezone(ZoneInfo(ctx.organization.timezone)).date()
    except ZoneInfoNotFoundError:
        today = utcnow().date()

    def scope(model, dated=True):
        clauses = [model.organization_id == org_id]
        if hasattr(model, "archived_at"):
            clauses.append(model.archived_at.is_(None))
        if dated:
            clauses.extend([model.created_at >= start_dt, model.created_at < end_dt])
        return clauses

    def counts(model):
        return [
            {"name": status, "value": count}
            for status, count in db.execute(
                select(model.status, func.count()).where(*scope(model)).group_by(model.status)
            )
        ]

    metrics: dict = {}
    result = {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "currency": ctx.organization.currency,
        "has_finance": "finance.read" in ctx.permissions,
        "basis": "Operational activity by creation date; cash receipts by recorded payment date. Financial totals include only the workspace reporting currency; currency breakdowns are separate.",
        "metrics": metrics,
        "revenue_trend": [],
        "customer_acquisition": [],
        "project_status": [],
        "task_status": [],
        "service_performance": [],
        "employee_productivity": [],
        "agent_referrals": [],
        "outstanding_invoices": [],
    }
    if "customers.read" in ctx.permissions:
        metrics["customers"] = (
            db.scalar(select(func.count()).select_from(Customer).where(*scope(Customer))) or 0
        )
        m = month_expr(db, Customer.created_at)
        result["customer_acquisition"] = [
            {"month": month, "customers": count}
            for month, count in db.execute(
                select(m, func.count()).where(*scope(Customer)).group_by(m).order_by(m)
            )
        ]
    if "projects.read" in ctx.permissions:
        result["project_status"] = counts(Project)
        metrics["active_projects"] = (
            db.scalar(
                select(func.count())
                .select_from(Project)
                .where(*scope(Project), Project.status.notin_(["completed", "on_hold"]))
            )
            or 0
        )
    if "tasks.read" in ctx.permissions:
        result["task_status"] = counts(Task)
        statuses = {r["name"]: r["value"] for r in result["task_status"]}
        metrics["completed_tasks"] = statuses.get("done", 0)
        metrics["pending_tasks"] = sum(statuses.values()) - metrics["completed_tasks"]
        metrics["task_completion_rate"] = round(
            100 * metrics["completed_tasks"] / max(sum(statuses.values()), 1), 1
        )
        metrics["overdue_tasks"] = (
            db.scalar(
                select(func.count())
                .select_from(Task)
                .where(*scope(Task), Task.status != "done", Task.due_date < today)
            )
            or 0
        )
        if "members.read" in ctx.permissions:
            result["employee_productivity"] = [
                {"user_id": uid, "name": name, "completed_tasks": completed}
                for uid, name, completed in db.execute(
                    select(User.id, User.name, func.count(Task.id))
                    .join(Task, Task.assignee_id == User.id)
                    .where(*scope(Task), Task.status == "done")
                    .group_by(User.id, User.name)
                    .order_by(func.count(Task.id).desc())
                )
            ]
    if "services.read" in ctx.permissions:
        result["service_performance"] = counts(ServiceRequest)
        metrics["open_requests"] = sum(
            r["value"]
            for r in result["service_performance"]
            if r["name"] not in {"completed", "cancelled"}
        )
    if "members.read" in ctx.permissions:
        metrics["employees"] = (
            db.scalar(
                select(func.count())
                .select_from(Membership)
                .where(
                    Membership.organization_id == org_id,
                    Membership.is_active.is_(True),
                    Membership.role.notin_(["customer", "agent"]),
                )
            )
            or 0
        )
    if "agents.read" in ctx.permissions:
        result["agent_referrals"] = [
            {"agent_id": aid, "name": name, "referrals": count}
            for aid, name, count in db.execute(
                select(Agent.id, Agent.name, func.count(Referral.id))
                .join(Referral, Referral.agent_id == Agent.id)
                .where(*scope(Referral), Agent.organization_id == org_id)
                .group_by(Agent.id, Agent.name)
                .order_by(func.count(Referral.id).desc())
            )
        ]
    if "finance.read" in ctx.permissions:
        currency = ctx.organization.currency
        payments = [
            Payment.organization_id == org_id,
            Payment.created_at >= start_dt,
            Payment.created_at < end_dt,
            Payment.status.in_(["recorded", "succeeded", "paid"]),
        ]
        expenses = [
            Expense.organization_id == org_id,
            Expense.archived_at.is_(None),
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        ]
        revenue_by_currency = {
            c: str(v)
            for c, v in db.execute(
                select(Payment.currency, func.sum(Payment.amount))
                .where(*payments)
                .group_by(Payment.currency)
            )
        }
        expenses_by_currency = {
            c: str(v)
            for c, v in db.execute(
                select(Expense.currency, func.sum(Expense.amount))
                .where(*expenses)
                .group_by(Expense.currency)
            )
        }
        metrics["revenue"] = revenue_by_currency.get(currency, "0.00")
        metrics["expenses"] = expenses_by_currency.get(currency, "0.00")
        metrics["net_cash"] = str(Decimal(metrics["revenue"]) - Decimal(metrics["expenses"]))
        open_filters = [
            Invoice.organization_id == org_id,
            Invoice.archived_at.is_(None),
            Invoice.status.in_(["issued", "partially_paid"]),
            Invoice.total > Invoice.paid_amount,
        ]
        metrics["outstanding"] = str(
            db.scalar(
                select(func.coalesce(func.sum(Invoice.total - Invoice.paid_amount), 0)).where(
                    *open_filters, Invoice.currency == currency
                )
            )
        )
        result["revenue_by_currency"] = revenue_by_currency
        result["expenses_by_currency"] = expenses_by_currency
        pm, em = month_expr(db, Payment.created_at), month_expr(db, Expense.expense_date)
        pmonths = dict(
            db.execute(
                select(pm, func.sum(Payment.amount))
                .where(*payments, Payment.currency == currency)
                .group_by(pm)
            ).all()
        )
        emonths = dict(
            db.execute(
                select(em, func.sum(Expense.amount))
                .where(*expenses, Expense.currency == currency)
                .group_by(em)
            ).all()
        )
        cursor = start.replace(day=1)
        while cursor <= end:
            key = cursor.strftime("%Y-%m")
            result["revenue_trend"].append(
                {
                    "month": key,
                    "revenue": str(pmonths.get(key, Decimal("0"))),
                    "expenses": str(emonths.get(key, Decimal("0"))),
                }
            )
            cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        result["outstanding_invoices_total"] = (
            db.scalar(select(func.count()).select_from(Invoice).where(*open_filters)) or 0
        )
        result["outstanding_invoices"] = [
            serialize(row)
            for row in db.scalars(
                select(Invoice).where(*open_filters).order_by(Invoice.due_date).limit(100)
            )
        ]
        result["outstanding_invoices_note"] = (
            "First 100 open invoices; the Finance module provides complete paginated records."
        )
    return result


@router.get("/orgs/{org_id}/reports")
def reports(
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    ctx: TenantContext = Depends(require_tenant("reports.read")),
    db: Session = Depends(get_db),
):
    return report_data(db, ctx, from_date, to_date)


def csv_safe(value):
    text = str(value)
    return (
        "'" + text
        if text.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@"))
        or text.startswith(("\t", "\r", "\n"))
        else text
    )


@router.get("/orgs/{org_id}/reports/export")
def export_report(
    format: str = Query("csv", pattern="^(csv|pdf)$"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    ctx: TenantContext = Depends(require_tenant("reports.read")),
    db: Session = Depends(get_db),
):
    data = report_data(db, ctx, from_date, to_date)
    rows = [["Period", data["from"] + " to " + data["to"]], ["Currency", data["currency"]]]
    rows.extend([[key.replace("_", " ").title(), value] for key, value in data["metrics"].items()])
    if format == "csv":
        stream = StringIO()
        writer = csv.writer(stream)
        writer.writerow(["Metric", "Value"])
        writer.writerows([[csv_safe(c) for c in row] for row in rows])
        writer.writerow([])
        writer.writerow(["Month", "Revenue", "Expenses", "Currency"])
        for item in data["revenue_trend"]:
            writer.writerow([item["month"], item["revenue"], item["expenses"], data["currency"]])
        return Response(
            "\ufeff" + stream.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="mayaflow-report.csv"'},
        )
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    output = BytesIO()
    styles = getSampleStyleSheet()
    story = [
        Paragraph("MayaFlow | Business performance", styles["Title"]),
        Paragraph(escape(ctx.organization.name), styles["Heading2"]),
        Spacer(1, 0.2 * inch),
    ]
    table = Table(
        [
            [Paragraph(escape(str(c)), styles["BodyText"]) for c in row]
            for row in [["Metric", "Value"]] + rows
        ],
        colWidths=[3.8 * inch, 2.5 * inch],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#def7f0")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce4e8")),
            ]
        )
    )
    story.extend(
        [table, Spacer(1, 0.25 * inch), Paragraph(escape(data["basis"]), styles["BodyText"])]
    )
    SimpleDocTemplate(output, title="MayaFlow business performance report").build(story)
    return Response(
        output.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="mayaflow-report.pdf"'},
    )
