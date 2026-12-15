# Integration configuration

MayaFlow connects to external services from the backend. Provider credentials belong in the deployment environment, never in a `VITE_*` variable or a browser form. The integration status API reports configuration presence and a reason when unavailable; it does not test merchant eligibility, SMTP delivery, model access or a provider's commercial license.

Use separate provider accounts or sandbox credentials, webhook secrets, databases and domains for development, staging and production. This source delivery did not activate merchants, send live payments or verify your external accounts. See [BILLING.md](BILLING.md) for payment configuration and reconciliation, [DEPLOYMENT.md](DEPLOYMENT.md) for the runtime environment and [VERIFICATION.md](VERIFICATION.md) for the tests actually performed.

## Runtime map

| Integration | Backend configuration | Missing configuration |
| --- | --- | --- |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`, `SUPPORT_EMAIL` | Development writes private `.eml` files; production startup requires SMTP |
| Stripe | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_API_VERSION`; database plan price IDs | Checkout returns a clear unavailable error |
| Chapa V2 | `CHAPA_SECRET_KEY`, `CHAPA_WEBHOOK_SECRET`, `CHAPA_API_BASE`, `CHAPA_MODE` | Checkout returns a clear unavailable error |
| Direct Telebirr | No enabled adapter | Merchant onboarding and a separate integration are required |
| AI | `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, `AI_API_MODE` | AI actions return HTTP 503; ordinary business modules continue working |
| NewsAPI | `NEWS_API_KEY`, `NEWS_API_URL` | Feed returns `available: false` with an explanation and no articles |
| Browser push | `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_SUBJECT` | Browser push is unavailable; in-app notifications still work |
| Files | `UPLOAD_DIR`, `MAX_UPLOAD_BYTES`; plan `storage_limit_mb` | Private local storage is the supplied implementation |

`GET /api/v1/orgs/{org_id}/integrations` is available to an authenticated internal member of that organization. It returns sanitized provider status, not credentials. Configuration changes use the server environment or authorized plan administration, not that endpoint. `PUBLIC_URL` is the browser-facing origin used in links and provider returns. Configure the same application environment for the API and worker.

## Email and the transactional outbox

Example environment:

```dotenv
SMTP_HOST=smtp.your-mail-provider.example
SMTP_PORT=587
SMTP_USERNAME=your-smtp-user
SMTP_PASSWORD=replace-in-private-environment
SMTP_FROM=MayaFlow <notifications@your-company.example>
SMTP_STARTTLS=true
SUPPORT_EMAIL=support@your-company.example
```

Use the SMTP provider's actual hostname, credentials and verified sender. The supplied worker uses Python `smtplib.SMTP`, followed by STARTTLS when enabled. Implicit TLS through `SMTP_SSL` on port 465 is not implemented. Keep `SMTP_STARTTLS=true` for an external SMTP service that supports this connection mode. Follow your provider's sender-domain and DNS requirements.

Registration verification, password recovery, employee/portal invitations and configured support contact messages use the durable outbox. Supported business notifications can also enqueue email when the recipient has a verified address and email notifications enabled. Contact submissions are stored in the database even when `SUPPORT_EMAIL` is empty; a platform administrator can review them through the support list.

The worker must run for delivery:

```bash
docker compose logs --tail=100 worker
```

The API commits an outbox row together with the business operation. Workers claim jobs with database locks, retry transient failures with backoff and recover stale claims. Event keys prevent duplicate queue entries. Delivery remains **at least once**: a process failure after SMTP acceptance can cause a retry. Completed jobs have their payload erased; failed jobs retain the payload for investigation and retry. See [OPERATIONS.md](OPERATIONS.md) for queue maintenance.

### Local development without SMTP

With `SMTP_HOST` empty outside production, the worker writes messages to `DEV_OUTBOX_DIR`, default `./data/dev-outbox`. The Docker deployment uses its private application data volume. The directory is created with mode `0700` and individual messages with mode `0600`; they are not exposed by the web server. Read the files locally to follow verification/reset/invitation links for disposable development users. Never publish the outbox as a static directory: its links are credentials.

Setting SMTP variables is not a delivery test. In staging, verify actual receipt, sender identity, link origins, expiration and password-reset session revocation using accounts you control.

Reference: [Python SMTP client documentation](https://docs.python.org/3/library/smtplib.html).

## AI provider

The `AIProvider` interface is defined in `backend/app/routers/intelligence.py`. The bundled implementation supports the OpenAI Responses API and an alternate chat-completions request mode. It is a configurable HTTP adapter, not a claim that every vendor using an OpenAI-like URL accepts every parameter.

```dotenv
AI_API_KEY=replace-in-private-environment
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4.1-mini
AI_API_MODE=responses
AI_INPUT_COST_PER_MILLION=0.40
AI_OUTPUT_COST_PER_MILLION=1.60
```

The model above is the source default. Choose a model your provider account actually permits. The two cost values are configurable estimates supplied by the operator; they are not a current pricing quotation. Set rates in USD if using the application's `estimated_cost_usd` label.

| Mode | Request | Relevant payload |
| --- | --- | --- |
| `responses` | `POST {AI_BASE_URL}/responses` | `model`, `instructions`, `input`, `max_output_tokens: 2000`, `store: false` |
| `chat_completions` | `POST {AI_BASE_URL}/chat/completions` | System/user/assistant messages, `max_completion_tokens: 2000`, `store: false` |

Use one of these exact values. Production requires an HTTPS AI endpoint. Credentials are sent in the server's Authorization header; provider error bodies are not returned verbatim to users. A timeout or provider error leaves business records unchanged and produces a readable HTTP 502 response. A missing key produces HTTP 503 and does not reserve usage.

### Authorized context and confirmation

`POST /api/v1/orgs/{org_id}/ai/chat` requires `ai.use`, writable subscription access and the AI plan entitlement. It receives the user's question and optional conversation history. Questions and individual history entries are limited to 6,000 characters, with at most 12 history messages.

The server adds selected fields from at most 60 recent records per permitted module, plus bounded overdue task/project lists and their actual counts. It checks the actor's module permissions before including a module; finance records require `finance.read`. Customer contact details and internal notes are not included in the normal business context. This is bounded context, so an answer is not an exhaustive database report.

The AI returns text and, when appropriate, a validated task draft. A draft is returned only to a user with `tasks.write`. It does not create a task automatically: the user reviews it and submits the normal authorized task-creation request. The assistant cannot send email, change payments or execute arbitrary backend actions.

### Usage, cost and privacy

`ai_monthly_limit` means **requests per organization per UTC calendar month**, not tokens. Pending reservations and successful requests count; failed requests do not consume the monthly allowance. A database row lock serializes quota reservations before the external request starts. Chat, document summaries and research share this allowance. Token counts, model, request purpose, status, duration and estimated cost are stored separately in `ai_usage`; prompts and responses are not stored there.

The API also applies per-user/IP rate limits: chat 20 requests/minute, document summaries 10/minute and research 10/minute. Rates and provider token budgets are separate from the monthly request allowance. `GET /ai/usage` shows quota information; users without `settings.read` see their own detailed usage rather than other members' usage.

`store: false` requests that a compatible provider not store the response for later API retrieval. It is not a promise of zero retention or zero processing by that provider. A configured provider receives the submitted question/history, selected authorized business context, document excerpt or retrieved news excerpts. Review its data processing terms and retention controls before sending business information. OpenAI describes its controls in [Your data](https://developers.openai.com/api/docs/guides/your-data); the request shape is documented in [Create a Response](https://developers.openai.com/api/reference/resources/responses/methods/create).

### Document summaries

`POST /ai/documents/{document_id}/summarize` requires both AI access and permission to read the document's associated customer/project/task/request/invoice/quotation. The current summarizer accepts UTF-8 text, CSV and text-based PDFs. Image uploads can be stored but are not OCR inputs.

For PDFs, a separate parser process limits extraction to 30 pages and the result to 45,000 characters, with CPU, memory and wall-time bounds. Text/CSV summaries are also truncated to 45,000 characters. Scanned PDFs need OCR before upload. The output is a summary, not a dedicated legal review, contract redlining, structured extraction or proposal-generation workflow. General drafting is possible through chat; these specialized document workflows are not separate implemented tools.

## News and source-backed research

```dotenv
NEWS_API_KEY=replace-in-private-environment
NEWS_API_URL=https://newsapi.org/v2/everything
```

`GET /api/v1/orgs/{org_id}/news?q=...&topic=...` uses the configured NewsAPI-compatible endpoint and its `X-Api-Key` header. A query takes precedence over a topic; the organization's industry is the fallback. The current adapter requests up to 24 English-language results ordered by publication date. It returns the provider's title, description, source name, publication time and source URL. It does not download or republish complete articles.

No key returns an explicit unavailable state. Provider failures return an error instead of invented articles. Saved articles are personal to the user and organization and are available through paginated `/saved-articles` endpoints. Live retrieval requires both `news.read` and the news entitlement on a writable workspace; existing saved records remain readable after access expires, subject to role permissions.

`POST /api/v1/orgs/{org_id}/ai/research` accepts `{ "query": "your research question" }`. It requires AI and news access and both provider configurations. The server retrieves real articles, supplies at most 12 headlines/excerpts to AI, and returns a research brief plus numbered source metadata and source links. The prompt asks for facts and inferences to be distinguished and supported claims to use source numbers. The source list comes from retrieval; model prose still needs human review. If retrieval returns no sources, the endpoint reports that fact and does not make an AI completion request.

This is research over retrieved news excerpts. It does not promise full-web coverage, full-article reading, competitor database access or independently verified conclusions. Industry configuration and an interactive query are implemented; persistent per-user topic subscriptions, scheduled news digests and automatic news alerts are not supplied.

Before using NewsAPI in staging or production, obtain a plan whose terms permit that environment and use. NewsAPI's Developer plan is described as development/testing-only; do not assume it permits an internal production or staging installation. Provider access does not transfer publishers' article copyrights. Review [Everything endpoint documentation](https://newsapi.org/docs/endpoints/everything), [pricing and environment restrictions](https://newsapi.org/pricing), and [terms](https://newsapi.org/terms).

## In-app updates and browser push

In-app notifications are stored per recipient with read/unread state. The authenticated WebSocket at `/api/v1/ws/notifications?org_id=...` sends a scoped count/latest-ID snapshot or heartbeat; the client refreshes its notification data. It checks the cookie session, allowed Origin and active organization membership repeatedly. The current design polls the database at a minimum five-second interval; it is not a Redis pub/sub stream. Connection/message bounds limit flood behavior, and Redis provides shared handshake rate limiting.

Browser push is optional and requires HTTPS (or a browser's permitted local-development context), a service worker, VAPID credentials and the user's browser permission. The UI must request permission as a deliberate user action. The bundled service worker is `frontend/public/sw.js`.

Generate a VAPID pair using the installed `py-vapid` console command in a protected directory, outside the source tree:

```bash
umask 077
mkdir -p /secure/path/mayaflow-push
cd /secure/path/mayaflow-push
/path/to/venv/bin/vapid --gen
/path/to/venv/bin/vapid --applicationServerKey
```

The command creates `private_key.pem` and `public_key.pem`. Copy the displayed application server key value, without its label, into `VAPID_PUBLIC_KEY`. Mount the private PEM into the worker's private filesystem and set `VAPID_PRIVATE_KEY` to its path **inside that runtime**:

```dotenv
VAPID_PRIVATE_KEY=/app/data/push/private_key.pem
VAPID_PUBLIC_KEY=replace-with-base64url-application-server-key
VAPID_SUBJECT=mailto:operations@your-company.example
```

The example path must contain your mounted file; setting the variable does not create it. Keep the same key pair across restarts. Rotating it generally requires browsers to subscribe again. The public key is intentionally returned to clients; the private key is not.

Push subscriptions are accepted only for the implemented HTTPS push-service host allowlist (FCM, Mozilla, Apple and Windows notification services) with validated P-256/auth key sizes. Unsupported push services are rejected explicitly. The worker rechecks the recipient's current account, membership and notification preferences before sending, and removes subscriptions when the provider permanently rejects them with 404/410. Actual delivery depends on browser/OS support and user permissions.

References: [MDN PushManager.subscribe](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe), [pywebpush](https://github.com/web-push-libs/pywebpush), and [py-vapid](https://github.com/web-push-libs/vapid).

## Private document storage

`UPLOAD_DIR` is a private directory shared by API instances that serve the same database. The supplied Compose configuration mounts one persistent application-data volume for the API and worker. Downloads always pass through an authorized API route; there is no public raw-file directory or S3 adapter in this release.

`MAX_UPLOAD_BYTES` defaults to 10 MiB per file. Supported uploads are PDF, UTF-8 TXT/CSV, PNG, JPEG and WebP, with extension/content checks and bounded image dimensions. Each plan's `storage_limit_mb` is enforced against all retained document bytes, including archived documents. The field uses MiB-sized units (`1024 × 1024` bytes) despite its legacy `_mb` name. Archive does not free storage or erase retained files. Configure retention and backups deliberately; [OPERATIONS.md](OPERATIONS.md) covers backup and recovery.

For more than one host, supply a consistent private shared filesystem or implement another authorized storage adapter before adding API replicas. Independent local directories on separate hosts are insufficient.
