# MayaFlow data model

## Persistence conventions

The current SQLAlchemy metadata contains **46 relational tables**. PostgreSQL is the deployment database. SQLite is supported for local development and fast API tests; it does not provide PostgreSQL row-level security. Four explicit Alembic revisions build the schema, add PostgreSQL policies, add configurable plan entitlements and add public referral routing.

Primary entity IDs are UUID strings. Foreign keys link identities, organizations and business records. Tenant entities include an indexed `organization_id`; many also carry `created_at`, `updated_at` and nullable `archived_at`. Public serializers emit ISO date/time values and decimal strings and omit password hashes, token hashes, CSRF secrets and internal storage paths. Money uses `Numeric(18,2)` and Python `Decimal`; invoice quantity/tax-rate fields have separate declared precision. The billing adapters accept supported two-decimal settlement currencies. The implementation does not silently convert or sum unlike currencies.

RLS in the following tables means the PostgreSQL migration enables `tenant_isolation` with both read/update and insert checks. Application authorization remains required on every endpoint.

## Identity, tenancy and permissions — 9 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `users` | Global account identity; normalized unique email, Argon2id password hash, active and verified state, platform administrator flag | No: authentication metadata |
| `organizations` | Workspace identity, localization, currency, settings, current plan/access state, trial and paid-period dates | No: membership and platform lookups |
| `organization_members` | Unique organization/user pair; role, department, active state | No: authorization bootstrap |
| `roles` | Organization-owned custom role name and description; unique within an organization | No: authorization metadata |
| `permissions` | Allowlisted permission identifiers | No: catalog |
| `role_permissions` | Role/permission join, composite primary key | No: authorization metadata |
| `sessions` | User, SHA-256 digest of random bearer cookie, CSRF token, expiration and revocation | No: authentication metadata |
| `auth_tokens` | Hashed, expiring, single-use email verification and reset tokens | No: authentication metadata |
| `invitations` | Organization, invited email/role, inviter, optional customer link; hashed token and accepted/revoked/expiry state | No: invitation discovery before membership |

Built-in roles are defined in code so their semantics remain consistent. Custom roles are database records whose permissions are constrained to the recognized catalog and to permissions the assigning actor holds. Deactivating a membership affects subsequent requests and WebSocket authorization. A workspace must retain an active owner. An individual workspace and a later company organization use the same membership model.

## Customer and operational work — 10 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `customers` | Organization-owned individual/company record; optional account manager and linked portal user | Yes |
| `customer_contacts` | Additional named contacts under a customer | Yes |
| `projects` | Optional customer/owner, budget, dates, priority, state and progress | Yes |
| `project_members` | Project/user membership with organization association | Yes |
| `tasks` | Optional project/assignee, deadline, priority, status and self-reference `parent_id` | Yes |
| `milestones` | Project milestones and completion dates/state | Yes |
| `services` | Organization catalog, price/currency, publication and availability | Yes |
| `service_requests` | Customer, optional service and assigned employee, request progress and feedback | Yes |
| `comments` | Organization, author and validated project/task/request/customer/invoice/quotation reference; optional portal visibility | Yes |
| `documents` | Private stored-file metadata, checksum, size/type, uploader, optional record association and portal visibility | Yes |

Subtasks deliberately reuse `tasks.parent_id`; there is no second `subtasks` table with duplicated task behavior. The API validates parentage and rejects cycles. Related project, customer, service, assignee and account-manager IDs are validated within the same organization before a write. Polymorphic comment/document references are validated by their corresponding entity resolver.

An external customer can be associated with one or more customer records through `portal_user_id`. Portal projects, invoices, requests, quotations and documents are then selected from those associations. A shared document additionally requires `portal_visible=true` and a permitted entity association. A raw storage key is not a public download URL.

## Finance and partner operations — 10 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `invoices` | Customer invoice header, issued number, immutable issued amounts, paid balance, currency and status | Yes |
| `invoice_items` | Invoice line quantity, unit price, tax rate and calculated amounts | Yes |
| `invoice_sequences` | One row per organization; locked allocation of the next invoice number | Yes |
| `payments` | Authorized manual payment record, invoice, amount, method, reference and recorder | Yes |
| `expenses` | Organization expense amount/currency, date, category and vendor | Yes |
| `quotations` | Customer and optional service request, amount/currency, validity, terms and decision | Yes |
| `agents` | Organization-specific partner profile, optional linked user, status, referral code and commission rule | Yes |
| `public_referral_codes` | Public code-to-organization/agent routing identifiers only; resolver rechecks the private agent under tenant scope | No: controlled public routing |
| `referrals` | Agent-owned potential customer and referral progress; optional converted customer | Yes |
| `commissions` | Agent, optional referral/invoice, amount, rule explanation, approval and recorded payout state | Yes |

Invoice numbering is unique per organization. Issuing an invoice locks its monetary content; later payment records update the balance through an authorized action. Creating or patching an invoice cannot simply set it to paid. A manual payment record represents a staff-attested bookkeeping entry, not a payment-gateway charge. Commission approval and payout recording are explicit finance actions; recording a payout does not transfer money.

## Platform monetization — 6 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `subscription_plans` | Configurable public plan catalog, price/currency, capacity, storage, trial, AI request allowance and module entitlements | No: platform catalog |
| `subscription_prices` | Provider price catalog/history used to recognize configured prices across plan edits | No: platform billing |
| `subscriptions` | One subscription per organization; provider references, status, plan, period and cancellation state | No: controlled billing metadata |
| `billing_checkouts` | Expected organization/user/plan/amount/currency/interval and provider checkout reference | No: signed callback correlation |
| `billing_transactions` | Verified subscription-payment/receipt records and refunded amount | No: platform revenue metadata |
| `payment_events` | Provider/event deduplication, processing time and result | No: signed webhook inbox |

These records describe MayaFlow's subscription business. They are separate from the tenant's customer invoices and payments. The platform administrator can inspect subscription aggregates without querying tenant invoice contents. Callback handlers correlate verified provider data with an existing checkout/subscription and set tenant context before any organization-specific activity write.

## Notifications, intelligence and automation — 7 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `notifications` | Organization/user recipient, title/body/link, read state and unique event key | Yes |
| `notification_preferences` | Unique organization/user delivery preferences and category controls | Yes |
| `push_subscriptions` | Organization/user browser subscription, approved endpoint and public delivery keys | Yes |
| `outbox_jobs` | Durable delivery payload, idempotency key, available/claimed/completed times, retry count and sanitized error class | No: worker queue discovery |
| `ai_usage` | Organization/user provider request metadata, token counts, cost estimate, status and latency | Yes |
| `saved_articles` | User's organization-scoped saved external articles and source URLs | Yes |
| `automation_rules` | Named supported task reminder triggers, enabled state and configuration | Yes |

Outbox payloads may temporarily contain email verification/reset links or private notification content. Successful delivery clears payloads. Operators must protect the database and development `.eml` directory as private application data. A failed job remains after its retry budget is exhausted so it can be investigated; it is not available through a public queue browser.

## Governance and public content — 4 tables

| Table | Main relationships and purpose | RLS |
|---|---|---|
| `activity_logs` | Organization-scoped actor/action/entity activity for workspace history | Yes |
| `audit_logs` | Sensitive action metadata, including platform actions that may have no organization | No: controlled audit endpoints |
| `contact_submissions` | Validated public contact requests | No: public write / controlled administrator read |
| `platform_content` | Announcements, FAQs, support information and product updates with publication state | No: public published view / administrator writes |

That inventory totals **26 RLS tables** and **20 tables with explicit application-level access rules**. RLS is not a replacement for policy checks on the latter tables.

## Retention and operational considerations

Most business deletes are archival updates. Session and one-time token validity is determined from expiry/revocation/usage fields. Trial expiry does not remove data. Archiving a document removes ordinary access but retains its protected bytes; a legally reviewed retention and purge policy should define when archived content can be physically removed. This package does not schedule arbitrary irreversible deletion of customer records.

Indexes cover tenant references, identity lookup, status, date and common association keys. Constraints protect unique organization membership, role names, identifiers, event keys, invoice numbering and financial ranges. High-volume deployments should review query plans, add workload-specific composite indexes, and introduce keyset pagination or materialized aggregates where measured. These changes should be made through migrations and verified against both API access rules and PostgreSQL policies.

## Migrations and authoritative references

Apply `alembic upgrade head` as the schema owner, then run API/worker with the non-owner application credential. Do not run the live service using `MIGRATION_DATABASE_URL`. The base migration contains explicit DDL rather than importing live ORM metadata during upgrade.

PostgreSQL policy semantics and transaction-local configuration are described in the official [row security documentation](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) and [configuration functions reference](https://www.postgresql.org/docs/18/functions-admin.html). See `SECURITY.md` for the tested actor and database-role boundaries.
