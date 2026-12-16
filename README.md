# MayaFlow — Business Operations Cloud

**Everything Your Business Needs. One Connected Workspace.**

This repository contains the MayaFlow public website, company workspace, platform administration, customer and agent portals, real backend, relational database migrations, payment adapters, background worker, automated tests and deployment configuration.

Business records live in the database. The browser stores interface preferences and the selected workspace; it is never the source of truth for customers, projects, invoices or permissions.

## Documentation

| Goal | Guide |
| --- | --- |
| Deploy on a VPS | [Production deployment](docs/DEPLOYMENT.md) |
| Review completed checks and remaining launch tasks | [Verification](docs/VERIFICATION.md), [progress](docs/PROGRESS.md) |
| Understand services and tenancy | [Architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md) |
| Integrate with the backend | [API guide](docs/API_GUIDE.md), [OpenAPI JSON](docs/openapi.json), running `/docs` |

| Connect payments, email, AI and news | [Integrations](docs/INTEGRATIONS.md) |
| Review subscription rules and provider acceptance | [Billing](docs/BILLING.md) |
| Trace the original brief to implementation and boundaries | [Feature matrix](docs/FEATURE_MATRIX.md) |
| Use the visual identity | [Brand and interface guide](docs/BRAND.md) |
| Run backups and recovery | [Operations](docs/OPERATIONS.md) |
| Review authentication and authorization | [Security](docs/SECURITY.md) |


## Quick start with Docker

Install Docker Engine, Compose v2 and Python 3 to generate local secrets. From this folder:

```bash
python3 ops/configure_env.py
docker compose up -d --build
```

Open **http://localhost:8080**. Interactive API documentation is at **http://localhost:8080/docs**. Startup applies migrations and initializes configurable subscription plans. It does not create fictional business data or a shared administrator password.

The generator creates fresh database and application secrets, preserves an existing `.env`, and sets restrictive file permissions. Keep the populated `.env` private. `.env.example` is a template, not production credentials.

### Register your own account

Use `/register` to choose an individual workspace, organization, customer account or agent account. Individual and organization accounts receive a workspace. External accounts receive no implicit access to a company's private records. New organizations receive the configured trial, initially 30 days.

When SMTP is absent in development, the worker saves emails to a private local outbox. View the latest verification message for your account with:

```bash
docker compose exec backend python -m app.cli dev-mail --email you@example.com
```

Follow the displayed link. If no email exists, check that the worker is running. Outbox files are not publicly served. Production requires SMTP and disables the development mail inspection command.

### Optional development examples

```bash
docker compose run --rm -e ENABLE_DEMO_SEED=true backend python -m app.cli seed-demo
```

This opt-in command creates Nile Digital Studio and Atlas Field Services as clearly labeled fictional organizations. It prints a **random development password once**. Re-running it preserves existing accounts and passwords.

| Account | Address | Purpose |
| --- | --- | --- |
| Owner | `owner@mayaflow.example.com` | Main workspace and billing |
| Manager | `manager@mayaflow.example.com` | Delivery and team management |
| Employee | `employee@mayaflow.example.com` | Restricted staff workflow |
| Finance officer | `finance@mayaflow.example.com` | Invoices and expenses |
| Customer | `customer@mayaflow.example.com` | Associated customer records |
| Agent | `agent@mayaflow.example.com` | Own referrals and commissions |
| Second owner | `owner2@mayaflow.example.com` | Separate organization |
| Platform administrator | `admin@mayaflow.example.com` | Platform metadata |

These use the reserved `example.com` documentation namespace. Demo seeding is blocked in production. No real funds move when fictional payments or commissions are inserted.

### Create an initial administrator

```bash
docker compose exec backend python -m app.cli create-admin --email administrator@your-company.com --name "Platform administrator"
```

The command prompts for a password and never silently promotes an existing account. Automated provisioning may provide `INITIAL_ADMIN_PASSWORD` through a secret manager for this command only. Platform administration does not grant unrestricted access to tenant content.

## Application areas

| Area | Route | Behavior |
| --- | --- | --- |
| Public website | `/` | Product, solution, pricing, about and working contact pages |
| Authentication | `/login`, `/register` | Cookie sessions, email verification, password recovery and invitations |
| Company workspace | `/workspace` | Overview, CRM, projects, tasks, services, workforce, agents, finance, reports, documents, intelligence, notifications and settings |
| External portals | `/portal` | Customer and agent records with separate access rules |
| Platform administration | `/admin` | Platform aggregates, account status, plans, content, subscriptions and audit history |
| API reference | `/docs` | Documentation generated from the running API |

Projects/tasks share underlying records across list, board, calendar and timeline views. CRM supports CSV import/export. Finance supports decimal-safe invoice lines, stable numbering, immutable issued financial details, payment records and PDFs. Recording a manual receipt is an audited accounting action; it is not a money-transfer operation.

## Services requiring credentials

| Integration | Server configuration | Missing configuration |
| --- | --- | --- |
| Email | `SMTP_*` | Private outbox in development; startup fails in production |

| Stripe | Secret key, signing secret and configured price IDs | Checkout unavailable |
| Chapa | Merchant secret API key and webhook signing secret | Checkout unavailable; configured flow provides prepaid periods |
| Direct Telebirr | Approved merchant adapter required | Explicitly unavailable; Chapa may expose eligible methods |
| AI | `AI_API_KEY`, model and endpoint | Core application remains available; AI explains its unavailable state |
| News | `NEWS_API_KEY` | No fabricated articles |
| Push | VAPID keys and browser permission | In-app/email continue; browser push disabled |

Keep every service secret on the server. Payment return URLs never activate a subscription; verified server events and expected payment values do.

## Local source development

Python 3.12 and Node.js 24 were used for verification. PostgreSQL is the deployment database. SQLite is a local-development and fast-test fallback, and does not exercise PostgreSQL row-level security.

Backend terminal:

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.lock
alembic upgrade head
python -m app.cli bootstrap
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

On Windows, activate `.venv\Scripts\activate`. By default the database is `backend/data/mayaflow.db`. Set `DATABASE_URL` before migrations to use PostgreSQL.

Worker terminal:

```bash
cd backend
. .venv/bin/activate
python -m app.worker
```

`python -m app.worker --once` schedules and drains currently available jobs, then exits. Authentication emails are delivered by this worker.

Frontend terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. Vite proxies API requests to port 8000. To create source-development examples, run `ENABLE_DEMO_SEED=true python -m app.cli seed-demo` from the backend environment.

## Tests and builds

```bash
cd backend
python -m pytest -q
alembic check
```

```bash
cd frontend
npm test
npm run build
```

PostgreSQL tests require `POSTGRES_TEST_OWNER_URL` and `POSTGRES_TEST_APP_URL` for an explicitly provisioned disposable database, migrated schema and nonowner runtime role. The included CI workflow creates these roles and runs the PostgreSQL tests. Browser workflows and their invocation are documented in [verification](docs/VERIFICATION.md).

## Source layout


- `frontend/src`: reusable components, layouts, pages, auth context, typed API helpers and localization resources.
- `frontend/public`: original brand assets, favicon and notification service worker.
- `backend/app/routers`: modular public, authentication, workspace, commercial and operational APIs.
- `backend/app/providers`: payment provider implementations.
- `backend/app/models*.py`: relational business and operational models.
- `backend/alembic`: explicit schema, tenant-policy and feature migrations.
- `backend/tests`: actual workflow, permission, payment and isolation regression tests.
- `ops`: secrets generation, database roles, reverse proxy, backup and restore scripts.
- `docs`: architecture, deployment, API, security, integration and operating guides.

## Deployment status

This is deployable source with automated verification and explicit production configuration. It has not been installed on your infrastructure, connected to your merchant accounts, or certified against a production workload. Provision the external services, complete staging acceptance and verify recovery before admitting real customers. The verification document records what was run and what remains environment-dependent.
