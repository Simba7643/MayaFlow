# Production deployment

## Supported layout

One VPS can host the unified-domain deployment. Docker Compose runs the web application, FastAPI, worker, PostgreSQL, Redis and an optional Caddy TLS reverse proxy. A one-shot migration container finishes before the application starts. Separate servers for each portal are not required.

The default routes are `/`, `/workspace`, `/admin`, `/portal` and `/api/v1` on one HTTPS hostname. This keeps cookies, CSRF and WebSocket origins on one site. Multiple subdomains can be configured at the proxy, but cookie scope, allowed origins and API routing need a deliberate deployment review; that topology is not automatically enabled.

Use separate installations and secrets for development, staging and production. Do not promote the demonstration database into production.

## Host preparation

Install a maintained Linux distribution, Docker Engine and Compose v2. Point DNS to the host and permit TCP 80/443; UDP 443 is optional for HTTP/3. Keep database, Redis and FastAPI ports private. Compose exposes web port 8080 only on loopback, and Caddy's public ports only with its production profile.

Choose resources using staging measurements of your own records, documents and concurrent work. This release does not claim measured million-user capacity. The API and workers can scale separately while sharing consistent database, Redis and private document storage.

## Environment

```bash
python3 ops/configure_env.py --production --domain app.your-company.com
```

Privately edit `.env` with the actual SMTP account, sender and support address, and optional providers you intend to enable. Configure your mail provider's required domain DNS records. The generated secrets are distinct for the application database role, migration owner and application configuration.

`DATABASE_URL` uses the nonowner `mayaflow_app` role. `MIGRATION_DATABASE_URL` is supplied only to the one-shot migration service. Runtime containers receive an explicit environment allowlist, which excludes database-owner credentials.

Production startup rejects SQLite, weak/example session secrets, insecure cookies, a non-HTTPS public URL, missing SMTP, missing Redis or enabled demo seeding. These checks catch configuration errors; they do not replace staging verification.

## Start the deployment

```bash
docker compose --profile production up -d --build
docker compose ps
docker compose logs --tail=100 migrate backend worker caddy
```

Caddy obtains HTTPS for your hostname. API requests pass directly to FastAPI through the trusted proxy; static pages are served by Nginx. The API container is not published publicly. If changing this topology, sanitize forwarding headers and constrain trusted proxy addresses.

Check `/health/ready`, `/docs`, the homepage and login. Create the initial administrator:

```bash
docker compose exec backend python -m app.cli create-admin --email administrator@your-company.com --name "Platform administrator"
```

Confirm plan prices, trial days, employee capacity, AI requests, storage and feature entitlements in the admin portal. The requested starting monthly prices are database configuration: $5/$15/$39/$99 and custom Enterprise. Initial annual amounts are twelve monthly payments; no unapproved discount is implied.

## Payments and integrations

Follow [INTEGRATIONS.md](INTEGRATIONS.md). Stripe requires your merchant account, mapped price IDs, signing secret and configured Customer Portal. Chapa requires its hosted checkout and verified notification flow; its implementation uses prepaid calendar periods, not an unsupported recurring-debit promise.

Before enabling live payments, run merchant sandbox tests for success, failure, duplicate callbacks, cancellation, renewal and refund reconciliation. Automated tests exercise controlled provider responses; they do not prove that your merchant account is eligible or activated. Return-page query parameters never grant access.

## Staging acceptance

Verify the following against disposable staging accounts:

1. Registration, delivered email verification, password recovery and session revocation.
2. Employee, customer and agent invitations, acceptance and role boundaries.
3. Customer/project/task/service workflows and their external portal views.
4. Quotation approval, invoice issuance, manual receipt recording and PDF/report exports.
5. Subscription sandbox purchases, replayed signed events and failure handling.
6. A second organization's inability to see or mutate the first organization's records.
7. Read-only access and preserved exports after an expired trial.
8. Email, WebSocket and browser push delivery where enabled.
9. Valid/invalid uploads and authorized document downloads.
10. Recovery from a database and document backup into a separate environment.

These are launch procedures for the requested application, not actions already completed against your infrastructure.

## Release updates

Take and verify a backup. Review migrations, rehearse on staging and retain the previous images until the new release passes acceptance.

```bash
ops/backup.sh
docker compose build backend web
docker compose stop backend worker
docker compose run --rm migrate
docker compose --profile production up -d backend worker web caddy
```

Do not run schema-changing migrations concurrently from several replicas. A database migration can make code-only rollback insufficient; assess the data rollback or restore plan before upgrading.

## Storage and multiple hosts

The bundled private volume is suitable for one host with backups. Multiple API hosts need a shared private storage implementation; do not give each replica unrelated local upload directories. Every download remains authorized through the API. Files are never served as a public raw upload directory.

## Environment-dependent validation

Dockerfiles, Compose, role initialization and proxy configuration are included. A Docker daemon was not available in the build environment, so full container-image builds, your public DNS/TLS, SMTP delivery and merchant onboarding were not exercised there. Those remain explicit deployment checks.
