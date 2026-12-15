# MayaFlow API guide

## Base URL and schema

All application HTTP endpoints start with `/api/v1`. The service also exposes `/health`, `/health/ready`, interactive Swagger at `/docs`, ReDoc at `/redoc`, and the generated schema at `/openapi.json`. Those schema pages describe the current exact request fields and constraints. In a unified-domain installation, the web server forwards these routes to FastAPI.

Requests and responses are JSON unless an endpoint explicitly uses multipart upload, CSV or PDF. Successful single-record responses are objects directly. Paginated collections use:

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 25
}
```

Core collections accept `q`, `status`, `page`, `page_size`, `sort`, and `order=asc|desc`. Supported relationship filters include `project_id`, `customer_id` and `assignee_id` where they apply. Core page size is bounded at 100; some finance/admin collections allow 200. These are response-size limits, not a maximum number of customers or projects. Fetch subsequent pages or search for records rather than treating the first page as the full database.

Dates use `YYYY-MM-DD`; timestamps use ISO UTC strings. Decimal amounts are represented as strings in responses. Send decimal strings to avoid binary floating-point ambiguity. PATCH changes only submitted fields. A nullable association can be cleared with `null`; a required name, state or amount cannot be set to null. Unknown fields are rejected.

| HTTP status | Meaning |
|---|---|
| 401 | Sign-in required, invalid credentials, expired/revoked session |
| 402 | Workspace read-only, plan entitlement or configured capacity/storage limit |
| 403 | Role, email-verification, CSRF, origin or account-state restriction |
| 404 | No record available within the authorized scope |
| 409 | Conflicting state, duplicate record, immutable issued record or invalid transition |
| 413 | Upload/request exceeds configured size |
| 422 | Validation or relationship error |
| 429 | Abuse or provider-request rate limit |
| 502 | Configured upstream provider failed |
| 503 | Provider or required protection is unavailable/unconfigured |

Ordinary errors have `{"detail":"Readable explanation"}`. Pydantic validation errors have a `detail` array with field locations and messages. Do not interpret a provider failure or disabled integration as success.

## Authentication and CSRF

### Register and sign in

`POST /auth/register` accepts:

```json
{
  "name": "Example Owner",
  "email": "owner@example.com",
  "password": "Choose-a-unique-long-password",
  "account_type": "organization",
  "organization_name": "Example Services"
}
```

`account_type` is `individual`, `organization`, `customer`, or `agent`. An individual gets a personal workspace. Organization registration requires a name. External accounts receive no internal workspace access automatically. Passwords require 12–128 characters.

`POST /auth/login` takes `email` and `password`. Both registration and successful login set the HttpOnly `mayaflow_session` cookie and return `user`, `memberships`, `csrf_token`, `email_configured`, and `verification_required`. Each membership includes its organization name, role and effective permissions. The readable `mayaflow_csrf` cookie is a UI convenience; the server validates the supplied header against the session's stored token.

Use `credentials: "include"` and send `X-CSRF-Token` on every authenticated mutation. The token can be recovered after reload with `GET /auth/me`.

```js
const login = await fetch('/api/v1/auth/login', {
  method: 'POST',
  credentials: 'include',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email, password })
});
if (!login.ok) throw new Error('Sign-in failed');
const session = await login.json();

const created = await fetch(`/api/v1/orgs/${organizationId}/customers`, {
  method: 'POST',
  credentials: 'include',
  headers: {
    'Content-Type': 'application/json',
    'X-CSRF-Token': session.csrf_token
  },
  body: JSON.stringify({ name: 'Example customer', kind: 'company' })
});
```

`POST /auth/logout` revokes the current server session and clears the cookies. The API never accepts a user ID, role name or platform-admin flag from a client as proof of identity.

### Verification and password reset

| Endpoint | Request | Result |
|---|---|---|
| `POST /auth/forgot-password` | `{email}` | Generic acknowledgement; queues reset only for an eligible account |
| `POST /auth/reset-password` | `{token,password}` | Consumes valid token and revokes all existing sessions |
| `POST /auth/verify-email` | `{token}` | Consumes verification token and marks email verified |
| `POST /auth/resend-verification` | Authenticated, CSRF protected | Queues a fresh link; rate limited |

Verification tokens initially expire after 24 hours; reset tokens expire after one hour. They are stored as digests and are single-use. Emails are delivered by the worker. In development without SMTP, the worker writes private `.eml` files to `DEV_OUTBOX_DIR`. Tokens are not exposed through a public development inbox API. When verification is required, unverified users can inspect account state but cannot change workspace business data.

### Referral registration

`GET /public/referrals/{code}` resolves an active published referral code and returns only the organization and agent display names, the fields to be shared, and a consent explanation. Registration optionally accepts `referral_code` and `referral_consent: true`. A code without explicit consent is rejected. Successful attribution creates a submitted referral sharing the new user's name and email with the identified organization/agent. It grants neither a commission nor access to that organization's private records.

## Organizations and people

| Endpoint | Function |
|---|---|
| `GET /orgs` | Current user's associated organizations |
| `POST /orgs` | Create an additional organization after verification |
| `GET /orgs/{org_id}` | Authorized internal workspace details |
| `PATCH /orgs/{org_id}` | Authorized identity/localization/business settings |
| `GET /orgs/{org_id}/dashboard?from=YYYY-MM-DD&to=YYYY-MM-DD` | Scoped metrics, chart aggregates, recent activity and upcoming tasks |
| `GET /orgs/{org_id}/members` | Search/paginate members |
| `PATCH /orgs/{org_id}/members/{id}` | Role, department or activation changes |
| `GET /orgs/{org_id}/invitations` | Invitation history |
| `POST /orgs/{org_id}/invitations` | Queue invitation |
| `DELETE /orgs/{org_id}/invitations/{id}` | Revoke an unaccepted invitation |
| `GET /invitations/{token}` | Minimal invitation details needed for acceptance |
| `POST /invitations/{token}/accept` | Accept using the invited signed-in email |
| `GET/POST /orgs/{org_id}/roles` | List built-in/custom roles or create custom role |
| `PATCH /orgs/{org_id}/roles/{id}` | Edit custom role description/permission set |

Organization creation fields are `name`, `industry`, two-letter `country`, IANA `timezone`, three-letter `currency`, and `language` (`en` or prepared `am`). Settings updates additionally accept an owned image `logo_document_id` and an allowlisted `settings_json`. Supported keys include departments, business address, tax ID, website, phone, industry topics, notification preferences and boolean `accept_agent_applications`.

An invitation takes `email`, `role`, optional `department`, and an optional unlinked `customer_id` for a customer invitation. Acceptance links that customer's `portal_user_id`, or creates an individual customer record if no record was supplied. An accepted agent invitation links/activates an organization agent profile. A different signed-in email cannot consume the invitation.

Capacity counts active internal memberships, including the owner, and reserved pending invitations when issuing new invitations. Customer and agent memberships do not consume employee capacity. Owners cannot remove the last active owner. A pure `{is_active:false}` update remains available after trial/payment expiry for revocation and seat reduction; reactivation and other membership edits still require writable access. A member cannot grant a role containing permissions they do not hold. External roles cannot be silently converted to staff through a role edit.

## Core records and collaboration

For each resource below, collection GET/POST and record GET/PATCH/DELETE are supported under `/orgs/{org_id}/{resource}`. DELETE archives the record.

| Resource | Create fields of interest | Permission module |
|---|---|---|
| `customers` | `name`, email/phone/company, `kind`, category, status, notes, account-manager/portal links | `customers` |
| `projects` | `name`, description, customer/owner, start/due dates, priority, decimal budget, status, progress 0–100 | `projects` |
| `tasks` | `title`, description, project, assignee, parent, deadline, priority, status | `tasks` |
| `services` | `name`, description, decimal price, currency, published and available flags | `services` |
| `service-requests` | customer, optional service/assignee, title, description, status | `services` |

Project states are `planned`, `in_progress`, `review`, `completed`, `on_hold`. Task states are `todo`, `in_progress`, `review`, `done`. Priorities are `low`, `medium`, `high`, `urgent`. Request states are `submitted`, `quoted`, `approved`, `in_progress`, `completed`, `cancelled`. Related IDs must exist and be available in the same organization; internal assignments require an active internal membership.

Projects' list, board, calendar and timeline views operate on these same project records. A Kanban move updates the record's status; there is no separate board database.

Additional endpoints:

| Endpoint suffix under `/orgs/{org_id}` | Supported operations |
|---|---|
| `/customers/export` | GET formula-safe CSV |
| `/customers/import` | POST multipart `file`; UTF-8 CSV, transactional validation, 10 MiB maximum |
| `/customers/{id}/contacts` | GET/POST contacts; PATCH/DELETE `/{contact_id}` |
| `/projects/{id}/members` | GET team; PUT `{user_ids:[...]}` to replace validated membership set |
| `/projects/{id}/milestones` | GET/POST; PATCH/DELETE `/{milestone_id}` |
| `/comments?entity_type=project&entity_id=...` | GET authorized comments |
| `/comments` | POST `{entity_type,entity_id,body,portal_visible}` |
| `/comments/{id}` | DELETE by author or authorized workspace administrator |
| `/documents` | GET metadata; POST multipart upload |
| `/documents/{id}/download` | GET authorized private download |
| `/documents/{id}` | DELETE archive metadata/access while retaining protected bytes |

CSV customer columns are `name,email,phone,company,kind,category,status,notes`; only `name` is required. One invalid row rejects the whole import. Text that could become a spreadsheet formula is escaped on CSV export.

Document multipart fields are `file`, optional `entity_type` and `entity_id`, and optional boolean `portal_visible`. PDF, TXT, CSV, PNG, JPEG and WebP are supported with size and content checks. Default upload size is 10 MiB. Retained archived files still count toward storage allocation. Internal attachment/comment targets include customer, project, task, request, invoice and quotation; finance targets require finance permissions. Portal-visible uploads are restricted to explicit customer/project/request associations.

## Finance and agent workflows

Finance collections include `invoices`, `expenses`, `quotations`, `agents`, `referrals`, and `commissions`, with the same GET/POST and single-record GET/PATCH/DELETE pattern. Financial records require finance permissions; partner records require agent permissions. State-changing approval/payment actions have their own stricter requirements.

An invoice starts as a draft:

```json
{
  "customer_id": "customer-uuid",
  "title": "Website delivery",
  "currency": "ETB",
  "due_date": "2027-01-15",
  "notes": "Payment instructions",
  "items": [
    {"description":"Delivery milestone","quantity":"2","unit_price":"100.25","tax_rate":"15"}
  ]
}
```

The server calculates subtotal, tax and total with Decimal rounding. In this example the total is `230.58`. `POST /orgs/{org_id}/invoices/{id}/issue` allocates a unique number and locks the issued monetary content. `GET .../invoices/{id}/pdf` renders a download from the saved invoice. `POST .../invoices/{id}/payments` records a finance-authorized manual payment with positive `amount`, a `reference`, optional `note`, and method `bank_transfer`, `cash`, `cheque`, or `external_gateway`. It does not charge a payment card. The response and balance depend on the recorded payment; arbitrary `paid` status is rejected.

Quotations accept customer, optional service-request link, title/description, decimal amount, currency, `draft|sent` state, validity date and terms. `POST .../quotations/{id}/approve` records an authorized internal approval. A customer uses the scoped portal decision endpoint instead.

Agents have name/email, optional linked invited user, profile fields, state (`invited|pending|active|suspended`), commission rate and internal notes. Referrals identify the agent and potential customer with `submitted|qualified|converted|rejected` state. Commissions contain a rule description and amount/currency, with optional referral/invoice links. `POST .../commissions/{id}/approve` approves the record. `POST .../commissions/{id}/payouts` takes a transfer `reference` to record an already reviewed payout; it does not initiate a bank transfer.

## Customer and agent portal

`GET /portal/organizations` lists external memberships. `GET /portal/{org_id}/overview` returns role-appropriate scoped records and totals. For full pagination, use `/portal/{org_id}/records/{resource}`; customers and agents receive different allowed resource sets. The API does not expose internal account-manager notes, employee directories or unrelated financial records.

| Endpoint | Request / behavior |
|---|---|
| `POST /portal/{org_id}/service-requests` | `{title,description,service_id?}`; customer derived from session |
| `PATCH /portal/{org_id}/service-requests/{id}/feedback` | `{feedback,rating}`; rating 1–5, authorized completed request |
| `POST /portal/{org_id}/quotations/{id}/decision` | `{decision:"approved"|"rejected"}` |
| `GET /portal/{org_id}/invoices/{id}/pdf` | Own issued invoice only |
| `GET /portal/{org_id}/documents/{id}/download` | Explicitly shared, associated document only |
| `GET/POST /portal/{org_id}/messages` | Customer-visible project/request discussion; POST includes entity type/ID/body |
| `POST /portal/{org_id}/referrals` | Active agent submits name/email/phone/notes; agent derived from session |
| `PATCH /portal/{org_id}/agent-profile` | Active agent updates phone and bio |
| `GET/PATCH /portal/profile` | Own account display name |
| `GET /portal/directory` | Minimal discovery of organizations that opted into applications |
| `POST /portal/{org_id}/apply` | Apply with phone/bio; no automatic approval or employee access |

## Billing and configuration status

`GET /plans` returns the active catalog. `GET /orgs/{org_id}/billing` includes the organization's subscription, plan choices, payment provider status, transaction history and read-only state. `POST .../billing/checkout` accepts `plan_slug`, `interval` (`monthly|annual`) and `provider` (`stripe|chapa`), returning a hosted `url` only when configuration is valid. `POST .../billing/portal` returns an authenticated Stripe billing-management URL when available.

`POST /webhooks/stripe` and `POST /webhooks/chapa` accept provider-signed raw payloads, not browser CSRF. Their handlers verify signatures and authoritative provider state before changing access. The frontend's `checkout=returned` parameter is only presentation state. See `INTEGRATIONS.md` for merchant prerequisites and event configuration.

`GET /orgs/{org_id}/integrations` returns sanitized configuration status. It never returns provider secret keys. Unconfigured AI, news, push or payment services remain visibly disabled.

## Intelligence, notifications and reports

`POST /orgs/{org_id}/ai/chat` accepts `message` and optional user/assistant `history`. The response includes `answer`, sources, optional draft-task data, and usage. Any task mutation must be confirmed and sent through the normal tasks API. `POST .../ai/documents/{id}/summarize` authorizes and extracts a supported document first. `GET .../ai/usage` reports metered usage. Provider request allowance is configured per plan; cost estimates use operator-supplied rates. `POST .../ai/research` takes `{query}` and uses configured news/search excerpts plus AI to produce a source-numbered research brief. It requires both providers and makes the excerpt-only scope explicit; it does not claim to have read full articles.

`GET .../news?q=&topic=` requests real configured news/search data. Missing credentials return an unavailable state, not invented headlines. `GET/POST .../saved-articles` and `DELETE .../saved-articles/{id}` manage the user's saved references. `GET/POST .../automations` and `PATCH .../automations/{id}` configure supported task reminder rules; they are not an arbitrary workflow scripting engine.

Notifications are available under both internal and portal recipient routes for list, read-one and read-all actions. Internal routes also expose `/notifications/preferences`, `/notifications/push-config` and browser push-subscription registration/deletion. WebSocket `/api/v1/ws/notifications?org_id=...` requires the session cookie and an approved Origin. It emits `notifications.changed` snapshots and heartbeats while rechecking account and membership validity.

`GET /orgs/{org_id}/reports?from=&to=` returns authorized business aggregates. `GET .../reports/export?format=csv|pdf&from=&to=` exports them. Financial sections are omitted when the actor lacks finance permission and currency amounts are kept separate.

Reporting `from`/`to` ranges are inclusive UTC calendar days, including the default reporting cutoff. Overdue task evaluation uses the workspace's local calendar date. Date-only deadlines keep their original calendar date when displayed.

## Platform administration

`/admin/*` requires the platform administrator flag. Available collections include organizations, users, subscriptions, audit logs, plans and content. `/admin/transactions` lists verified platform billing transactions; `/admin/support` lists contact submissions. The dashboard reports platform aggregates. Account activation/suspension, plan edits and public content changes are audited. `POST /admin/organizations/{id}/trial-extension` is an explicit administration action taking `days` and a `reason`. No endpoint implicitly grants access to a tenant's customer/project/document content.

Plan edits include module entitlements and quotas as well as prices. These records configure product behavior; simply editing a price does not charge a customer. Existing provider subscriptions must be managed through the corresponding verified billing workflow.

See the generated OpenAPI schema for exact current administration action paths and field constraints. Public published announcements/FAQs/updates are read through `/public/content`; contact requests are submitted with `POST /contact` using name, email, optional company and message.
