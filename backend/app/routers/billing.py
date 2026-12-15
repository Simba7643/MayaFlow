"""Configurable subscription plans and verified provider payment workflows.

Redirects never provision access. Webhooks authenticate their raw bytes, retrieve
provider state, and atomically deduplicate before changing entitlements.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import calendar
import hashlib
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from ..config import settings
from ..database import get_db
from ..deps import TenantContext, require_tenant
from ..models import Membership, Organization, aware, serialize
from ..models_commercial import (
    BillingCheckout,
    BillingTransaction,
    PaymentEvent,
    Subscription,
    SubscriptionPlan,
    SubscriptionPrice,
)
from ..providers.payments import (
    StripeProvider,
    ChapaProvider,
    provider_status,
    minor_units,
    verify_stripe_signature,
    verify_chapa_signature,
)
from ..security import audit
from .finance import StrictBody, now

router = APIRouter(tags=["Subscriptions and billing"])


def billing_tenant_scope(db, organization_id):
    # Webhooks/admin actions have no membership dependency, but activity writes remain RLS scoped.
    db.info["organization_id"] = organization_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.organization_id', :org, true)"), {"org": organization_id}
        )


def valid_minor_amount(value, expected):
    try:
        return (
            not isinstance(value, bool)
            and Decimal(str(value)).is_finite()
            and Decimal(str(value)) == Decimal(expected)
        )
    except (InvalidOperation, ValueError, TypeError):
        return False


def active_prepaid(subscription):
    return bool(
        subscription
        and subscription.provider == "chapa"
        and subscription.status == "active"
        and subscription.current_period_end
        and aware(subscription.current_period_end) > now()
    )


def plan_json(plan, admin=False):
    data = serialize(plan)
    data["stripe_monthly_configured"] = bool(plan.stripe_monthly_price_id)
    data["stripe_annual_configured"] = bool(plan.stripe_annual_price_id)
    if not admin:
        data.pop("stripe_monthly_price_id", None)
        data.pop("stripe_annual_price_id", None)
    return data


@router.get("/plans")
def list_plans(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.sort_order)
    ).all()
    return {
        "items": [plan_json(p) for p in rows],
        "total": len(rows),
        "page": 1,
        "page_size": len(rows) or 25,
    }


@router.get("/orgs/{org_id}/billing")
def billing_status(
    org_id: str,
    ctx: TenantContext = Depends(require_tenant("billing.read")),
    db: Session = Depends(get_db),
):
    subscription = db.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    transactions = db.scalars(
        select(BillingTransaction)
        .where(BillingTransaction.organization_id == org_id)
        .order_by(BillingTransaction.created_at.desc())
        .limit(100)
    ).all()
    return {
        "organization": serialize(ctx.organization),
        "subscription": serialize(subscription),
        "plans": list_plans(db)["items"],
        "providers": provider_status(),
        "transactions": [serialize(t) for t in transactions],
        "read_only": not (
            (
                ctx.organization.subscription_status == "trialing"
                and ctx.organization.trial_ends_at
                and aware(ctx.organization.trial_ends_at) > now()
            )
            or (
                ctx.organization.subscription_status == "active"
                and ctx.organization.subscription_ends_at
                and aware(ctx.organization.subscription_ends_at) > now()
            )
        ),
    }


class CheckoutInput(StrictBody):
    plan_slug: str = Field(min_length=1, max_length=80)
    interval: Literal["monthly", "annual"] = "monthly"
    provider: Literal["stripe", "chapa"] = "stripe"


@router.post("/orgs/{org_id}/billing/checkout")
def checkout(
    org_id: str,
    payload: CheckoutInput,
    ctx: TenantContext = Depends(require_tenant("billing.write")),
    db: Session = Depends(get_db),
):
    status = provider_status()[payload.provider]
    if not status["configured"]:
        raise HTTPException(503, status["reason"])
    plan = db.scalar(
        select(SubscriptionPlan).where(
            SubscriptionPlan.slug == payload.plan_slug, SubscriptionPlan.is_active.is_(True)
        )
    )
    if not plan:
        raise HTTPException(404, "Subscription plan not found.")
    amount = plan.monthly_price if payload.interval == "monthly" else plan.annual_price
    if amount is None:
        raise HTTPException(
            409,
            "This plan requires a sales agreement. Use Contact to arrange Enterprise onboarding.",
        )
    if amount <= 0:
        raise HTTPException(409, "Configure a positive subscription price before opening checkout.")
    if payload.provider == "chapa" and minor_units(amount) < 100:
        raise HTTPException(422, "Chapa V2 requires at least 100 minor currency units.")
    count = (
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
    if plan.employee_limit is not None and count > plan.employee_limit:
        raise HTTPException(
            409,
            f"This plan supports {plan.employee_limit} active team members. Deactivate seats before changing to this plan.",
        )
    # Organization lock serializes pending checkout creation and protects against double-click subscriptions.
    db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    subscription = db.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if (
        subscription
        and subscription.provider == "stripe"
        and subscription.external_subscription_id
        and subscription.status not in {"canceled", "incomplete_expired"}
    ):
        raise HTTPException(
            409, "Manage the existing Stripe subscription through the secure billing portal."
        )
    if active_prepaid(subscription):
        if payload.provider != "chapa":
            raise HTTPException(
                409,
                "This workspace has active Chapa prepaid access. Change payment providers after the paid period ends or arrange a reviewed transfer with support.",
            )
        if subscription.plan_slug != plan.slug or subscription.interval != payload.interval:
            raise HTTPException(
                409,
                "An active prepaid period can be renewed on the same plan. Change plans when the current period ends or arrange a reviewed credit with support.",
            )
    pending = db.scalar(
        select(BillingCheckout)
        .where(
            BillingCheckout.organization_id == org_id,
            BillingCheckout.status.in_(["initializing", "pending"]),
            BillingCheckout.created_at > now() - timedelta(hours=23),
        )
        .order_by(BillingCheckout.created_at.desc())
        .with_for_update()
    )
    if pending:
        if (
            pending.plan_slug != payload.plan_slug
            or pending.interval != payload.interval
            or pending.provider != payload.provider
        ):
            raise HTTPException(
                409,
                "A different checkout is already pending. Cancel it from billing before choosing another plan.",
            )
        if pending.checkout_url:
            return {
                "url": pending.checkout_url,
                "checkout_id": pending.id,
                "payment_confirmed": False,
            }
        attempt = pending
    else:
        # Chapa merchant references are at most 20 chars. This random reference is also the provider idempotency key.
        attempt = BillingCheckout(
            id=str(uuid4()),
            organization_id=org_id,
            user_id=ctx.user.id,
            provider=payload.provider,
            plan_slug=plan.slug,
            interval=payload.interval,
            amount=amount,
            currency=plan.currency,
            reference="mf" + uuid4().hex[:18],
            status="initializing",
            expires_at=now() + timedelta(hours=23),
        )
        db.add(attempt)
    audit(
        db,
        ctx.user.id,
        "billing.checkout.started",
        org_id,
        "billing_checkout",
        attempt.id,
        {"provider": payload.provider, "plan": plan.slug, "interval": payload.interval},
    )
    db.commit()  # Persist idempotency reference before the provider network operation.
    provider = StripeProvider() if payload.provider == "stripe" else ChapaProvider()
    try:
        result = provider.initialize(attempt, plan, ctx.user, subscription)
        attempt.provider_id, attempt.checkout_url, attempt.status = (
            result.provider_id,
            result.url,
            "pending",
        )
        db.commit()
    except HTTPException:
        # Keep initializing state so retry uses the SAME provider idempotency key after an uncertain network result.
        raise
    return {"url": result.url, "checkout_id": attempt.id, "payment_confirmed": False}


@router.get("/orgs/{org_id}/billing/checkouts")
def pending_checkouts(
    org_id: str,
    ctx: TenantContext = Depends(require_tenant("billing.read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(BillingCheckout)
        .where(
            BillingCheckout.organization_id == org_id,
            BillingCheckout.status.in_(["initializing", "pending"]),
            BillingCheckout.expires_at > now(),
        )
        .order_by(BillingCheckout.created_at.desc())
    ).all()
    return {"items": [serialize(r) for r in rows], "total": len(rows), "page": 1, "page_size": 25}


@router.post("/orgs/{org_id}/billing/checkouts/{identifier}/cancel")
def cancel_checkout(
    org_id: str,
    identifier: str,
    ctx: TenantContext = Depends(require_tenant("billing.write")),
    db: Session = Depends(get_db),
):
    attempt = db.scalar(
        select(BillingCheckout)
        .where(BillingCheckout.id == identifier, BillingCheckout.organization_id == org_id)
        .with_for_update()
    )
    if not attempt:
        raise HTTPException(404, "Checkout not found.")
    if attempt.status not in {"initializing", "pending"}:
        raise HTTPException(409, "This checkout cannot be cancelled.")
    if attempt.provider == "stripe" and attempt.provider_id:
        StripeProvider().request(
            "POST",
            "/checkout/sessions/" + attempt.provider_id + "/expire",
            key="expire-" + attempt.reference,
        )
    elif attempt.provider == "chapa":
        # There is no invented cancel API. A live Chapa payment may still finish; prevent a second charge until expiry.
        raise HTTPException(
            409,
            "This Chapa checkout remains payable until it expires. Wait for expiry or contact your payment provider before creating another checkout.",
        )
    elif attempt.provider == "stripe" and not attempt.provider_id:
        raise HTTPException(
            409,
            "The provider response is uncertain. Retry the same checkout to reconcile it before cancellation.",
        )
    attempt.status = "cancelled"
    audit(db, ctx.user.id, "billing.checkout.cancelled", org_id, "billing_checkout", attempt.id)
    db.commit()
    return {"ok": True}


@router.post("/orgs/{org_id}/billing/portal")
def billing_portal(
    org_id: str,
    ctx: TenantContext = Depends(require_tenant("billing.write")),
    db: Session = Depends(get_db),
):
    sub = db.scalar(
        select(Subscription).where(
            Subscription.organization_id == org_id, Subscription.provider == "stripe"
        )
    )
    if not sub or not sub.external_customer_id:
        raise HTTPException(409, "There is no Stripe customer account for this workspace yet.")
    return {"url": StripeProvider().billing_portal(sub.external_customer_id)}


def stripe_id(value):
    return value.get("id") if isinstance(value, dict) else value


def locate_subscription_id(provider, kind, obj):
    if kind.startswith("customer.subscription."):
        return obj.get("id")
    if kind.startswith("checkout.session."):
        return stripe_id(obj.get("subscription"))
    if kind.startswith("invoice."):
        parent = obj.get("parent") or {}
        return stripe_id(
            obj.get("subscription")
            or (parent.get("subscription_details") or {}).get("subscription")
        )
    return None


def stripe_mode_valid(value):
    expected = settings.stripe_secret_key.startswith(("sk_live_", "rk_live_"))
    return isinstance(value, bool) and value == expected


def apply_stripe_event(event, db):
    if not stripe_mode_valid(event.get("livemode")):
        raise HTTPException(
            400, "Payment event environment does not match the configured merchant key."
        )
    if db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.provider == "stripe", PaymentEvent.event_id == event["id"]
        )
    ):
        return {"received": True, "duplicate": True}
    kind = event["type"]
    obj = (event.get("data") or {}).get("object") or {}
    provider = StripeProvider()
    sub_id = locate_subscription_id(provider, kind, obj)
    # Receipt/refund records remain financial history; unknown event types are acknowledged without side effects.
    if kind == "charge.refunded":
        charge = provider.request("GET", "/charges/" + str(obj.get("id", "")))
        invoice_id = stripe_id(charge.get("invoice"))
        transaction = db.scalar(
            select(BillingTransaction)
            .where(
                BillingTransaction.provider == "stripe",
                BillingTransaction.provider_reference == invoice_id,
            )
            .with_for_update()
        )
        if transaction:
            refunded = Decimal(str(charge.get("amount_refunded", 0))) / 100
            if (
                charge.get("currency", "").upper() != transaction.currency
                or refunded > transaction.amount
            ):
                raise HTTPException(
                    400, "Refund amount or currency does not match the recorded payment."
                )
            transaction.refunded_amount = refunded
            transaction.status = (
                "refunded" if refunded == transaction.amount else "partially_refunded"
            )
        db.add(
            PaymentEvent(
                provider="stripe",
                event_id=event["id"],
                event_type=kind,
                organization_id=transaction.organization_id if transaction else None,
                processed_at=now(),
                outcome="refund_recorded" if transaction else "unmapped_refund",
            )
        )
        db.commit()
        return {"received": True}
    if not sub_id:
        db.add(
            PaymentEvent(
                provider="stripe",
                event_id=event["id"],
                event_type=kind,
                processed_at=now(),
                outcome="ignored",
            )
        )
        db.commit()
        return {"received": True, "ignored": True}
    live = provider.subscription(sub_id)
    if not stripe_mode_valid(live.get("livemode")):
        raise HTTPException(400, "Subscription environment mismatch.")
    metadata = live.get("metadata") or {}
    org_id = metadata.get("organization_id")
    reference = metadata.get("checkout_reference")
    if not org_id or not reference:
        raise HTTPException(400, "Subscription lacks the expected MayaFlow checkout association.")
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    attempt = db.scalar(
        select(BillingCheckout)
        .where(
            BillingCheckout.organization_id == org_id,
            BillingCheckout.provider == "stripe",
            BillingCheckout.reference == reference,
        )
        .with_for_update()
    )
    if not org or not attempt:
        raise HTTPException(400, "Subscription does not match a recorded checkout.")
    billing_tenant_scope(db, org_id)
    sub = db.scalar(
        select(Subscription).where(Subscription.organization_id == org_id).with_for_update()
    )
    if active_prepaid(sub):
        # A delayed Stripe completion must not discard an existing prepaid period.
        raise HTTPException(
            409,
            "Active Chapa prepaid access conflicts with this Stripe subscription. Reconcile the provider payment before switching access.",
        )
    customer_id = stripe_id(live.get("customer"))
    if (
        sub
        and sub.provider == "stripe"
        and sub.external_subscription_id
        and sub.external_subscription_id != sub_id
    ):
        # A stale event from an earlier canceled subscription must never replace a newer active subscription.
        if sub.status not in {"canceled", "incomplete_expired"}:
            raise HTTPException(
                409, "A different subscription is already linked to this workspace."
            )
    if (
        sub
        and sub.provider == "stripe"
        and sub.external_customer_id
        and sub.external_customer_id != customer_id
    ):
        raise HTTPException(400, "Subscription customer mismatch.")
    items = (live.get("items") or {}).get("data") or []
    if len(items) != 1 or items[0].get("quantity") != 1:
        raise HTTPException(400, "Unexpected subscription items.")
    item = items[0]
    price = item.get("price") or {}
    plans = db.scalars(select(SubscriptionPlan)).all()
    matched = next(
        (
            (p, interval)
            for p in plans
            for interval, price_id in [
                ("monthly", p.stripe_monthly_price_id),
                ("annual", p.stripe_annual_price_id),
            ]
            if price_id and price_id == price.get("id")
        ),
        None,
    )
    historical = db.scalar(
        select(SubscriptionPrice).where(SubscriptionPrice.provider_price_id == price.get("id", ""))
    )
    if not matched and historical:
        plan = next((p for p in plans if p.slug == historical.plan_slug), None)
        if plan:
            matched = (plan, historical.interval)
    if not matched:
        raise HTTPException(400, "The subscription uses an unrecognized configured plan price.")
    plan, interval = matched
    expected_amount = (
        historical.amount
        if historical
        else (plan.monthly_price if interval == "monthly" else plan.annual_price)
    )
    expected_currency = historical.currency if historical else plan.currency
    if (
        expected_amount is None
        or price.get("unit_amount") != minor_units(expected_amount)
        or price.get("currency", "").upper() != expected_currency
    ):
        raise HTTPException(
            400, "Subscription amount or currency does not match the configured plan."
        )
    if (not sub or not sub.external_subscription_id) and (
        plan.slug != attempt.plan_slug
        or interval != attempt.interval
        or expected_currency != attempt.currency
        or expected_amount != attempt.amount
    ):
        raise HTTPException(
            400, "Initial subscription does not match the recorded checkout selection."
        )
    recurrence = price.get("recurring") or {}
    if (
        recurrence.get("interval") != ("month" if interval == "monthly" else "year")
        or recurrence.get("interval_count") != 1
    ):
        raise HTTPException(400, "Subscription interval does not match the configured plan.")
    current_invoice = live.get("latest_invoice")
    if isinstance(current_invoice, str):
        current_invoice = provider.request("GET", "/invoices/" + current_invoice)
    current_invoice = current_invoice or {}
    provider_status_value = live.get("status", "incomplete")
    if provider_status_value == "active":
        if (
            live.get("pause_collection")
            or current_invoice.get("status") != "paid"
            or current_invoice.get("paid") is False
            or current_invoice.get("amount_paid", 0) < current_invoice.get("amount_due", 0)
        ):
            provider_status_value = "past_due"
    period_start = item.get("current_period_start") or live.get("current_period_start")
    period_end = item.get("current_period_end") or live.get("current_period_end")
    if provider_status_value == "active" and (
        not period_end or int(period_end) <= int(now().timestamp())
    ):
        provider_status_value = "past_due"
    if sub is None:
        sub = Subscription(organization_id=org_id)
        db.add(sub)
    sub.plan_slug, sub.provider, sub.external_customer_id, sub.external_subscription_id = (
        plan.slug,
        "stripe",
        customer_id,
        sub_id,
    )
    sub.status, sub.interval, sub.currency, sub.unit_amount = (
        provider_status_value,
        interval,
        expected_currency,
        expected_amount,
    )
    sub.current_period_start = (
        datetime.fromtimestamp(int(period_start), timezone.utc) if period_start else None
    )
    sub.current_period_end = (
        datetime.fromtimestamp(int(period_end), timezone.utc) if period_end else None
    )
    sub.cancel_at_period_end = bool(live.get("cancel_at_period_end"))
    sub.last_provider_event_at = max(sub.last_provider_event_at or 0, int(event.get("created", 0)))
    # Stripe trials are not enabled by MayaFlow. Only the server-created app trial may grant free trial access.
    org.subscription_status = (
        provider_status_value if provider_status_value != "trialing" else "incomplete"
    )
    org.plan_slug = plan.slug
    org.subscription_ends_at = sub.current_period_end
    if provider_status_value == "active":
        attempt.status, attempt.completed_at = "completed", attempt.completed_at or now()
    if current_invoice.get("status") == "paid" and current_invoice.get("id"):
        ref = current_invoice["id"]
        if current_invoice.get("currency", "").upper() != expected_currency:
            raise HTTPException(400, "Invoice currency mismatch.")
        if not db.scalar(
            select(BillingTransaction).where(BillingTransaction.provider_reference == ref)
        ):
            url = current_invoice.get("hosted_invoice_url")
            if url and not url.startswith("https://invoice.stripe.com/"):
                url = None
            db.add(
                BillingTransaction(
                    organization_id=org_id,
                    provider="stripe",
                    provider_reference=ref,
                    amount=Decimal(str(current_invoice.get("amount_paid", 0))) / 100,
                    currency=expected_currency,
                    status="paid",
                    receipt_url=url,
                )
            )
    db.add(
        PaymentEvent(
            provider="stripe",
            event_id=event["id"],
            event_type=kind,
            organization_id=org_id,
            processed_at=now(),
            outcome=provider_status_value,
        )
    )
    audit(
        db,
        None,
        "billing.provider_state_verified",
        org_id,
        "subscription",
        sub.id,
        {"provider": "stripe", "status": provider_status_value, "event_id": event["id"]},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(
            select(PaymentEvent).where(
                PaymentEvent.provider == "stripe", PaymentEvent.event_id == event["id"]
            )
        ):
            return {"received": True, "duplicate": True}
        raise HTTPException(
            409, "The subscription changed concurrently. Provider delivery will be retried."
        )
    return {"received": True}


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if len(raw) > 1024 * 1024:
        raise HTTPException(413, "Webhook payload too large.")
    event = verify_stripe_signature(
        raw, request.headers.get("stripe-signature", ""), settings.stripe_webhook_secret
    )
    return await run_in_threadpool(apply_stripe_event, event, db)


def add_period(start, interval):
    # Calendar periods avoid accidental 30-day/365-day drift.
    months = 12 if interval == "annual" else 1
    absolute = start.year * 12 + (start.month - 1) + months
    year, month = absolute // 12, absolute % 12 + 1
    return start.replace(
        year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1])
    )


def apply_chapa_event(event, body_hash, db):
    if event.get("mode") != getattr(settings, "chapa_mode", "test"):
        raise HTTPException(
            400, "Payment event environment does not match the configured Chapa environment."
        )
    if db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.provider == "chapa", PaymentEvent.event_id == body_hash
        )
    ):
        return {"received": True, "duplicate": True}
    reference = event.get("merchant_reference")
    if not isinstance(reference, str) or len(reference) > 20:
        raise HTTPException(400, "Invalid merchant reference.")
    attempt = db.scalar(
        select(BillingCheckout)
        .where(BillingCheckout.provider == "chapa", BillingCheckout.reference == reference)
        .with_for_update()
    )
    if not attempt:
        raise HTTPException(400, "Unknown payment attempt.")
    if (
        event.get("webhook_type") != "payment"
        or event.get("event") != "payment.success"
        or event.get("status") != "success"
    ):
        db.add(
            PaymentEvent(
                provider="chapa",
                event_id=body_hash,
                event_type=str(event.get("event", "unknown"))[:100],
                organization_id=attempt.organization_id,
                processed_at=now(),
                outcome="recorded_no_fulfillment",
            )
        )
        db.commit()
        return {"received": True, "ignored": True}
    live = ChapaProvider().verify(reference)
    amount = live.get("amount")
    if (
        live.get("status") != "SUCCESS"
        or live.get("merchant_reference") != attempt.reference
        or live.get("currency") != attempt.currency
        or not valid_minor_amount(amount, minor_units(attempt.amount))
        or live.get("chapa_reference") != attempt.provider_id
    ):
        raise HTTPException(
            400, "Payment verification failed: amount, currency, status or reference mismatch."
        )
    if (
        event.get("currency") != attempt.currency
        or not valid_minor_amount(event.get("amount"), minor_units(attempt.amount))
        or event.get("chapa_reference") != attempt.provider_id
    ):
        raise HTTPException(400, "Webhook payment details do not match the recorded checkout.")
    org = db.scalar(
        select(Organization).where(Organization.id == attempt.organization_id).with_for_update()
    )
    if not org:
        raise HTTPException(400, "Payment workspace is unavailable.")
    if attempt.status == "completed":
        db.add(
            PaymentEvent(
                provider="chapa",
                event_id=body_hash,
                event_type=event["event"],
                organization_id=org.id,
                processed_at=now(),
                outcome="already_fulfilled",
            )
        )
        db.commit()
        return {"received": True, "duplicate": True}
    billing_tenant_scope(db, org.id)
    sub = db.scalar(
        select(Subscription).where(Subscription.organization_id == org.id).with_for_update()
    )
    if sub and sub.provider == "stripe" and sub.status not in {"canceled", "incomplete_expired"}:
        raise HTTPException(
            409,
            "A Stripe subscription is still linked. Reconcile the duplicate provider payment before granting access.",
        )
    if active_prepaid(sub) and (
        sub.plan_slug != attempt.plan_slug or sub.interval != attempt.interval
    ):
        # Older hosted checkouts can settle after a newer selection. Preserve the
        # already-paid plan instead of silently replacing it with that old choice.
        raise HTTPException(
            409,
            "This payment conflicts with the active prepaid plan or interval. Reconcile it with support before changing paid access.",
        )
    if sub is None:
        sub = Subscription(organization_id=org.id)
        db.add(sub)
    start = (
        max(now(), aware(org.subscription_ends_at))
        if org.subscription_status == "active" and org.subscription_ends_at
        else now()
    )
    end = add_period(start, attempt.interval)
    sub.provider, sub.plan_slug, sub.status, sub.interval = (
        "chapa",
        attempt.plan_slug,
        "active",
        attempt.interval,
    )
    sub.external_customer_id, sub.external_subscription_id = None, None
    sub.currency, sub.unit_amount = attempt.currency, attempt.amount
    sub.current_period_start, sub.current_period_end = start, end
    sub.cancel_at_period_end = True  # Prepaid; no automatic debit.
    org.plan_slug, org.subscription_status, org.subscription_ends_at = (
        attempt.plan_slug,
        "active",
        end,
    )
    attempt.status, attempt.completed_at = "completed", now()
    db.add(
        BillingTransaction(
            organization_id=org.id,
            provider="chapa",
            provider_reference=attempt.provider_id,
            amount=attempt.amount,
            currency=attempt.currency,
            status="paid",
        )
    )
    db.add(
        PaymentEvent(
            provider="chapa",
            event_id=body_hash,
            event_type=event["event"],
            organization_id=org.id,
            processed_at=now(),
            outcome="active",
        )
    )
    audit(
        db,
        None,
        "billing.prepaid_payment_verified",
        org.id,
        "billing_checkout",
        attempt.id,
        {"provider": "chapa", "reference": reference, "period_end": end.isoformat()},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(BillingCheckout).where(BillingCheckout.id == attempt.id))
        if existing and existing.status == "completed":
            return {"received": True, "duplicate": True}
        raise HTTPException(
            409, "Payment reconciliation changed concurrently; retry this delivery."
        )
    return {"received": True}


@router.post("/webhooks/chapa")
async def chapa_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if len(raw) > 1024 * 1024:
        raise HTTPException(413, "Webhook payload too large.")
    event = verify_chapa_signature(
        raw, request.headers.get("x-chapa-signature", ""), settings.chapa_webhook_secret
    )
    return await run_in_threadpool(apply_chapa_event, event, hashlib.sha256(raw).hexdigest(), db)
