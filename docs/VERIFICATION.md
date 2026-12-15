# MayaFlow release verification

Release **1.0.0 source delivery**, verified on **11 December 2026 in America/Bogota**. Some machine timestamps fall on 12 December in UTC. This record describes checks actually executed against the delivered application. It distinguishes local code verification from deployment and external-provider acceptance.

## Executed results

| Check | Result | Evidence |
| --- | --- | --- |
| Backend workflow, security, commercial and operations suite | **71 passed**, no failures; eight PostgreSQL-only cases skipped in this run | [Backend JUnit](verification/backend.xml) |
| Real PostgreSQL restricted-role suite | **8 passed**, no skips or failures | [PostgreSQL JUnit](verification/postgres.xml) |
| Frontend component, form, navigation and business-state tests | **34 passed** across five test files | [Machine-readable summary](verification/summary.json) |
| Connected Chromium browser workflows | **11 passed**, no skipped, failed or flaky cases | [Machine-readable summary](verification/summary.json) |
| Frontend production build | **Passed** strict TypeScript compilation and Vite production bundling | Reproduce with `npm run build` |
| PostgreSQL migrations and model consistency | **Passed** all four migrations and `alembic check`; no schema drift | Migration files and reproduction steps below |
| Source format and critical Python diagnostics | **Passed** Prettier, Ruff formatting and Ruff F821/F822/F823/E9 checks | Source and formatting commands below |

The eight PostgreSQL tests were executed separately, so the combined backend coverage is **79 unique passing cases**. Across the backend, frontend and browser suites there are **124 passing cases**. This is a count of executed cases, not a code-coverage percentage or proof that every possible interaction has been exhaustively tested.

The last backend run also reproduced and fixed a real UTC rollover defect: the report default used the host's local date while database timestamps were UTC. Three added regression cases exercise hosts ahead of and behind UTC, inclusive UTC reporting/dashboard ranges, admin acquisition boundaries, workspace-local overdue dates and an invalid-timezone fallback.

## Verified environment

| Component | Executed version |
| --- | --- |
| Python | 3.12.16 |
| FastAPI / Starlette | 0.168.0 / 1.10.0 |
| SQLAlchemy / Alembic | 2.1.10 / 1.20.1 |
| Pydantic / psycopg | 2.14.4 / 3.3.10 |
| pytest | 9.2.0 |
| PostgreSQL | 18.7 |
| Node.js | 24.24.0 |
| React / TypeScript | 19.3.1 / 5.9.3 |
| Vite / Vitest | 7.3.8 / 4.1.12 |
| Playwright / headless Chromium | 1.66.0 / 158.0.8127.0 |

The Python and npm lockfiles record the resolved dependencies. The environment's standard Playwright browser download was unavailable, so the local browser run used an external Chromium binary with `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`. That environment-only browser package and its binaries are excluded from the source archive. The included CI and normal instructions install Playwright Chromium conventionally.

## Backend coverage and tenant isolation

The main suite uses disposable SQLite databases for fast application checks. It covers registration and verification, password recovery and session revocation, invitations and role assignment, organization isolation, scoped CRUD and related IDs, last-owner protection, resource constraints, document access, expired-trial behavior, entitlements, decimal finance, invoice immutability, payment reconciliation, portals, referral consent, notification/outbox behavior, reports and AI/news boundaries.

Payment tests use signed controlled payloads and mocked provider HTTP responses. They verify expected amounts, currencies, references and prices, replay handling, delayed-event ordering, paid-period protection and failure paths. AI/news tests exercise configured provider request/response formats, quota enforcement, source metadata and permission-minimized context with controlled external HTTP responses. They do not contact a live merchant, model or news account.

The separate PostgreSQL suite uses an actual migrated PostgreSQL database. It verifies that the runtime role owns no application tables and has neither superuser nor `BYPASSRLS` capability. It checks policies on all **26 tenant business tables**, absence of data without tenant context, filtered unscoped SQL, rejection of foreign inserts and reassignment, and context restoration without leakage after commits. It also exercises real API registration, CRUD, invoices, administrative audit behavior and consented referrals with the restricted runtime role.

The current schema contains **46 application tables** and four explicit migrations. PostgreSQL metadata comparison found no model/schema drift. The generated [OpenAPI document](openapi.json) describes **122 paths and 174 operations**.

## Connected browser workflows

The browser suite starts a disposable migrated database, seeds clearly fictional organizations, runs FastAPI and Vite, and drives the UI against the real API. The authentication and invitation cases invoke the actual worker and read the private development email outbox. There is no test-only API for bypassing authentication or verification.

1. Load public product/solution/pricing pages, change the pricing interval and submit the contact form.
2. Create a customer, project and assigned task; change board status; check calendar/timeline views and persistence after reload.
3. Create and issue an invoice, verify the decimal total, record a receipt and download its PDF.
4. Load 25 workspace routes without page-runtime errors or unexpected HTTP API errors.
5. Create a customer service request and verify that the customer cannot enter the internal company workspace.
6. Load the agent portal and nine platform-administration tabs with their distinct scopes.
7. Exercise mobile navigation and dark theme at 390 × 844, with a bounded document width.
8. Register, deliver and follow the verification email, request a password reset and sign in using the replacement password.
9. Deliver a team invitation, verify the new account, accept employee membership and confirm restricted finance navigation.
10. Publish a platform update, read it on the public website and remove it with confirmation.
11. Upload, download and archive a private document through the authenticated UI.

Subscription checkout and expired-trial enforcement are covered by backend and frontend-state tests. An actual hosted provider purchase is not part of the local browser suite.

## Visual review

The included screenshots are captures of the running application with fictional development data. The public product preview is illustrative; authenticated figures come from the seeded database. Desktop marketing, workspace/CRM, customer/agent portals, administration and the mobile workspace were reviewed for layout and readability.

- [Public website](screenshots/website.png)
- [Company workspace](screenshots/workspace.png)
- [Customer management](screenshots/customers.png)
- [Mobile workspace](screenshots/mobile.png)
- [Customer portal](screenshots/customer-portal.png)
- [Agent portal](screenshots/agent-portal.png)
- [Platform administration](screenshots/administration.png)

A real mobile overflow found during browser testing was corrected at the table's positioning container. Portal role selection for accounts with different memberships, profile refresh, pending checkout retries, configured Enterprise pricing and expired paid-period display have focused frontend regression coverage. These checks do not constitute a full accessibility or cross-browser certification.

## Reproduce the checks

Install the backend and frontend dependencies as described in the [README](../README.md). From the backend directory, with its virtual environment active:

```bash
python -m pytest -q --junitxml=test-results/backend.xml
```

To run the PostgreSQL cases, provision a **disposable** PostgreSQL database and a nonowner runtime role using the same permissions as `ops/init-database.sh`. Set `POSTGRES_TEST_OWNER_URL` and `POSTGRES_TEST_APP_URL` to their SQLAlchemy connection URLs. Apply migrations using the owner URL, then run:

```bash
DATABASE_URL="$POSTGRES_TEST_OWNER_URL" alembic upgrade head
DATABASE_URL="$POSTGRES_TEST_OWNER_URL" alembic check
python -m pytest -q tests/test_postgres_rls.py
```

The included GitHub Actions workflow provisions this environment and runs the suites. The local commands above were executed during delivery; a workflow file alone is not a claim that GitHub Actions has run in your repository.

From the frontend directory:

```bash
npm ci
npm test
npm run build
npm run format:check
npx playwright install chromium
npm run test:e2e
```

Activate the backend virtual environment before starting browser tests, or set `PYTHON_BINARY` to its Python executable. The browser configuration starts FastAPI and Vite itself. It uses private disposable development data, never a production database. Linux hosts may use `npx playwright install --with-deps chromium` to install browser OS dependencies as well.

Ruff is an optional development dependency. From the source root:

```bash
ruff format --check backend/app backend/tests backend/alembic ops/configure_env.py
ruff check --select F821,F822,F823,E9 backend/app backend/tests backend/alembic ops/configure_env.py
```

## Observed warnings and unexecuted acceptance

The backend run reports an upstream Starlette/TestClient deprecation warning. The Vite build removes two malformed purity annotations from a dependency; compilation and bundling succeed. Rapid development-page reloads can produce closed WebSocket/proxy messages and trigger the intentional connection rate limit; the browser checks report no unexpected HTTP API failures or page-runtime errors. These observations are recorded rather than represented as deployment failures or hidden by disabling protection.

No Docker daemon was available, so **Docker image construction and a complete Compose launch were not executed**. Dockerfiles, the role-provisioning script, environment generator, reverse proxies, health checks, backup/restore commands and deployment instructions are supplied. The source checks above do not establish those services on your infrastructure.

The following still require the operator's environment: DNS/TLS, SMTP deliverability, merchant eligibility and sandbox/live payment acceptance, browser-push delivery, real AI/news credentials, backup restoration, monitoring, sustained load and recovery targets. No real charge, refund, commission transfer or message to an external customer was performed during verification. No independent penetration test, regulatory certification, millions-of-users load test or contractual uptime claim is made.

The [feature matrix](FEATURE_MATRIX.md) records the narrower product capabilities, including prepaid Chapa, unavailable direct Telebirr, English-first localization, excerpt-based research and task-reminder automation. Follow [deployment](DEPLOYMENT.md), [billing](BILLING.md), [integrations](INTEGRATIONS.md) and [operations](OPERATIONS.md) for staging acceptance before using real customer data.
