# MayaFlow security model and verification

## Scope

This document describes implemented controls and their limits. It is not a security certification or a statement that an unconfigured deployment is safe to expose publicly. The source includes server authorization, protected sessions, tenant policies, private storage, validated provider callbacks, audit records and regression tests. The deployment still needs correct secrets, network boundaries, TLS, outbound provider setup, patching, monitoring and backup/restore verification.

The main trust boundaries are the public browser to API, one organization to another, an external portal user to an internal workspace, platform administration to tenant content, the API to payment/AI/news providers, and workers to queued delivery payloads. The implementation handles each at the backend rather than relying on menu visibility.

## Authentication and session lifecycle

Passwords are hashed with Argon2id (`argon2-cffi`) using the configured implementation parameters: time cost 3, memory cost 65,536 KiB and parallelism 2. Password input is bounded to 12–128 characters at registration/reset. A dummy hash is verified for nonexistent login accounts to reduce obvious timing differences. Login errors do not distinguish a nonexistent email from an incorrect password.

A successful sign-in creates a cryptographically random opaque cookie token. Only its SHA-256 digest is stored in `sessions`. The cookie is HttpOnly, SameSite=Lax and Secure when production configuration requires it. Session expiry, revocation and active user state are checked on every authenticated request. Login rotates the existing browser session. Logout revokes the current session; successful password reset revokes every session for that user.

The application uses opaque server sessions, not client-supplied JWT role claims. `SESSION_SECRET` is required as deployment configuration, but this implementation does not claim to sign opaque cookie contents with it; token security depends on random entropy, digest lookup and transport protection.

Verification and password-reset tokens are random, hashed, expiring and single-use. Previous outstanding tokens of the same kind are invalidated when a new one is issued. Verification is required for normal workspace/portal mutations when enabled. An invitation is bound to an email and must be accepted by that signed-in identity. Password-reset responses remain generic.

## CSRF, origins and browser boundaries

Authenticated unsafe methods require `X-CSRF-Token` matching the session token with a constant-time comparison. Public registration/login/reset/verification endpoints do not require an existing session token, but unsafe browser requests still pass the Origin check. Signed payment callbacks use their provider signature instead of browser CSRF.

The API restricts credentialed CORS to configured origins and validates trusted hostnames. It rejects unauthorized cross-site mutation origins. Headers include `X-Content-Type-Options`, framing restrictions, referrer policy and no-store for API responses. Production uses HTTPS and HSTS. The frontend/reverse-proxy CSP must remain consistent with the assets and external integrations actually configured. Nginx uses cache expiry directives without overriding inherited security headers; remember that adding location-level `add_header` directives changes inheritance semantics.

Origin checks supplement rather than replace session and CSRF checks. A non-browser API client can omit Origin but still needs the authenticated session and CSRF token for protected writes. Never expose provider keys in Vite environment variables or client bundles.

## Roles and organization access

`current_user` authenticates identity. `require_tenant` resolves an active membership for the path organization, rejects inactive organizations and external roles, sets database scope, and checks effective permissions. An arbitrary organization UUID in a path grants no access. A cross-tenant record lookup returns a scoped not-found response.

| Built-in role | Main effective authority |
|---|---|
| Owner | Full organization permissions; sole role allowed to grant ownership/manage other owners |
| Organization administrator | Full module permissions, but cannot manage owner status or acquire ownership through a role edit |
| Manager | Broad operations; excludes role-definition writes, organization-settings writes and billing writes |
| Employee | Read customers/projects/services/team; write tasks and permitted documents; personal notifications/intelligence |
| Finance | Finance writes and reporting; read customer/project/billing context |
| Sales | Customer, task and agent writes; read delivery/services context |
| Support | Task and service writes; read customer/project context |
| Customer | External portal only, from linked customer associations |
| Agent | External portal only, from approved agent association |

Exact built-in sets are defined in `backend/app/deps.py`. Custom roles use an allowlisted permission catalog. The creator may grant only permissions they already hold. The UI hides unavailable modules, but each API path enforces permissions independently. Role changes take effect on subsequent requests without relying on claims embedded in an old cookie.

All business mutations also validate tenant-owned references. An assignee/account manager must be an active internal member of the same organization. Project/customer/service references must be available in the same organization. Subtask parentage cannot cycle or silently move across projects. Privileged relationship fields are not accepted through an unvalidated generic dictionary.

Trial expiry and plan entitlements are a separate access layer. Existing data remains available to authorized readers after expiry/downgrade, while paid edits and metered provider calls are restricted. Role ownership does not override subscription entitlements. Pure member deactivation remains possible after expiry for access revocation/seat reduction; reactivation still requires writable access, and the last active owner cannot be deactivated. Financial data is filtered from dashboard/report/AI context when finance permission is absent.

## PostgreSQL row-level security

The second migration enables `tenant_isolation` on 26 business tables. The policy expression is:

```sql
organization_id = NULLIF(current_setting('app.organization_id', true), '')
```

It is applied to both `USING` and `WITH CHECK`. The application keeps explicit organization predicates, then relies on RLS as another defense against omitted predicates. An empty/missing context yields no visible rows to the runtime role.

Verified scope is stored in the request's SQLAlchemy session and set transaction-locally. The `after_begin` hook restores it after a commit starts a new transaction. Sessions are not shared across requests. A new session resets the setting to an empty value. Portal queries, WebSocket snapshots, worker loops, organization creation and verified payment callbacks establish scope through their own authorized paths.

The database runtime role is non-owner, not a superuser, and has no `BYPASSRLS`, role-creation or database-creation capability. It receives table CRUD and sequence usage through owner-managed grants. Schema migrations and controlled seed/bootstrap commands use the schema owner. Runtime API and worker must not receive the migration-owner credential. Do not grant `TRUNCATE`, schema ownership, owner-role membership or arbitrary administrative SQL to the application account.

The 20 non-RLS tables are explicitly controlled metadata: authentication, memberships, roles, platform subscriptions/billing, audit, public content and job discovery. The public referral table holds only code-to-organization/agent routing IDs. The resolver sets tenant scope, revalidates active state and permissions, and returns only approved display names. It does not bypass row security to expose private agent rows.

RLS using an application-set context protects against accidental missing scopes. It is not a substitute for parameterized queries, database credential isolation or preventing arbitrary SQL execution: a party with unrestricted application-database SQL access could attempt to alter that context. SQLAlchemy parameter binding is used for user data, and dynamic sort fields/table choices come from fixed allowlists.

PostgreSQL table owners and superusers normally bypass policies; therefore tests must use a separate runtime role. The official [row security documentation](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) explains these distinctions, and the [configuration functions reference](https://www.postgresql.org/docs/18/functions-admin.html) defines transaction-local `set_config` behavior.

## External portals and platform administration

A customer sees only records associated with customer IDs linked to their user. The portal derives those IDs server-side and does not accept an arbitrary customer ID when submitting a service request. Draft invoices/quotations are excluded. Downloads require an explicit portal-visible association and the current authorized organization. Agent queries are restricted to the current approved agent's referrals and commissions. A pending application does not grant access to the organization's workforce or finances.

An agent's referral link records attribution only after explicit registration consent to sharing the name/email. It does not automatically enroll the registrant in the referred organization, approve a commission or initiate payment.

`is_platform_admin` permits platform operations only. `require_tenant` does not accept that flag as a membership bypass. Administration reports subscription/account aggregates and records sensitive actions. There is no generic impersonation endpoint and no claimed exceptional support-access workflow. If such access is later implemented, it needs its own scoped approval, disclosure, expiration and auditing design.

## Payment and financial integrity

Invoice, tax and balance calculations use Decimal with explicit rounding. Issued invoice monetary values are immutable through ordinary edits. Number allocation and payments use transaction locking; payment and provider references have deduplication/uniqueness controls. User-submitted `paid` status cannot settle an invoice or subscription.

Stripe and Chapa callbacks validate signatures over raw request bytes. Stripe timestamp tolerance bounds signature replay; event records prevent normal duplicate processing. Chapa events are deduplicated and verified against server-side payment state. Amount, currency, provider reference, subscription/checkout association and merchant state must match expectations before access changes. Checkout return URLs have no authority to activate a subscription. Hosted provider URLs are constrained to expected HTTPS hosts.

Manual customer payment recording is an authorized bookkeeping operation, not evidence from a gateway. Commission payout recording is also record-only. Direct Telebirr settlement is not enabled. Configure and test real merchant callbacks before using production billing; mocked provider tests do not establish merchant eligibility or settlement success.

## Private files and content handling

Uploads have a size ceiling, an allowlisted extension/type set, UTF-8 validation for text, PDF signature checking and decoded image validation with a pixel limit. File names are sanitized; storage keys are random and organization-prefixed. Download paths are resolved beneath `UPLOAD_DIR` and never accepted from user input. Files are outside the public static directory. The download handler rechecks tenant and entity access and uses attachment/no-sniff/no-store responses.

Archived document bytes are retained and continue to count toward the storage allowance. A separate reviewed retention/purge process must decide when to remove bytes permanently. The built-in validators are not a malware-scanning or content-disarm service. Deployments whose threat model requires that capability should add a scanner/quarantine step before enabling downloads.

React text rendering and server PDF escaping avoid treating normal record strings as markup. CSV export escapes formula-like values. Imported customer CSV is validated as a whole before commit. News links and push destinations use validation; push registration is limited to supported HTTPS browser-provider endpoints, preventing it from becoming arbitrary outbound HTTP access.

## Jobs, AI and operational logs

The outbox joins the business database transaction. Stable keys, locked claims, bounded retries and a fixed SMTP Message-ID reduce duplicates, but delivery remains at least once. Payloads are cleared after success. Logs record error classes/request IDs rather than reset links, prompts, recipient addresses, provider response bodies or credentials. Web server access logs should avoid sensitive query strings; invitation and verification links contain bearer secrets.

AI context is assembled from the actor's allowed data. Uploaded document access is checked again before summary extraction. Model output cannot directly mutate a business record. A proposed task must be confirmed through the normal task API. Quotas, request rates, bounded contexts, token counts and configured estimated costs are recorded without retaining whole prompts unnecessarily. Content sent to an external provider remains subject to that deployment's provider agreement and retention settings.

Production requires Redis for shared abuse counters. Development can use an in-process fallback. If production protection is unavailable, authentication fails closed rather than silently dropping limits. WebSocket handshakes are rate-limited, per-session connections are bounded per process, and session/membership validity is checked repeatedly. Incoming ping traffic does not accelerate database polling.

## What was verified

The implementation was exercised with real API calls and automated tests, not only import/build checks. The baseline 19 core and 14 commercial tests passed together on isolated SQLite databases. Additional core regressions verify retained-storage accounting and subtask project invariants. Eight separately executed PostgreSQL tests use real PostgreSQL 18.7 with an owner and a non-owner, non-BYPASSRLS runtime account. They verify the policy catalog, no-context denial, cross-tenant SQL filtering, rejected inserts/reassignment, scope restoration after commit, full registration/invoice workflows, administrative audit writes, and consented referral registration without new access grants. The current release validation report records the final expanded test totals.

A fresh migrated demo seed was also exercised: eight development accounts could sign in, internal/admin/customer/agent dashboards loaded, two fictional organizations were created, and repeating the seed preserved existing accounts. Demo seeding is rejected in production and requires explicit development opt-in. Demo email addresses use the documentation-only `mayaflow.example.com` namespace; the password is generated or supplied locally, not embedded in production source.

The tests do not establish production TLS/DNS behavior, a live restored backup, real provider delivery/settlement, sustained load capacity, accessibility certification, external penetration-test results, or compliance with a particular country's financial/privacy rules. MFA, SSO, field-level encryption, a managed antivirus service and a customer self-service data-purge workflow are not implemented claims.

## Reference material and review practice

Use the generated OpenAPI schema, `backend/app/deps.py`, `backend/app/security.py`, the explicit migrations, and `backend/tests` when reviewing a change. Add a cross-organization and unauthorized-role regression when introducing a new tenant resource. Add its row policy when appropriate and test using the non-owner runtime account, not the migration owner.

Useful primary references include [FastAPI response cookies](https://fastapi.tiangolo.com/advanced/response-cookies/), [FastAPI security dependencies](https://fastapi.tiangolo.com/tutorial/security/), and the [OWASP session management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html). The official [Nginx response-header reference](https://nginx.org/en/docs/http/ngx_http_headers_module.html) explains header inheritance. These references support review; they do not certify this application.
