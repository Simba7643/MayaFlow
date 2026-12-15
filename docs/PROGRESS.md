# MayaFlow delivery progress

Release: **1.0.0 source delivery**. Updated **11 December 2026**, using the client's America/Bogota date.

This document records the implemented release and the deployment-dependent work that remains. The original product brief is preserved in [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md). The detailed requirement-to-source map and narrower capabilities are in [FEATURE_MATRIX.md](FEATURE_MATRIX.md). Execution results are recorded separately in [VERIFICATION.md](VERIFICATION.md).

## Phase record

| Phase | Delivered work | Verification basis |
| --- | --- | --- |
| 1 — Foundation and design | MayaFlow identity, reusable responsive components, public website, product/solution pages, pricing, public content and auth interfaces | Strict TypeScript build, focused component tests and browser workflows |
| 2 — Backend foundation | FastAPI, typed validation, SQLAlchemy, four Alembic migrations, registration, verification, recovery, sessions, organizations, memberships, invitations, RBAC and PostgreSQL RLS | Core workflow/constraint tests, restricted-role PostgreSQL tests and migration drift check |
| 3 — Core workspace | Live dashboards, customers/contacts/import/export, workforce/custom roles, projects/team/milestones, tasks/subtasks, services/requests, comments and private documents | Backend workflow tests and connected browser record/document flows |
| 4 — External portals | Own-customer projects/requests/quotations/invoices/documents/messages/feedback; agent profiles/applications/referrals/commissions; consented referral attribution | Portal authorization, tenant separation and browser scope/request checks |
| 5 — Monetization | Configurable plans/entitlements, trials/expiry/read preservation, usage enforcement, Stripe recurring adapter, Chapa prepaid adapter, verified webhooks and payment reconciliation guards | Decimal finance, payment signature/value/replay/ordering tests and browser invoice lifecycle |
| 6 — Advanced capabilities | AI provider adapters and permission-minimized context, task draft confirmation, document summaries, excerpt-backed research, news/saved articles, in-app/email/push infrastructure, reminder rules and reports | Mocked external HTTP boundaries, quotas/privacy/outbox tests and live application configuration states |
| 7 — Testing and deployment | Browser workflows, production frontend build, dependency locks, Docker/Compose, restricted DB roles, TLS proxy configuration, backup/restore tooling, CI and operational documentation | Exact results and unexecuted environment gates in the verification report |

## Confirmed architecture decisions

- PostgreSQL is the production source of truth. SQLite is an explicit development/test fallback and does not implement RLS.
- The application database role is a nonowner without `BYPASSRLS`; the owner role is reserved for migrations and provisioning. Runtime containers receive an allowlist of environment variables.
- Tenant membership, permission and related-record authorization are enforced by the server. Platform administrator status does not grant access to private tenant business records.
- Authentication uses opaque HttpOnly cookie sessions and CSRF validation. Reset/verification tokens are hashed and expiring. Production requires secure cookies, suitable origins, strong secrets, PostgreSQL, Redis and SMTP.
- Paid access comes from verified server-side provider state. A browser success redirect cannot activate access. Active prepaid periods are protected against conflicting provider or delayed checkout transitions.
- AI/news/push/payment providers are explicitly unavailable when not configured. No production business records, successful payments, AI answers or news articles are fabricated.
- The database outbox is durable and retryable. A separate worker delivers messages and runs reminders. Browser push remains optional; notifications also have scoped in-app storage.
- English is the release language, with localization groundwork and organization-specific currency/timezone formatting.

## Deployment acceptance still required

The operator must generate its environment, deploy the containers on its own infrastructure, configure DNS/TLS and SMTP, create an administrator, configure merchant plans, and complete staging tests using its own provider accounts. Docker image construction and real TLS, email, payment, AI/news and push delivery were not executed against an operator environment in this session.

Run the documented payment acceptance cases before accepting charges. Verify a backup restore before admitting real customer data. Decide the final business/support/legal copy for the deployment. Configure storage shared by every process before running more than one host. Capacity and availability targets require load and recovery testing for the chosen infrastructure.

## Explicit product boundaries

The release includes the connected operational workflows described above. It does not include a direct Telebirr merchant adapter, automatic Chapa refund settlement, a statutory general ledger/tax engine, a complete Amharic translation, OCR, a full-web crawler, arbitrary multi-step automation, historical feature-adoption/cohort analytics, or proof of millions-of-users capacity. Department values are membership labels. Commission payout entry records an approved external payment reference; it does not transfer money. News research summarizes retrieved headlines/excerpts and links to their sources.

These boundaries are stated in the product and integration guides so that missing external setup or a narrower capability cannot be mistaken for a working provider integration. Extend them through the existing typed APIs, permission model, provider interfaces and migrations.

## Continuing development

Use the locked dependencies, run the existing test suites, preserve migration history, and add a migration for schema changes. Keep provider calls behind server-side adapters and test their failure/replay paths. Follow the existing scope checks for every tenant resource and relationship. The next product work should be selected from the explicit boundaries above according to actual customer requirements; it should not weaken the working authorization and billing invariants.
