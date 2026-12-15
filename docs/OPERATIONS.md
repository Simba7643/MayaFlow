# Operations, backups and recovery

## Responsibilities

| Service | Responsibility | State |
| --- | --- | --- |
| FastAPI | Authentication, permissions and business transactions | PostgreSQL and private uploads |
| Worker | Queued email/push and reminders | PostgreSQL transactional outbox |
| PostgreSQL | Source of truth, constraints, audit and RLS | Database volume |
| Redis | Shared rate limits and scheduler coordination | Redis volume |
| Nginx | Built frontend | Rebuildable image |
| Caddy | Production TLS/routing | Certificates and configuration |

## Health and diagnostics

`/health` checks process liveness. `/health/ready` checks database and configured Redis connectivity. Neither proves merchant activation, SMTP delivery or AI availability. Monitor those separately.

Use Compose status and service logs. API responses contain `X-Request-ID` for correlation. Avoid sending secrets or customer content to public issue trackers. Do not enable access logging of authentication-link query strings without redaction. The bundled proxy disables access logs by default.

## Durable delivery

The API writes notification work into the transaction that changes the business record. PostgreSQL `SKIP LOCKED` lets workers claim different jobs. A stale claim is recoverable after five minutes. Failures retry with backoff up to eight attempts, then remain available for investigation.

Delivery is **at least once**. Unique event keys and stable email Message-ID values reduce duplicates, but a crash after SMTP accepts a message and before the completion transaction can cause another delivery. SMTP is not an exactly-once service.

After successful delivery, the stored job payload is erased. Failed jobs retain their payload for retry. Restrict operational database access and define retention for exhausted jobs. Inspect status without dumping private message bodies:

```sql
SELECT id, kind, attempts, available_at, locked_at, last_error
FROM outbox_jobs
WHERE completed_at IS NULL AND attempts >= 8
ORDER BY available_at;
```

After fixing the cause, an authorized operator can reset one selected job's attempts and availability in a controlled maintenance transaction. Do not replay all historical jobs. No public route exposes arbitrary outbox payloads.

## Reminders and preferences

Task reminders target active assignees and use stable per-day keys. Trial warnings target owners. Settings provides controlled reminder rules. Delivery rechecks preferences and account/membership state. Authentication emails remain necessary transactional messages.

WebSockets repeatedly validate sessions and membership and tell the UI to refresh its scoped notification data. They do not broadcast business records. Push requires VAPID keys, a supported browser push service and explicit browser permission.

## Back up database and documents

```bash
ops/backup.sh /secure/path/mayaflow-backups
```

The script writes a PostgreSQL custom-format dump, the private uploads archive and checksums, using restrictive permissions. It does not transfer data elsewhere or include populated environment secrets. Encrypt before off-site transfer and keep encryption keys and runtime secrets separately.

Set frequency and retention to your recovery objectives. If a day's lost updates is unacceptable, use continuous PostgreSQL archiving or a managed recovery solution. A backup is not proven until a recovery rehearsal succeeds.

## Restore to an isolated environment first

Check the checksum file and target Compose project before restoring. Use a compatible PostgreSQL version.

```bash
docker compose stop backend worker
ops/restore.sh backups/mayaflow-TIMESTAMP --confirm-replace-database
docker compose run --rm migrate
docker compose up -d backend worker
```

The explicit flag acknowledges database replacement. The script uses the current Compose deployment; it does not discover or choose a server. Verify `.env` and project identity yourself. No restore was performed on your infrastructure during source generation.

After restoring, verify organization counts, sample invoices/payments, document downloads, runtime-role grants, RLS and login. Inspect pending notifications before resuming outbound delivery.

## Rotation and lifecycle

Rotate application database credentials through PostgreSQL and update the runtime URL. Rotate owner credentials independently. Editing `.env` alone does not change a PostgreSQL password; initialization scripts run only when creating the volume.

Rotate external keys using the provider's procedure and restart affected services. Keep webhook secrets synchronized. Revoke opaque session rows to terminate active sessions when required.

Archive actions retain business data and hide it from normal lists; they do not promise legal deletion or disk reclamation. Expired trials preserve records and exports. Define actual retention, account closure and backup policies before using the platform commercially.

## Scaling

Indexed relational records, bounded lists, shared rate limits and separate workers support growth. They are not measured capacity claims. Monitor query latency, lock contention, upload storage, job backlog and API errors, then expand infrastructure based on evidence. Preserve tenant enforcement and shared storage semantics when introducing replicas or new storage services.
