# Plans, billing and payment verification

MayaFlow has two distinct financial records: an organization's invoices/payments for its own customers, and platform subscription transactions paid to the MayaFlow operator. Platform administration aggregates subscription metadata and receipts; it does not open tenant invoices, expenses or private CRM records. This document describes the implemented behavior in `models_commercial.py`, `routers/finance.py`, `routers/billing.py`, `routers/admin.py` and `providers/payments.py`.

External payment adapters require the operator's merchant onboarding, sandbox validation and valid credentials. Source tests use controlled provider responses; no live charge or merchant activation is part of this delivery.

## Seeded plans are editable configuration

Bootstrap inserts missing plan records. It does not overwrite an administrator's existing configuration on each startup.

| Plan | Monthly USD | Annual USD total | Active internal seats | AI requests/month | Storage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Individual | 5 | 60 | 1 | 50 | 1,024 MiB |
| Starter | 15 | 180 | 5 | 150 | 1,024 MiB |
| Professional | 39 | 468 | 20 | 1,000 | 1,024 MiB |
| Business | 99 | 1,188 | 50 | 5,000 | 1,024 MiB |
| Enterprise | Custom | Custom | Configurable; initially unlimited | 10,000 | 1,024 MiB |

Annual defaults equal twelve monthly payments; there is no automatic annual discount. Every seeded plan currently has the same storage allowance. Increase `storage_limit_mb` explicitly if your commercial offer promises more storage. The default trial duration is 30 days; an administrator can configure the plan's duration for newly created workspaces.

The legacy field `employee_limit` counts **all active internal memberships, including owners and administrators**. Customer and agent portal memberships do not consume those seats. Pending employee invitations reserve capacity during invitation creation, and acceptance/reactivation checks capacity again under a lock. A five-seat plan means five active internal members in total, not five employees plus the owner.

`ai_monthly_limit` counts requests in a UTC calendar month. Pending and completed requests consume the organization allowance; failed requests do not. Token counts and estimated provider costs are recorded separately. Storage counts retained bytes, including archived documents. Capacity settings are business limits; ordinary record lists are paginated without imposing a fixed demonstration-record ceiling.

An authorized platform administrator can edit prices, currency, trial days, employee capacity, AI request allowance, storage, display features, active status and machine entitlements. Display `features` are descriptive text. **`entitlements` controls access.** Priority support, custom integrations, onboarding and service levels mentioned in plan descriptions are operator-delivered services, not software-generated guarantees.

## Module entitlements

The allowlisted module names are `customers`, `projects`, `tasks`, `services`, `finance`, `agents`, `reports`, `documents`, `ai`, `news` and `automations`.

| Plan | Initial enabled modules |
| --- | --- |
| Individual | Customers, projects, tasks, reports, documents, AI |
| Starter | Individual modules plus services and finance |
| Professional | Starter modules plus agents, news and automations |
| Business | All allowlisted modules |
| Enterprise | All allowlisted modules |

A valid trial enables the complete core feature set, with the plan's configured seat, storage and AI capacity still applying. On an active paid subscription, mutations require both the user's role permission and the plan entitlement. Unknown or missing paid-plan configuration fails closed for module changes. Paid plan entitlements do not grant a role permission the user lacks.

Existing authorized reads and exports stay available after a downgrade or expiry. New AI completions and live news retrieval consume provider resources and require active access. A downgraded organization can still view its existing finance or agent records if the user's role permits them; changing those records requires a suitable plan. Changing a plan's entitlement list affects its subscribers' next requests.

Billing, settings, members, roles and notifications are account modules, so they do not require a product-module entitlement. Individual actions still have their normal role, seat, verification and subscription rules. For example, security revocation and seat reduction remain possible after expiry; adding or reactivating staff and ordinary business edits require writable access. Data is not deleted when access expires.

## Trial and subscription state

Writable business access requires an active organization and either a valid unexpired app trial or an active paid period whose end is in the future. The guard evaluates dates on requests; an old `active` or `trialing` label alone does not grant access. Failure returns HTTP 402 with a data-preserving read-only explanation.

The worker schedules owner trial reminders at 7, 3, 1 and 0 days using the organization's timezone and stable event keys. Administrators may extend a trial through a dedicated audited endpoint with a reason. They cannot set a generic client-supplied `paid` status to activate a subscription.

`GET /api/v1/orgs/{org_id}/billing` returns the current subscription, public plan settings, sanitized provider configuration and up to the latest 100 platform transactions. Platform administrators have a separate paginated transaction directory. Provider-issued receipt links are displayed when available. Chapa transactions currently provide a verified reference/amount record without a generated hosted receipt URL.

## Supported subscription currencies

The current subscription adapter explicitly allows `USD`, `ETB`, `EUR`, `GBP`, `CAD`, `AUD`, `CHF`, `AED` and `ZAR`. These use two-decimal conversion in this implementation. Plan administration rejects other currencies, including zero-decimal currencies such as JPY, rather than multiplying them by 100 incorrectly.

The Chapa adapter is further restricted to USD and ETB. Actual provider acceptance also depends on the merchant account. The list above is an application validation boundary, not a promise of merchant eligibility in every country. Organization finance currency is separate from subscription plan currency; no exchange-rate conversion is performed.

## Stripe recurring subscriptions

### Configure the merchant and prices

1. Create a Stripe sandbox or test-mode environment and the relevant products/prices in that environment.
2. Create one recurring price for each plan/interval you will sell: monthly uses `interval=month`, annual uses `interval=year`, both with interval count 1 and quantity 1. Use the plan's exact currency and amount. An annual price is the **annual total**, not a monthly equivalent.
3. In platform plan administration, set `stripe_monthly_price_id` and/or `stripe_annual_price_id` to the matching `price_...` IDs. Price IDs are database settings. The legacy `STRIPE_PRICE_IDS_JSON` setting is not used for plan mapping.
4. Configure Stripe's hosted customer portal with only the supported mapped products/prices and the cancellation/update behavior you intend to offer. Existing Stripe subscriptions are managed through that portal.
5. Configure the signing endpoint and server variables below, then run the sandbox procedure before considering live credentials.

```dotenv
STRIPE_SECRET_KEY=sk_test_replace-with-your-sandbox-key
STRIPE_WEBHOOK_SECRET=whsec_replace-with-endpoint-signing-secret
STRIPE_API_VERSION=2025-04-30.basil
```

The API version above is the implementation default. It is sent on server requests to Stripe. Keep the webhook snapshot version compatible and test any version change against the webhook and subscription tests before deployment. This code accepts **snapshot events with `data.object`**, not Stripe thin-event payloads.

Register your reachable HTTPS endpoint:

```text
https://your-staging-domain.example/api/v1/webhooks/stripe
```

Enable relevant snapshot events for checkout, subscription lifecycle and invoices, including `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`, and `charge.refunded`. Subscription-related events cause the backend to retrieve the current subscription instead of trusting their delivery order. An unrelated event is acknowledged without granting access.

### Access verification and retries

Checkout first retrieves the configured Stripe price and verifies active status, amount, currency and interval. It persists a checkout reference before contacting Stripe and sends that reference as the provider idempotency key. Repeating the same pending selection reuses the checkout; a different selection is rejected until the existing attempt is resolved. The pending-checkout API exposes resumable attempts. A known Stripe session can be expired through the cancel endpoint; an uncertain initialization is retried using its existing reference.

The webhook authenticates the exact raw request bytes with the `Stripe-Signature` header, HMAC-SHA256, constant-time comparison and a five-minute timestamp tolerance. Do not put a proxy in front of it that parses and reserializes JSON. Event IDs have a unique database constraint. The handler verifies test/live mode against the configured key, then fetches the **current** subscription and latest invoice from Stripe.

Activation requires the stored organization/checkout association, expected customer, one recognized price/quantity, correct amount/currency/interval, a paid latest invoice covering its amount due, an unpaused subscription and a future period end. Initial subscription selection must match the persisted checkout. A return URL such as `?checkout=returned` is informational and never grants access.

Once linked, upgrades, downgrades and cancellations use the hosted billing portal. Stripe remains responsible for the resulting invoice/proration behavior. Configure the portal deliberately; the app does not invent a local prorating engine. A canceled-at-period-end subscription stays writable only while Stripe still reports active access and the verified period has not ended. Failed/unpaid states make business editing read-only. Existing data remains available to authorized readers.

When changing a price, create a new Stripe Price ID and update the plan mapping. Historical mappings remain in `subscription_prices` so existing subscriptions can still be validated. Reusing an existing ID with a different recorded amount is rejected. Do not delete or repurpose subscription associations/metadata through provider administration.

### Sandbox validation; no real charge required

Use your provider's sandbox/test checkout and the official test payment methods. Do not use live credentials or a real customer card to validate the integration.

1. Start a disposable workspace with a test-mode mapped plan. Open checkout from its billing screen and complete it using [Stripe's documented sandbox payment methods](https://docs.stripe.com/testing).
2. Verify that the browser's return alone does not activate access. Confirm the delivered signed event, the verified current subscription, a single transaction and the new period end.
3. Resend the same event from Stripe's dashboard delivery controls. Confirm that no duplicate receipt or additional access period is created.
4. Exercise a sandbox failed payment, renewal, cancellation and mapped plan change. Resend an older lifecycle event after the latest state: access should reflect the freshly retrieved subscription.
5. Validate a sandbox refund and inspect the transaction's `refunded_amount` and status. Do not expect refund issuance from the MayaFlow UI.
6. Change a copied payload or use a wrong signing secret in an isolated test; it must be rejected. Do not disable signature verification to make an example event pass.

Generic synthetic CLI fixtures usually lack MayaFlow's persisted checkout metadata and are intentionally rejected for fulfillment. Use an actual sandbox checkout initiated by this app for an integration acceptance test. Stripe CLI forwarding is optional; its listener signing secret must match the local environment and be replaced with the actual deployed endpoint secret for staging.

Stripe `charge.refunded` is reconciled by retrieving the charge and matching the original invoice transaction. The application records full/partial refunded totals, but it does not initiate refunds, manage disputes or automatically revoke access solely because a refund occurred. Review the subscription's separate provider state under your commercial policy.

Official references: [Checkout session creation](https://docs.stripe.com/api/checkout/sessions/create), [subscription object](https://docs.stripe.com/api/subscriptions/object), [subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks), [signature/webhook handling](https://docs.stripe.com/webhooks), [customer portal](https://docs.stripe.com/customer-management), and [changing prices](https://docs.stripe.com/billing/subscriptions/change-price).

## Chapa V2 prepaid access

### Configuration and units

This adapter implements the Chapa **V2** hosted-payment flow. Do not substitute V1 endpoints or V1 response shapes.

```dotenv
CHAPA_SECRET_KEY=replace-with-your-chapa-test-key
CHAPA_WEBHOOK_SECRET=replace-with-raw-body-signing-secret
CHAPA_API_BASE=https://api.chapa.global/v2
CHAPA_MODE=test
```

`CHAPA_MODE` must match the provider environment exactly (`test` or `live`). Keep `test` for sandbox acceptance. `PUBLIC_URL` must be HTTPS. Register the merchant webhook URL as:

```text
https://your-staging-domain.example/api/v1/webhooks/chapa
```

The implemented adapter permits only `https://api.chapa.global/v2` as its API base and only the expected `checkout.chapa.global` hosted checkout domain. The effective variable is `CHAPA_API_BASE`; the legacy `CHAPA_BASE_URL` alias is unused.

Hosted initialization sends `POST /payments/hosted` with a stored random merchant reference of at most 20 characters, an `Idempotency-Key`, customer name/email, amount, currency, metadata and an HTTPS return URL. **Amounts are integer cents/minor units:** USD 39.00 is sent as 3900; ETB 39.00 is also 3900 in this V2 adapter. Chapa's minimum 100 minor units is enforced. The checkout record preserves the selected plan, interval, amount and currency.

### Callback and server verification

The webhook requires `x-chapa-signature` as an HMAC-SHA256 hex digest of the exact raw request body with `CHAPA_WEBHOOK_SECRET`. JSON reserialization breaks the signature. The code does not substitute a weaker alternate signature scheme.

A success delivery must have the expected mode, `webhook_type: payment`, `event: payment.success`, and `status: success`. The backend then performs `GET /payments/{reference}/verify` using the recorded merchant reference. It requires verified `data.status: SUCCESS`, matching merchant/provider references, exact integer amount and exact currency. It separately compares those fields in the signed event with the persisted checkout. A trusted-looking return page or unsigned callback is insufficient.

Raw-body hashes deduplicate exact callback deliveries, while the completed checkout prevents a differently serialized callback from fulfilling the same payment twice. Verification and access updates are transactional. Unknown references and mismatches are rejected; a retry does not become a second period purchase.

### Periods, renewal and cancellation

A successful payment adds one calendar month or one calendar year, with month-end dates clamped to the target month's final valid date. For an existing active prepaid period on the same plan/interval, it extends from the paid end date rather than discarding already-paid time. For example, a month starting January 31 ends on February 28 in a non-leap year; an annual period from February 29 ends on February 28 when required.

This is **prepaid access**, with no automatic recurring debit. Renewal requires a new verified payment. `cancel_at_period_end=true` reflects that prepaid behavior; there is no mandate to cancel. A current prepaid plan may be renewed on the same interval. A different plan/interval is rejected until expiry or a reviewed support arrangement; the app has no automated prepaid credit/proration system.

Switching from Chapa to Stripe during an active prepaid period is also rejected before checkout. A delayed Stripe callback cannot overwrite that paid time, and an older Chapa checkout cannot replace a newer active prepaid plan/interval. These conflicts return HTTP 409 for operator reconciliation instead of silently changing access. Matching Chapa renewals continue extending paid time, and callbacks for an already fulfilled checkout remain duplicates even if the plan subsequently changes.

A live pending Chapa checkout cannot be canceled safely through a local database flag. Its cancel endpoint explains the provider/expiry constraint. Merchant payment methods, including any Telebirr option presented inside Chapa checkout, depend on the merchant account and are not guaranteed by this code.

### Sandbox procedure and refund limitation

Use a Chapa V2 test merchant and provider-supported sandbox methods. Validate hosted initialization, HTTPS return, exact raw-body signatures, server verification, mode mismatch rejection, wrong amount/currency/reference rejection and repeated success callbacks. Record the period end after each test and confirm that replay leaves it unchanged.

**Chapa refund reconciliation is limited.** Signed non-success/refund events with a recognized merchant reference are stored as `recorded_no_fulfillment`; they do not activate access. This release does not obtain and verify a separate refund reference, update the Chapa receipt's refunded total, initiate a refund or adjust prepaid access automatically. An operator must reconcile refunds through the merchant provider and a reviewed support process before promising that workflow to customers. Do not label the current Chapa transaction list as complete refund accounting.

Official references: [V2 accept payment](https://docs.chapa.global/docs/v2/integrations/accept-payment), [V2 payment verification](https://docs.chapa.global/docs/v2/integrations/verify-payment), [V2 webhooks and raw-body signature](https://docs.chapa.global/docs/v2/integrations/webhooks), [refund webhooks](https://docs.chapa.global/docs/v2/webhooks/refund), and [separate refund verification](https://docs.chapa.global/docs/v2/refunds/verify-refund).

## Direct Telebirr

The status endpoint deliberately reports direct Telebirr as unavailable. There is no direct Telebirr checkout or callback adapter in this release. Enabling it requires an eligible merchant contract, the merchant's applicable API specifications and a separately tested integration. A Telebirr option within an enabled Chapa checkout is a Chapa payment flow, not an independent MayaFlow Telebirr integration.

## Organization invoices and commissions

The finance module uses Decimal arithmetic and database `NUMERIC` values. Invoice lines store quantity, unit price, tax rate and rounded line totals. Issuing an invoice locks the organization sequence and assigns a unique organization invoice number. Draft invoices can be edited/archived; issued financial fields cannot be rewritten through generic updates. Customer snapshots preserve the issued invoice identity. Overdue balance is derived from date and outstanding amount.

An authorized `finance.write` user may record a payment already made outside the application, including an explicit method and reference. The invoice is locked; the amount cannot exceed its remaining balance; references are idempotent within the organization. The event is audited. This action records a receipt: it does **not** charge a card or transfer money. Customers cannot mark their own invoices paid.

Quotations have controlled draft/sent and approved/rejected states. A portal customer may decide only a quotation bound to that customer's account; internal finance approval is separate. Invoice PDFs escape user content before rendering, and report exports remain permission-scoped.

Agents have a configured commission-rate field and explicit commission records with the applied rule description. There is no automatic disbursement or unreviewed percentage payout. A finance user must approve a pending commission and record its externally executed payout with a reference. Agent portals show only the agent's own allowed records.

These are lightweight operational finance records. They do not supply a general ledger, tax filing, exchange-rate conversion or a regulated accounting service. This scope matches the brief's lightweight finance requirement; use a separate accounting process where required.
