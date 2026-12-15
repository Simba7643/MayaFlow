import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Bell,
  CircleHelp,
  CreditCard,
  ExternalLink,
  Globe2,
  LockKeyhole,
  Plug,
  Plus,
  Settings2,
  ShieldCheck,
  Sparkles,
  Upload,
  Zap,
} from "lucide-react";
import { api, listItems, patch, post } from "../lib/api";
import type { Collection, Organization, Plan, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { date, label, money, number, text } from "../lib/format";
import { planPrice } from "../lib/billing";
import {
  Badge,
  Button,
  Confirm,
  Empty,
  ErrorState,
  FeatureCheck,
  Loading,
  PageHeader,
  useToast,
} from "../components/UI";
import { EntityForm } from "../components/EntityForm";
import { DataTable } from "../components/DataTable";
export type IntegrationMap = Record<
  string,
  {
    configured: boolean;
    reason?: string;
    provider?: string;
    model?: string;
    public_key?: string;
  }
>;
export function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") || "organization";
  const auth = useAuth();
  const tabs = [
    ["organization", "Organization", Settings2],
    ["billing", "Plans & billing", CreditCard],
    ["integrations", "Integrations", Plug],
    ["automations", "Automations", Zap],
    ["preferences", "Notifications", Bell],
    ["account", "My account", LockKeyhole],
  ] as const;
  return (
    <>
      <PageHeader
        eyebrow="YOUR WORKSPACE, YOUR WAY"
        title="Settings"
        description="A few thoughtful details make everything work better."
      />
      <div className="settings-layout">
        <nav className="settings-tabs" aria-label="Settings sections">
          {tabs
            .filter(([key]) =>
              key === "billing"
                ? auth.can("billing.read")
                : key === "automations"
                  ? auth.can("settings.read")
                  : true,
            )
            .map(([key, name, Icon]) => (
              <button
                key={key}
                className={tab === key ? "active" : ""}
                onClick={() => setParams({ tab: key })}
              >
                <Icon size={17} />
                {name}
              </button>
            ))}
        </nav>
        <div className="settings-content">
          {tab === "organization" ? (
            <OrganizationSettings />
          ) : tab === "billing" ? (
            <BillingSettings />
          ) : tab === "integrations" ? (
            <IntegrationsPanel />
          ) : tab === "automations" ? (
            <AutomationsPanel />
          ) : tab === "preferences" ? (
            <NotificationPreferences />
          ) : (
            <AccountSettings />
          )}
        </div>
      </div>
    </>
  );
}
function OrganizationSettings() {
  const auth = useAuth(),
    client = useQueryClient(),
    toast = useToast();
  const query = useQuery({
    queryKey: ["org", auth.orgId],
    queryFn: () => api<Organization>(`/orgs/${auth.orgId}`),
  });
  const [editing, setEditing] = useState(false),
    [uploading, setUploading] = useState(false);
  const org = query.data;
  if (query.isPending) return <Loading />;
  if (query.error) return <ErrorState error={query.error} />;
  return (
    <>
      {org && (
        <section className="panel settings-panel">
          <div className="panel-heading">
            <div>
              <h2>Organization details</h2>
              <p>A shared home for the way your business works.</p>
            </div>
            {auth.can("settings.write") && (
              <Button variant="secondary" onClick={() => setEditing(true)}>
                Edit details
              </Button>
            )}
          </div>
          <dl className="details-grid">
            <div>
              <dt>Organization name</dt>
              <dd>{org.name}</dd>
            </div>
            <div>
              <dt>Industry</dt>
              <dd>{org.industry}</dd>
            </div>
            <div>
              <dt>Country</dt>
              <dd>{org.country}</dd>
            </div>
            <div>
              <dt>Reporting currency</dt>
              <dd>{org.currency}</dd>
            </div>
            <div>
              <dt>Timezone</dt>
              <dd>{org.timezone}</dd>
            </div>
            <div>
              <dt>Interface language</dt>
              <dd>English</dd>
            </div>
            <div className="wide">
              <dt>Departments</dt>
              <dd>
                {Array.isArray(org.settings_json?.departments)
                  ? org.settings_json.departments.join(", ")
                  : "No departments added"}
              </dd>
            </div>
            <div className="wide">
              <dt>Business address</dt>
              <dd>
                {text(org.settings_json?.business_address, "Not provided")}
              </dd>
            </div>
            <div>
              <dt>Business tax identifier</dt>
              <dd>{text(org.settings_json?.tax_id, "Not provided")}</dd>
            </div>
            <div>
              <dt>Website</dt>
              <dd>{text(org.settings_json?.website, "Not provided")}</dd>
            </div>
          </dl>
          <div className="settings-note">
            <Globe2 size={18} />
            <span>
              English is available now. The localization structure is prepared
              for additional languages, including Amharic, after translation
              review.
            </span>
          </div>
          {auth.can("settings.write") && (
            <div className="settings-actions">
              <label
                className={`button button-secondary ${uploading ? "disabled" : ""}`}
              >
                <Upload size={16} />
                {uploading ? "Uploading…" : "Upload company logo"}
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  disabled={uploading}
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    setUploading(true);
                    try {
                      const body = new FormData();
                      body.append("file", file);
                      const doc = await api<RecordRow>(
                        `/orgs/${auth.orgId}/documents`,
                        { method: "POST", body },
                      );
                      await patch(`/orgs/${auth.orgId}`, {
                        logo_document_id: doc.id,
                      });
                      await query.refetch();
                      toast("Organization logo uploaded.");
                    } catch (e) {
                      toast((e as Error).message, "error");
                    } finally {
                      setUploading(false);
                    }
                  }}
                />
              </label>
              <Link to="/workspace/new" className="button button-ghost">
                <Plus size={16} />
                Create another workspace
              </Link>
            </div>
          )}
        </section>
      )}
      {editing && org && (
        <OrganizationEditor
          org={org}
          onClose={() => setEditing(false)}
          onSave={async (body) => {
            await patch(`/orgs/${auth.orgId}`, body);
            await query.refetch();
            await auth.refresh();
            client.invalidateQueries({ queryKey: ["dashboard", auth.orgId] });
            toast("Organization updated.");
          }}
        />
      )}
    </>
  );
}
function OrganizationEditor({
  org,
  onClose,
  onSave,
}: {
  org: Organization;
  onClose: () => void;
  onSave: (body: Record<string, unknown>) => Promise<void>;
}) {
  return (
    <EntityForm
      title="Organization settings"
      initial={{
        ...org,
        departments: Array.isArray(org.settings_json?.departments)
          ? org.settings_json.departments.join(", ")
          : "",
        business_address: org.settings_json?.business_address || "",
        tax_id: org.settings_json?.tax_id || "",
        website: org.settings_json?.website || "",
        industry_topics: Array.isArray(org.settings_json?.industry_topics)
          ? org.settings_json.industry_topics.join(", ")
          : "",
        accept_agent_applications:
          !!org.settings_json?.accept_agent_applications,
      }}
      fields={[
        { key: "name", label: "Organization name", required: true },
        { key: "industry", label: "Industry" },
        {
          key: "country",
          label: "Country code",
          help: "Two-letter country code, such as ET, US, or CO.",
          required: true,
        },
        {
          key: "currency",
          label: "Reporting currency",
          help: "Three-letter code, such as ETB, USD, EUR, or GBP.",
          required: true,
        },
        {
          key: "timezone",
          label: "Timezone",
          help: "IANA timezone, such as Africa/Addis_Ababa or America/Bogota.",
          required: true,
          wide: true,
        },
        {
          key: "accept_agent_applications",
          label: "Accept applications from independent agents",
          type: "checkbox",
          wide: true,
        },
        {
          key: "departments",
          label: "Departments",
          help: "Separate department names with commas.",
          wide: true,
        },
        {
          key: "business_address",
          label: "Business address",
          type: "textarea",
          wide: true,
        },
        { key: "tax_id", label: "Tax identifier" },
        { key: "website", label: "Website" },
        {
          key: "industry_topics",
          label: "News and intelligence topics",
          help: "Separate topics with commas.",
          wide: true,
        },
      ]}
      onClose={onClose}
      onSave={async (data) => {
        const {
          departments,
          business_address,
          tax_id,
          website,
          industry_topics,
          accept_agent_applications,
          ...fields
        } = data;
        await onSave({
          ...fields,
          country: text(fields.country).toUpperCase(),
          currency: text(fields.currency).toUpperCase(),
          settings_json: {
            ...org.settings_json,
            accept_agent_applications,
            departments: text(departments, "")
              .split(",")
              .map((v) => v.trim())
              .filter(Boolean),
            business_address,
            tax_id,
            website,
            industry_topics: text(industry_topics, "")
              .split(",")
              .map((v) => v.trim())
              .filter(Boolean),
          },
        });
      }}
    />
  );
}
interface BillingData {
  organization: Organization;
  subscription: RecordRow | null;
  plans: Plan[];
  providers: IntegrationMap;
  transactions?: RecordRow[];
  read_only: boolean;
}
export function BillingSettings() {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const [annual, setAnnual] = useState(false),
    [provider, setProvider] = useState("stripe"),
    [busy, setBusy] = useState("");
  const query = useQuery({
    queryKey: ["billing", auth.orgId],
    queryFn: () => api<BillingData>(`/orgs/${auth.orgId}/billing`),
  });
  const data = query.data;
  async function checkout(plan: Plan) {
    setBusy(plan.slug);
    try {
      const result = await post<{ url: string }>(
        `/orgs/${auth.orgId}/billing/checkout`,
        {
          plan_slug: plan.slug,
          interval: annual ? "annual" : "monthly",
          provider,
        },
      );
      const u = new URL(result.url);
      if (u.protocol !== "https:" && u.hostname !== "localhost")
        throw new Error("The billing provider returned an invalid URL.");
      window.location.assign(result.url);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      await client.invalidateQueries({
        queryKey: ["pending-checkouts", auth.orgId],
      });
      setBusy("");
    }
  }
  return (
    <>
      {query.isPending ? (
        <Loading />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : (
        data && (
          <>
            <section className="panel settings-panel">
              <div className="panel-heading">
                <div>
                  <h2>Your subscription</h2>
                  <p>
                    Current plan:{" "}
                    <strong>{label(data.organization.plan_slug)}</strong>
                  </p>
                </div>
                <Badge>{data.organization.subscription_status}</Badge>
              </div>
              <div className="billing-summary">
                <div>
                  <span>
                    {data.organization.subscription_status === "trialing"
                      ? "Trial ends"
                      : "Current period ends"}
                  </span>
                  <strong>
                    {date(
                      data.organization.subscription_status === "trialing"
                        ? data.organization.trial_ends_at
                        : data.subscription?.current_period_end ||
                            data.organization.subscription_ends_at,
                    )}
                  </strong>
                </div>
                <div>
                  <span>Workspace access</span>
                  <strong>
                    {data.read_only ? "Read-only · data preserved" : "Active"}
                  </strong>
                </div>
              </div>
              {data.subscription?.provider === "stripe" && (
                <Button
                  variant="secondary"
                  disabled={
                    !data.providers.stripe?.configured ||
                    !auth.can("billing.write")
                  }
                  busy={busy === "portal"}
                  onClick={async () => {
                    setBusy("portal");
                    try {
                      const result = await post<{ url: string }>(
                        `/orgs/${auth.orgId}/billing/portal`,
                        {},
                      );
                      window.location.assign(result.url);
                    } catch (e) {
                      toast((e as Error).message, "error");
                    } finally {
                      setBusy("");
                    }
                  }}
                >
                  Manage subscription & cancellation
                  <ExternalLink size={15} />
                </Button>
              )}
            </section>
            <PendingCheckouts />
            <div className="billing-plan-controls">
              <div className="billing-toggle">
                <button
                  className={!annual ? "selected" : ""}
                  onClick={() => setAnnual(false)}
                >
                  Monthly
                </button>
                <button
                  className={annual ? "selected" : ""}
                  onClick={() => setAnnual(true)}
                >
                  Annual
                </button>
              </div>
              <label>
                Payment provider
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                >
                  {Object.keys(data.providers).map((p) => (
                    <option value={p} key={p}>
                      {label(p)}
                      {!data.providers[p].configured ? " · not connected" : ""}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {!data.providers[provider]?.configured && (
              <div className="notice warning">
                <CreditCard size={20} />
                <span>
                  {data.providers[provider]?.reason ||
                    "This payment provider is not configured. Your deployment administrator must connect an eligible merchant account before checkout is available."}
                </span>
              </div>
            )}
            <div className="billing-plans">
              {data.plans.map((plan) => (
                <section
                  className={`panel billing-plan ${plan.slug === data.organization.plan_slug ? "current-plan" : ""}`}
                  key={plan.id}
                >
                  <div>
                    <h3>{plan.name}</h3>
                    {plan.slug === data.organization.plan_slug && (
                      <Badge tone="success">Current plan</Badge>
                    )}
                  </div>
                  <strong>
                    {planPrice(plan, annual) === null
                      ? "Custom"
                      : money(
                          annual
                            ? number(plan.annual_price) / 12
                            : plan.monthly_price,
                          plan.currency,
                        )}
                    {planPrice(plan, annual) !== null && <small>/ month</small>}
                  </strong>
                  <p>
                    {plan.employee_limit
                      ? `Up to ${plan.employee_limit} employees`
                      : "Custom capacity"}
                  </p>
                  {Array.isArray(plan.features) &&
                    plan.features
                      .slice(0, 5)
                      .map((f) => <FeatureCheck key={f}>{f}</FeatureCheck>)}
                  {planPrice(plan, annual) === null ? (
                    <Link to="/contact" className="button button-secondary">
                      Contact us
                      <ArrowRight size={15} />
                    </Link>
                  ) : (
                    <Button
                      busy={busy === plan.slug}
                      variant={
                        plan.slug === data.organization.plan_slug
                          ? "secondary"
                          : "primary"
                      }
                      disabled={
                        !auth.can("billing.write") ||
                        !data.providers[provider]?.configured ||
                        number(planPrice(plan, annual)) <= 0
                      }
                      onClick={() => checkout(plan)}
                    >
                      Choose {plan.name}
                      <ArrowRight size={15} />
                    </Button>
                  )}
                  <small>
                    {planPrice(plan, annual) === null
                      ? "Speak with the operator"
                      : number(planPrice(plan, annual)) <= 0
                        ? "Checkout price requires configuration"
                        : annual
                          ? `${money(plan.annual_price, plan.currency)} billed annually`
                          : "Billed monthly"}
                  </small>
                </section>
              ))}
            </div>
            <p className="field-help">
              Checkout opens the selected provider. Access changes only after
              the backend verifies a payment event. Chapa purchases provide
              prepaid access for the selected period; recurring mandates are not
              implied.
            </p>
            <section className="panel">
              <div className="panel-heading">
                <h2>Subscription transaction history</h2>
              </div>
              <DataTable
                rows={data.transactions || []}
                columns={[
                  {
                    key: "created_at",
                    label: "Date",
                    render: (r) => date(r.created_at),
                  },
                  { key: "provider", label: "Provider" },
                  {
                    key: "amount",
                    label: "Amount",
                    render: (r) => money(r.amount, text(r.currency)),
                  },
                  {
                    key: "status",
                    label: "Status",
                    render: (r) => <Badge>{text(r.status)}</Badge>,
                  },
                  { key: "provider_reference", label: "Reference" },
                ]}
                actions={(r) =>
                  r.receipt_url ? (
                    <a
                      className="icon-button"
                      href={text(r.receipt_url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label="View provider receipt"
                    >
                      <ExternalLink size={16} />
                    </a>
                  ) : null
                }
              />
            </section>
          </>
        )
      )}
    </>
  );
}
export function IntegrationsPanel() {
  const { orgId } = useAuth();
  const query = useQuery({
    queryKey: ["integrations", orgId],
    queryFn: () => api<IntegrationMap>(`/orgs/${orgId}/integrations`),
  });
  const names: Record<string, string> = {
    ai: "Maya AI provider",
    news: "Business news & research",
    email: "Email delivery",
    stripe: "Stripe payments",
    chapa: "Chapa payments",
    telebirr: "Telebirr payments",
    push: "Browser push notifications",
    storage: "Document storage",
  };
  return (
    <>
      <div className="section-subheader">
        <div>
          <h2>A connected ecosystem.</h2>
          <p>
            Service availability for this deployment. Credentials are managed
            securely by your deployment administrator.
          </p>
        </div>
      </div>
      {query.isPending ? (
        <Loading />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : (
        <div className="integrations-grid">
          {Object.entries(query.data || {}).map(([key, provider]) => (
            <section className="panel integration-card" key={key}>
              <div className="integration-card-head">
                <span className="feature-icon">
                  {key === "ai" ? (
                    <Sparkles size={24} />
                  ) : ["stripe", "chapa", "telebirr"].includes(key) ? (
                    <CreditCard size={24} />
                  ) : (
                    <Plug size={24} />
                  )}
                </span>
                <Badge tone={provider.configured ? "success" : "neutral"}>
                  {provider.configured ? "Connected" : "Not configured"}
                </Badge>
              </div>
              <h3>{names[key] || label(key)}</h3>
              <p>
                {provider.reason ||
                  (provider.configured
                    ? "This service is available to authorized users."
                    : "Contact your deployment administrator to enable this integration.")}
              </p>
              {provider.provider && (
                <small>
                  Provider: {provider.provider}
                  {provider.model ? ` · ${provider.model}` : ""}
                </small>
              )}
            </section>
          ))}
        </div>
      )}
      <div className="settings-note">
        <ShieldCheck size={19} />
        <span>
          API keys and service credentials are never exposed to the browser.
          Missing integrations do not prevent you from using the rest of your
          workspace.
        </span>
      </div>
    </>
  );
}
export function AutomationsPanel() {
  const auth = useAuth(),
    toast = useToast();
  const [adding, setAdding] = useState(false);
  const query = useQuery({
    queryKey: ["automations", auth.orgId],
    queryFn: () =>
      api<Collection<RecordRow>>(`/orgs/${auth.orgId}/automations`),
  });
  return (
    <>
      <div className="section-subheader">
        <div>
          <h2>Let the right reminders happen.</h2>
          <p>
            Help your team stay on top of deadlines with controlled, repeatable
            rules.
          </p>
        </div>
        {auth.can("settings.write") && (
          <Button onClick={() => setAdding(true)}>
            <Plus size={16} />
            Create rule
          </Button>
        )}
      </div>
      {query.isPending ? (
        <Loading />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : listItems(query.data).length ? (
        <div className="automation-list">
          {listItems(query.data).map((rule) => (
            <section className="panel automation-row" key={rule.id}>
              <span className="feature-icon">
                <Zap size={23} />
              </span>
              <div>
                <h3>{text(rule.name)}</h3>
                <p>
                  When a task is{" "}
                  {rule.trigger === "task_due" ? "due soon" : "overdue"}, notify
                  its assignee.
                </p>
              </div>
              <label className="switch">
                <input
                  aria-label={`Enable ${text(rule.name)}`}
                  type="checkbox"
                  checked={!!rule.is_enabled}
                  disabled={!auth.can("settings.write")}
                  onChange={async (e) => {
                    try {
                      await patch(
                        `/orgs/${auth.orgId}/automations/${rule.id}`,
                        { is_enabled: e.target.checked },
                      );
                      await query.refetch();
                      toast("Automation updated.");
                    } catch (e) {
                      toast((e as Error).message, "error");
                    }
                  }}
                />
                <span />
              </label>
            </section>
          ))}
        </div>
      ) : (
        <div className="panel">
          <Empty
            title="A little less manual follow-up"
            description="Create a task reminder rule for assigned employees."
            icon={<Zap size={28} />}
            action={
              auth.can("settings.write") && (
                <Button onClick={() => setAdding(true)}>
                  Create your first rule
                </Button>
              )
            }
          />
        </div>
      )}
      {adding && (
        <EntityForm
          title="Create a reminder rule"
          fields={[
            { key: "name", label: "Rule name", required: true, wide: true },
            {
              key: "trigger",
              label: "When this happens",
              type: "select",
              options: ["task_due", "task_overdue"],
              default: "task_due",
            },
            {
              key: "is_enabled",
              label: "Enable this rule",
              type: "checkbox",
              default: true,
            },
          ]}
          onClose={() => setAdding(false)}
          onSave={async (body) => {
            await post(`/orgs/${auth.orgId}/automations`, {
              ...body,
              action: "notify_assignee",
              configuration: {},
            });
            await query.refetch();
            toast("Reminder rule created.");
          }}
        />
      )}
    </>
  );
}
export function NotificationPreferences() {
  const { orgId } = useAuth(),
    toast = useToast();
  const query = useQuery({
    queryKey: ["notification-preferences", orgId],
    queryFn: () =>
      api<{
        email_enabled: boolean;
        browser_enabled: boolean;
        categories: Record<string, boolean>;
      }>(`/orgs/${orgId}/notifications/preferences`),
  });
  const push = useQuery({
    queryKey: ["push-config", orgId],
    queryFn: () =>
      api<{ configured: boolean; public_key: string }>(
        `/orgs/${orgId}/notifications/push-config`,
      ),
  });
  const [busy, setBusy] = useState(false);
  async function update(values: Record<string, unknown>) {
    setBusy(true);
    try {
      await patch(`/orgs/${orgId}/notifications/preferences`, {
        email_enabled: query.data?.email_enabled ?? true,
        browser_enabled: query.data?.browser_enabled ?? false,
        categories: query.data?.categories || {},
        ...values,
      });
      await query.refetch();
      toast("Notification preferences updated.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }
  async function enablePush() {
    setBusy(true);
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window))
        throw new Error("This browser does not support push notifications.");
      if ((await Notification.requestPermission()) !== "granted")
        throw new Error("Allow browser notifications to enable this feature.");
      const registration = await navigator.serviceWorker.register("/sw.js");
      await navigator.serviceWorker.ready;
      const raw = atob(
        push.data!.public_key.replaceAll("-", "+").replaceAll("_", "/"),
      );
      const key = Uint8Array.from(raw, (c) => c.charCodeAt(0));
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: key,
      });
      const json = subscription.toJSON();
      await post(`/orgs/${orgId}/notifications/push-subscriptions`, {
        endpoint: json.endpoint,
        keys: json.keys,
      });
      await update({ browser_enabled: true });
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel settings-panel">
      <div className="panel-heading">
        <div>
          <h2>Updates that work for you.</h2>
          <p>Choose how you hear about the work that matters.</p>
        </div>
        <Bell className="teal" size={23} />
      </div>
      {query.isPending ? (
        <Loading rows={2} />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : (
        <>
          <div className="preference-row">
            <div>
              <h3>Email notifications</h3>
              <p>
                Assignments, invitations, reminders, and important account
                updates.
              </p>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                aria-label="Email notifications"
                checked={query.data?.email_enabled ?? true}
                disabled={busy}
                onChange={(e) => update({ email_enabled: e.target.checked })}
              />
              <span />
            </label>
          </div>
          <div className="preference-row">
            <div>
              <h3>Browser notifications</h3>
              <p>
                {push.data?.configured
                  ? "Receive an update when you are away from the workspace."
                  : "Browser push is not configured for this deployment."}
              </p>
            </div>
            {query.data?.browser_enabled ? (
              <Button
                variant="secondary"
                busy={busy}
                onClick={() => update({ browser_enabled: false })}
              >
                Disable
              </Button>
            ) : (
              <Button
                variant="secondary"
                disabled={!push.data?.configured}
                busy={busy}
                onClick={enablePush}
              >
                Enable in this browser
              </Button>
            )}
          </div>
          <div className="preference-row">
            <div>
              <h3>In-app notifications</h3>
              <p>Your notification history remains available in MayaFlow.</p>
            </div>
            <Badge tone="success">Always available</Badge>
          </div>
        </>
      )}
    </section>
  );
}
function AccountSettings() {
  const auth = useAuth();
  return (
    <section className="panel settings-panel">
      <div className="panel-heading">
        <div>
          <h2>Your account</h2>
          <p>The person behind your work.</p>
        </div>
        <Badge tone={auth.data?.user.email_verified ? "success" : "warning"}>
          {auth.data?.user.email_verified
            ? "Email verified"
            : "Verification pending"}
        </Badge>
      </div>
      <dl className="details-grid">
        <div>
          <dt>Name</dt>
          <dd>{auth.data?.user.name}</dd>
        </div>
        <div>
          <dt>Email address</dt>
          <dd>{auth.data?.user.email}</dd>
        </div>
      </dl>
      <div className="settings-actions">
        <Link className="button button-secondary" to="/forgot-password">
          <LockKeyhole size={16} />
          Reset password
        </Link>
        {!auth.data?.user.email_verified && (
          <Link className="button button-primary" to="/verify-email">
            Verify email
            <ArrowRight size={16} />
          </Link>
        )}
      </div>
      <div className="settings-note">
        <CircleHelp size={18} />
        <span>
          To request an account export or account closure,{" "}
          <Link to="/contact">contact your deployment operator</Link>.
        </span>
      </div>
    </section>
  );
}

export function PendingCheckouts() {
  const auth = useAuth(),
    toast = useToast();
  const [cancel, setCancel] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false),
    [retrying, setRetrying] = useState("");
  const query = useQuery({
    queryKey: ["pending-checkouts", auth.orgId],
    queryFn: () =>
      api<Collection<RecordRow>>(`/orgs/${auth.orgId}/billing/checkouts`),
  });
  const pending = listItems(query.data).filter((c) =>
    ["initializing", "pending"].includes(text(c.status)),
  );
  if (query.error)
    return <ErrorState error={query.error} retry={() => query.refetch()} />;
  if (!pending.length) return null;
  return (
    <section className="panel settings-panel">
      <div className="panel-heading">
        <div>
          <h2>Pending checkout</h2>
          <p>
            Continue or reconcile your existing payment attempt before choosing
            a different purchase.
          </p>
        </div>
      </div>
      {pending.map((c) => (
        <div className="pending-checkout" key={c.id}>
          <div>
            <strong>
              {label(c.plan_slug)} · {label(c.interval)}
            </strong>
            <p>
              {money(c.amount, text(c.currency))} · {label(c.provider)}
            </p>
            {c.status === "initializing" && (
              <p className="field-help">
                The provider response is uncertain. Retry the same selection to
                recover its existing payment reference.
              </p>
            )}
            {c.provider === "chapa" && (
              <p className="field-help">
                This Chapa checkout cannot be cancelled here. Complete it, wait
                for its expiry, or contact payment support.
              </p>
            )}
            {!!c.expires_at && (
              <small className="muted">Expires {date(c.expires_at)}</small>
            )}
          </div>
          {typeof c.checkout_url === "string" && !!c.checkout_url && (
            <a className="button button-secondary" href={text(c.checkout_url)}>
              Continue checkout
              <ExternalLink size={14} />
            </a>
          )}
          {auth.can("billing.write") &&
            (!c.checkout_url || c.status === "initializing") && (
              <Button
                variant="secondary"
                busy={retrying === c.id}
                onClick={async () => {
                  setRetrying(c.id);
                  try {
                    const result = await post<{ url: string }>(
                      `/orgs/${auth.orgId}/billing/checkout`,
                      {
                        plan_slug: c.plan_slug,
                        interval: c.interval,
                        provider: c.provider,
                      },
                    );
                    const url = new URL(result.url);
                    if (
                      url.protocol !== "https:" &&
                      url.hostname !== "localhost"
                    )
                      throw new Error(
                        "The billing provider returned an invalid URL.",
                      );
                    window.location.assign(result.url);
                  } catch (error) {
                    toast((error as Error).message, "error");
                  } finally {
                    await query.refetch();
                    setRetrying("");
                  }
                }}
              >
                Retry same selection
              </Button>
            )}
          {auth.can("billing.write") &&
            c.provider === "stripe" &&
            !!c.provider_id && (
              <Button variant="ghost" onClick={() => setCancel(c)}>
                Cancel checkout
              </Button>
            )}
        </div>
      ))}
      {cancel && (
        <Confirm
          title="Cancel this pending checkout?"
          description="The open checkout will be closed. This does not cancel an active paid subscription."
          onClose={() => setCancel(null)}
          busy={busy}
          onConfirm={async () => {
            setBusy(true);
            try {
              await post(
                `/orgs/${auth.orgId}/billing/checkouts/${cancel.id}/cancel`,
                {},
              );
              await query.refetch();
              setCancel(null);
              toast("Pending checkout cancelled.");
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        />
      )}
    </section>
  );
}
