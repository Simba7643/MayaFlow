"""Payment provider adapters: Stripe subscriptions and Chapa V2 prepaid periods.

Authoritative integration references are recorded in docs/INTEGRATIONS.md.
All provider amounts cross the API boundary as integer minor units.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import hmac
import json
import re
import time
from urllib.parse import quote, urlparse
import httpx
from fastapi import HTTPException
from ..config import settings


SUPPORTED_SUBSCRIPTION_CURRENCIES = {"USD", "ETB", "EUR", "GBP", "CAD", "AUD", "CHF", "AED", "ZAR"}


@dataclass
class CheckoutResult:
    url: str
    provider_id: str


def minor_units(value):
    decimal = Decimal(str(value)) * 100
    if not decimal.is_finite() or decimal != decimal.to_integral_value():
        raise HTTPException(422, "Payment amount must have at most two decimal places.")
    return int(decimal)


def safe_redirect(url, domains):
    try:
        parsed = urlparse(url)
        valid = (
            parsed.scheme == "https"
            and parsed.hostname in domains
            and not parsed.username
            and not parsed.password
        )
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise HTTPException(502, "The payment provider returned an invalid checkout address.")
    return url


class PaymentProvider(ABC):
    @abstractmethod
    def initialize(self, checkout, plan, user, subscription=None) -> CheckoutResult:
        """Initialize a hosted payment; never grant subscription access."""


class StripeProvider(PaymentProvider):
    base_url = "https://api.stripe.com/v1"

    def request(self, method, path, data=None, key=None, params=None):
        if not settings.stripe_secret_key:
            raise HTTPException(
                503, "Stripe is not configured. An administrator must provide merchant credentials."
            )
        headers = {
            "Authorization": "Bearer " + settings.stripe_secret_key,
            "Stripe-Version": getattr(settings, "stripe_api_version", "2025-04-30.basil"),
        }
        if key:
            headers["Idempotency-Key"] = key
        try:
            with httpx.Client(timeout=15.0, follow_redirects=False) as client:
                response = client.request(
                    method, self.base_url + path, data=data, params=params, headers=headers
                )
                response.raise_for_status()
                result = response.json()
                if not isinstance(result, dict):
                    raise ValueError("Invalid provider response")
                return result
        except (httpx.HTTPError, ValueError):
            raise HTTPException(
                502,
                "Stripe could not complete this request. No access change was applied; retry or contact support.",
            )

    def initialize(self, checkout, plan, user, subscription=None):
        price_id = (
            plan.stripe_monthly_price_id
            if checkout.interval == "monthly"
            else plan.stripe_annual_price_id
        )
        if not price_id:
            raise HTTPException(
                503,
                "This plan has no configured Stripe price. Set its price ID in platform administration.",
            )
        if checkout.currency not in SUPPORTED_SUBSCRIPTION_CURRENCIES:
            raise HTTPException(
                422, "Configure a supported two-decimal billing currency before using this adapter."
            )
        price = self.request("GET", "/prices/" + quote(price_id, safe=""))
        recurring = price.get("recurring") or {}
        if (
            not price.get("active")
            or price.get("unit_amount") != minor_units(checkout.amount)
            or price.get("currency", "").upper() != checkout.currency
            or recurring.get("interval") != ("month" if checkout.interval == "monthly" else "year")
            or recurring.get("interval_count") != 1
        ):
            raise HTTPException(
                409,
                "The configured Stripe price does not match this plan’s amount, currency and billing interval.",
            )
        data = {
            "mode": "subscription",
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "client_reference_id": checkout.organization_id,
            "metadata[organization_id]": checkout.organization_id,
            "metadata[checkout_reference]": checkout.reference,
            "subscription_data[metadata][organization_id]": checkout.organization_id,
            "subscription_data[metadata][checkout_reference]": checkout.reference,
            "success_url": settings.public_url.rstrip("/") + "/workspace/billing?checkout=returned",
            "cancel_url": settings.public_url.rstrip("/") + "/workspace/billing?checkout=cancelled",
        }
        if subscription and subscription.external_customer_id:
            data["customer"] = subscription.external_customer_id
        else:
            data["customer_email"] = user.email
        result = self.request("POST", "/checkout/sessions", data=data, key=checkout.reference)
        return CheckoutResult(
            safe_redirect(result.get("url"), {"checkout.stripe.com"}), result["id"]
        )

    def billing_portal(self, customer_id):
        result = self.request(
            "POST",
            "/billing_portal/sessions",
            data={
                "customer": customer_id,
                "return_url": settings.public_url.rstrip("/") + "/workspace/billing",
            },
        )
        return safe_redirect(result.get("url"), {"billing.stripe.com"})

    def subscription(self, subscription_id):
        return self.request(
            "GET",
            "/subscriptions/" + quote(subscription_id, safe=""),
            params={"expand[]": "latest_invoice"},
        )


class ChapaProvider(PaymentProvider):
    def request(self, method, path, payload=None, key=None):
        if not settings.chapa_secret_key:
            raise HTTPException(
                503,
                "Chapa is not configured. Merchant onboarding and V2 API credentials are required.",
            )
        headers = {"Authorization": "Bearer " + settings.chapa_secret_key}
        if key:
            headers["Idempotency-Key"] = key
        base = getattr(settings, "chapa_api_base", "https://api.chapa.global/v2").rstrip("/")
        if base != "https://api.chapa.global/v2":
            raise HTTPException(
                503, "This adapter requires the Chapa V2 API at https://api.chapa.global/v2."
            )
        try:
            with httpx.Client(timeout=15.0, follow_redirects=False) as client:
                response = client.request(method, base + path, json=payload, headers=headers)
                response.raise_for_status()
                result = response.json()
                if not isinstance(result, dict) or result.get("status") != "success":
                    raise ValueError("Provider request failed")
                return result.get("data") or {}
        except (httpx.HTTPError, ValueError):
            raise HTTPException(
                502,
                "Chapa could not complete this request. No access change was applied; retry or contact support.",
            )

    def initialize(self, checkout, plan, user, subscription=None):
        if checkout.currency not in {"USD", "ETB"}:
            raise HTTPException(
                422,
                "The MayaFlow Chapa adapter supports USD and ETB subscription plans. Select a supported plan currency.",
            )
        if not settings.public_url.startswith("https://"):
            raise HTTPException(
                503,
                "Chapa hosted checkout requires an HTTPS PUBLIC_URL and a configured signed webhook endpoint.",
            )
        first, _, last = user.name.partition(" ")
        payload = {
            "amount": minor_units(checkout.amount),
            "currency": checkout.currency,
            "merchant_reference": checkout.reference,
            "customer": {"first_name": first, "last_name": last or first, "email": user.email},
            "return_url": settings.public_url.rstrip("/") + "/workspace/billing?checkout=returned",
            "meta": {
                "organization_id": checkout.organization_id,
                "plan_slug": checkout.plan_slug,
                "interval": checkout.interval,
            },
            "customization": {
                "title": "MayaFlow",
                "description": plan.name + " " + checkout.interval + " prepaid access",
            },
        }
        data = self.request("POST", "/payments/hosted", payload, key=checkout.reference)
        url = safe_redirect(data.get("checkout_url"), {"checkout.chapa.global"})
        return CheckoutResult(url, urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])

    def verify(self, reference):
        return self.request("GET", "/payments/" + quote(reference, safe="") + "/verify")


def verify_stripe_signature(raw, signature, secret, now=None, tolerance=300):
    if not secret or not signature:
        raise HTTPException(401, "Invalid payment signature.")
    try:
        parts = [p.split("=", 1) for p in signature.split(",")]
        timestamps = [v for k, v in parts if k == "t"]
        if len(timestamps) != 1:
            raise ValueError("timestamp")
        timestamp = int(timestamps[0])
        signatures = [v for k, v in parts if k == "v1"]
        expected = hmac.new(
            secret.encode(), str(timestamp).encode() + b"." + raw, hashlib.sha256
        ).hexdigest()
        if abs((time.time() if now is None else now) - timestamp) > tolerance or not any(
            hmac.compare_digest(expected, s) for s in signatures
        ):
            raise ValueError("signature")
        event = json.loads(raw)
        if not isinstance(event, dict) or not event.get("id") or not event.get("type"):
            raise ValueError("event")
        return event
    except (ValueError, TypeError, UnicodeDecodeError):
        raise HTTPException(401, "Invalid payment signature.")


def verify_chapa_signature(raw, signature, secret):
    if not secret or not signature or not re.fullmatch(r"[a-fA-F0-9]{64}", signature):
        raise HTTPException(401, "Invalid payment signature.")
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.lower()):
        raise HTTPException(401, "Invalid payment signature.")
    try:
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError("event")
        return event
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, "Invalid webhook JSON.")


def provider_status():
    stripe = bool(settings.stripe_secret_key and settings.stripe_webhook_secret)
    chapa = bool(settings.chapa_secret_key and settings.chapa_webhook_secret)
    return {
        "stripe": {
            "configured": stripe,
            "mode": "live"
            if settings.stripe_secret_key.startswith(("sk_live_", "rk_live_"))
            else "test",
            "reason": None
            if stripe
            else "Merchant credentials, plan price IDs and a signed webhook endpoint are required.",
            "recurring": True,
        },
        "chapa": {
            "configured": chapa,
            "mode": getattr(settings, "chapa_mode", "test"),
            "reason": None
            if chapa
            else "Chapa V2 merchant credentials and a signed webhook endpoint are required.",
            "recurring": False,
            "note": "Prepaid monthly or annual access. Renewal requires a new verified payment. Available payment methods depend on your merchant account.",
        },
        "telebirr": {
            "configured": False,
            "recurring": False,
            "reason": "Direct Telebirr requires a separate merchant contract and provider-specific integration. Telebirr may be offered by Chapa when enabled for your merchant account.",
        },
    }
