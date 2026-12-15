# MayaFlow architecture

## Implementation and deployment boundary

MayaFlow is a modular full-stack application with one React client, one FastAPI service, one PostgreSQL database, Redis, a background worker, and private document storage. Marketing, workspace, administration and external portal routes are separate product surfaces in the same client. Their separation is enforced again in backend dependencies and record queries.

The delivered source is an implementation intended for deployment and further operation. Passing its automated tests does not establish an operating production service, a capacity guarantee, payment-provider certification, or a completed security audit. Live merchant verification, outbound email delivery, browser push, AI and news access require deployment-specific credentials and acceptance testing. See `DEPLOYMENT.md`, `INTEGRATIONS.md` and `SECURITY.md`.

## Components

| Component | Responsibility | Main implementation |
|---|---|---|
| React/Vite frontend | Public pages, authentication, workspace modules, customer/agent portal, platform administration | `frontend/src` |
| API | Validated requests, session authorization, organization permissions, scoped CRUD, financial and integration workflows | `backend/app/main.py`, `backend/app/routers` |
| PostgreSQL | Durable relational data, transactional writes, row security, audit records and background delivery queue | `backend/app/models*.py`, `backend/alembic` |
| Redis | Shared abuse counters and scheduler coordination | `backend/app/security.py`, `backend/app/worker.py` |
| Worker | SMTP and browser-push delivery, deadline/trial reminders, interrupted AI request recovery | `backend/app/worker.py` |
| Private document volume | Uploaded file bytes outside the public web root | `UPLOAD_DIR`, `backend/app/routers/documents.py` |
| Nginx and optional Caddy | Serve the built client, forward API/WebSocket traffic, terminate public HTTPS | `frontend/nginx.conf`, `ops/Caddyfile` |

```mermaid
flowchart TD
    Browser["Browser"] --> Edge["HTTPS and web server"]
    Edge --> UI["React application"]
    Edge --> API["FastAPI"]
    API --> DB["PostgreSQL"]
    API --> Redis["Redis"]
    API --> Files["Private files"]
    Worker["Background worker"] --> DB
    Worker --> Redis
    Worker --> Providers["SMTP and push providers"]
    API --> External["Payments, AI and news"]
```

In the production profile, Caddy forwards API, health and documentation requests directly to FastAPI and sends static-page requests to Nginx. The development Nginx route also supports same-origin API access. This avoids losing the client address through an unnecessary second production API proxy.

The diagram shows dependencies, not separate required machines. The supplied Compose configuration can run the services on one host. Production capacity should be determined with deployment-specific load tests. PostgreSQL connection pooling, query plans, worker concurrency, document volume growth and WebSocket polling traffic require measurement before increasing scale.

## Code organization

Core authentication, organizations, permissions and operational records live in `models.py` and the `auth`, `organizations`, `resources`, `members`, `collaboration`, and `documents` routers. Commercial models and workflows live in `models_commercial.py`, `finance`, `billing`, `portals`, and `admin`. Notifications, jobs, AI usage and automation models live in `models_operations.py`; `intelligence`, `notifications`, and `reports` expose their APIs.

The typed CRUD registration in `resources.py` shares pagination, search, sorting, archival, validation and auditing while retaining explicit ORM tables and separate Pydantic schemas for customers, projects, tasks, services and requests. It does not store unrelated business entities in a generic JSON document. Create and update payloads reject unknown properties, including attempts to set `organization_id`, audit fields, or arbitrary payment status.

`get_db()` provides a request-local SQLAlchemy session. Domain handlers decide when to commit. Notification and email jobs are added to that same transaction, so a failed business mutation does not leave a successfully queued notification about nonexistent work. Integration requests that can take time have bounded timeouts; provider errors produce a defined error or unavailable state.

## Account and organization model

A user is a global identity. An organization is a tenant. A membership joins them and supplies a role, department and active status. A person may be a member of several organizations, with independent permissions in each.

Registration supports `individual`, `organization`, `customer`, and `agent`. Individual registration creates a personal workspace owned by that person. Organization registration creates the named organization. Customer and agent registration creates the identity; a verified invitation or approved application establishes external access. An existing individual can later call `POST /api/v1/orgs` without creating another identity.

Internal workspace dependencies accept internal memberships. Customer and agent memberships are rejected by those dependencies and use the portal dependency instead. Notifications use a narrower recipient dependency shared by internal and external members, so every user sees only their own notifications.

A platform administrator has a separate `is_platform_admin` flag. It permits platform metrics, account state, plan configuration and public content management. It is not a bypass in `require_tenant`. There is no implementation of administrator impersonation or automatic access to a customer's private workspace. Exceptional support access would require a separately designed, authorized and audited mechanism before being enabled.

## Authorization and tenant isolation

For an internal request, the API performs these checks:

1. Resolve the opaque session cookie to its hashed database record and validate expiry, revocation and active user status.
2. Validate CSRF on an authenticated mutation.
3. Resolve the path organization through the current user's active membership and check organization state.
4. Reject an external membership on an internal workspace endpoint.
5. Set the verified organization context for the database transaction.
6. Resolve built-in or custom role permissions and check the action.
7. For writes, check verified email, subscription write access and applicable plan entitlements.
8. Validate every related record or assigned person within the same organization before mutation.

Application queries include organization predicates even when PostgreSQL RLS is active. The second Alembic revision enables row security on 26 business tables. Its policy uses `current_setting('app.organization_id', true)` and supplies both `USING` and `WITH CHECK`. An unset or empty setting exposes no tenant rows to the non-owner runtime role.

`Session.info['organization_id']` stores verified context for one SQLAlchemy session. The `after_begin` listener reapplies transaction-local `set_config` when a handler commits and then starts another transaction, which is important for invoice item reads and response serialization. A fresh session starts with an empty context. Portal, notification, worker and signed billing workflows set context through their own validated paths.

Authentication, organization/membership metadata, plans, platform billing, role definitions, audit records and the outbox are not RLS-enabled. These must support sign-in, platform administration, provider callbacks and job discovery. Their API queries still enforce explicit actor/organization boundaries; this exclusion is not a grant to public callers. The table inventory is in `DATA_MODEL.md`.

The schema owner performs migrations and bootstrap. Runtime API and worker use a non-owner role with no superuser or `BYPASSRLS` privilege. The worker iterates organization IDs and establishes scope for each tenant; it does not require a broad row-security bypass. PostgreSQL owners normally bypass row policies, so runtime ownership and credentials matter as much as enabling a policy. See the [PostgreSQL row security reference](https://www.postgresql.org/docs/18/ddl-rowsecurity.html).

## Subscriptions and feature access

The plan catalog is stored in `subscription_plans`. Initial monthly prices are USD 5, 15, 39, 99 and configurable Enterprise pricing. Annual values are initially twelve monthly payments, not an advertised discount. Administrators can configure prices, capacity, trial duration, storage, AI request allowance, module entitlements and provider price IDs.

An eligible new workspace receives the configured trial period, initially 30 days. Trial dates and access state are persisted on the organization and subscription. An expired trial or expired/non-active paid subscription makes ordinary business mutations return HTTP 402 while authorized reads and exports remain available. No expiration job deletes business data.

Paid plans additionally gate write access to their configured modules. Historical data remains readable after a downgrade. Billing, notification preferences and permitted organization identity settings remain available through dedicated account-management rules. Pure member deactivation remains available after expiry so an owner can revoke access or reduce seats before purchasing a lower plan; the last active owner is protected. Other membership and role mutations follow their access-state checks, without a separate paid feature entitlement. AI provider calls and live research are metered operations rather than read-only access to existing records.

Stripe handles recurring subscriptions and its hosted billing portal. Chapa V2 is a prepaid period adapter; a new verified payment is needed for renewal. Direct Telebirr integration is disabled with an explanatory status. Provider callbacks verify raw signatures, retrieve provider state, deduplicate events and validate expected business linkage. A success-page redirect cannot activate access.

## Notifications and job delivery

`operations.notify()` writes a recipient-specific notification and optional delivery jobs. Event keys and outbox idempotency keys suppress normal duplicate scheduling. `operations.queue_email()` adds a durable job without performing network I/O inside the request transaction.

The worker claims one available job with a row lock and `SKIP LOCKED`. A claim older than five minutes can be recovered. It attempts delivery at most eight times, with exponential retry delay bounded at one hour. After success it clears sensitive payload contents and retains delivery metadata. After the final failure the job remains for operator inspection; it is not silently discarded. A stable SMTP Message-ID reduces duplication.

Delivery is **at least once**. A crash after SMTP accepted a message but before the database recorded completion can produce a duplicate delivery. There is no exactly-once guarantee across a remote mail server and a local transaction. The scheduler uses a Redis lock plus database uniqueness, calculates reminder dates in the organization's timezone, and queues trial reminders seven, three, one and zero days before expiration. WebSocket clients receive changes and heartbeats while their session and membership are rechecked; the current implementation polls scoped database state at a bounded interval.

## Intelligence and external services

The AI provider layer supports an OpenAI Responses-compatible mode and a chat-completions-compatible mode configured through server environment variables. Prompts receive a compact, permission-filtered organization context. Stored usage includes model, counts, status, latency and estimated cost; it does not persist complete sensitive prompt text. Draft task suggestions require the user to confirm a normal, authorized task-creation operation.

Document summaries first validate the user's permission on the document and its associated record. News comes from a configured external API and retains source URLs. Missing credentials produce explicit unavailable states. The application remains usable without AI or news.

## Verification evidence and practical limits

The release passed 71 backend tests in the main suite and eight additional tests against a real PostgreSQL 18.7 instance with separate owner and unprivileged application roles. The PostgreSQL cases cover policy presence, missing context, cross-tenant SQL reads/writes, scope restoration across commits, full registration/invoice workflows, an administrative suspension audit, and consented referral registration across tenant context changes. Frontend coverage includes 34 component/logic tests and 11 browser workflows using the real local API. Exact results, reproduction commands and execution boundaries are recorded in [VERIFICATION.md](VERIFICATION.md).

These checks establish behavior in the tested environment. They do not verify live merchant onboarding, production DNS/TLS, email deliverability, restore time, sustained throughput, regulatory accounting, or a contracted support SLA. Amharic is prepared as a localization target, with translation resources outside components; completeness of translation should be reviewed before marketing a fully localized service. Full statutory accounting, payroll, arbitrary workflow scripting, direct Telebirr settlement, MFA/SSO and a general-purpose research crawler are not implemented claims.
