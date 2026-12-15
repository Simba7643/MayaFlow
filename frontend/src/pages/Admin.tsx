import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  Building2,
  CreditCard,
  FileClock,
  FileText,
  Headphones,
  LayoutDashboard,
  LogOut,
  Menu,
  Pencil,
  Plus,
  Receipt,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { api, listItems, patch, post, queryString, remove } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import type { Field } from "../lib/resources";
import { useAuth } from "../contexts/AuthContext";
import { date, initials, label, money, text, today } from "../lib/format";
import {
  Badge,
  Brand,
  Button,
  Confirm,
  ErrorState,
  Loading,
  Modal,
  PageHeader,
  Pagination,
  SearchInput,
  useToast,
} from "../components/UI";
import { DataTable } from "../components/DataTable";
import { EntityForm } from "../components/EntityForm";
import { DateRange, RevenueChart } from "./Overview";
const tabs = [
  ["dashboard", "Overview", LayoutDashboard],
  ["organizations", "Organizations", Building2],
  ["users", "User directory", Users],
  ["subscriptions", "Subscriptions", CreditCard],
  ["transactions", "Transactions", Receipt],
  ["plans", "Subscription plans", FileText],
  ["content", "Platform content", FileText],
  ["support", "Support requests", Headphones],
  ["audit-logs", "Audit logs", FileClock],
] as const;
export function AdminPage() {
  const auth = useAuth(),
    navigate = useNavigate(),
    toast = useToast(),
    [params, setParams] = useSearchParams();
  const tab = tabs.some(([key]) => key === params.get("tab"))
    ? params.get("tab")!
    : "dashboard";
  const [mobile, setMobile] = useState(false);
  return (
    <div className={`admin-shell ${mobile ? "admin-mobile-open" : ""}`}>
      <aside className="admin-sidebar">
        <div className="sidebar-brand">
          <Brand light />
          <button
            className="icon-button sidebar-close"
            onClick={() => setMobile(false)}
            aria-label="Close administration navigation"
          >
            <X size={19} />
          </button>
        </div>
        <div className="admin-label">
          <ShieldCheck size={15} />
          PLATFORM ADMINISTRATION
        </div>
        <nav aria-label="Platform administration">
          {tabs.map(([key, title, Icon]) => (
            <button
              key={key}
              className={tab === key ? "active" : ""}
              onClick={() => {
                setParams({ tab: key });
                setMobile(false);
              }}
            >
              <Icon size={18} />
              {title}
            </button>
          ))}
        </nav>
        <div className="admin-access-note">
          <ShieldCheck size={23} />
          <p>
            Platform oversight. Permission-controlled access. Sensitive actions
            are audited.
          </p>
        </div>
        <Link to="/workspace" className="admin-back">
          <ArrowLeft size={16} />
          Back to workspace
        </Link>
        <div className="sidebar-user">
          <span className="avatar">
            {initials(auth.data?.user.name || "Admin")}
          </span>
          <div>
            <strong>{auth.data?.user.name}</strong>
            <small>Platform administrator</small>
          </div>
          <button
            className="icon-button"
            aria-label="Log out"
            onClick={async () => {
              try {
                await auth.logout();
                navigate("/login");
              } catch (e) {
                toast((e as Error).message, "error");
              }
            }}
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      {mobile && (
        <div className="sidebar-scrim" onClick={() => setMobile(false)} />
      )}
      <div className="admin-main">
        <header className="admin-topbar">
          <div>
            <button
              className="icon-button mobile-toggle"
              aria-label="Open administration menu"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <ShieldCheck size={17} />
            <span>MayaFlow administration</span>
          </div>
          <Badge tone="neutral">Restricted access</Badge>
        </header>
        <main className="admin-content">
          {tab === "dashboard" ? (
            <AdminDashboard />
          ) : tab === "plans" ? (
            <AdminPlans />
          ) : tab === "content" ? (
            <AdminContent />
          ) : (
            <AdminRecords kind={tab} key={tab} />
          )}
        </main>
      </div>
    </div>
  );
}
interface AdminMetrics {
  metrics: Record<string, number | string>;
  revenue_trend: { month: string; revenue: string; currency: string }[];
  registrations: { date: string; count: number }[];
  recent_organizations: RecordRow[];
  definitions: Record<string, string>;
  mrr_by_currency: Record<string, string>;
  arr_by_currency: Record<string, string>;
}
function AdminDashboard() {
  const [from, setFrom] = useState(
      new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10),
    ),
    [to, setTo] = useState(today());
  const query = useQuery({
    queryKey: ["admin-dashboard", from, to],
    queryFn: () =>
      api<AdminMetrics>(`/admin/dashboard${queryString({ from, to })}`),
  });
  const data = query.data;
  return (
    <>
      <PageHeader
        eyebrow="PLATFORM HEALTH"
        title="The bigger picture."
        description="Growth, subscriptions, and account activity across MayaFlow."
        actions={
          <DateRange from={from} to={to} onFrom={setFrom} onTo={setTo} />
        }
      />
      {query.isPending ? (
        <Loading rows={8} />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : (
        data && (
          <>
            <div className="kpi-grid">
              {[
                ["users", "Registered users"],
                ["organizations", "Organizations"],
                ["active_subscriptions", "Active subscriptions"],
                ["trial_accounts", "Trial accounts"],
                ["mrr", "Monthly recurring equivalent"],
                ["arr", "Annual recurring equivalent"],
                ["failed_payments", "Payment attention needed"],
                ["active_users", "Active users in period"],
              ].map(([key, title]) => (
                <div className="kpi-card" key={key}>
                  <div>
                    <span>{title}</span>
                    <ArrowUpRight size={16} />
                  </div>
                  <strong>
                    {["mrr", "arr"].includes(key)
                      ? money(data.metrics[key], "USD")
                      : (data.metrics[key] ?? 0)}
                  </strong>
                  <footer>
                    {["mrr", "arr"].includes(key)
                      ? "USD · currencies tracked separately"
                      : key === "active_users"
                        ? "Accounts with a login in this period"
                        : "From platform records"}
                  </footer>
                </div>
              ))}
            </div>
            <div className="dashboard-main-grid">
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>Subscription revenue</h2>
                    <p>Platform subscription receipts in USD.</p>
                  </div>
                </div>
                <RevenueChart
                  data={data.revenue_trend.filter((r) => r.currency === "USD")}
                  currency="USD"
                />
              </section>
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>Account registrations</h2>
                    <p>New accounts in the selected period.</p>
                  </div>
                </div>
                <div className="chart-container">
                  <ResponsiveContainer width="100%" height={260}>
                    <AreaChart
                      data={data.registrations}
                      margin={{ top: 20, left: 0, right: 15, bottom: 0 }}
                    >
                      <CartesianGrid
                        vertical={false}
                        stroke="var(--line)"
                        strokeDasharray="3 4"
                      />
                      <XAxis
                        dataKey="date"
                        tick={{ fontSize: 10 }}
                        axisLine={false}
                        tickLine={false}
                        tickFormatter={(v) => date(v).split(",")[0]}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 10 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="count"
                        stroke="#35a8e8"
                        fill="#35a8e822"
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Recent organizations</h2>
                  <p>
                    Account-level metadata, without private business records.
                  </p>
                </div>
                <Link to="/admin?tab=organizations" className="text-link">
                  View organizations
                  <ArrowRight size={15} />
                </Link>
              </div>
              <DataTable
                rows={data.recent_organizations}
                columns={[
                  { key: "name", label: "Organization" },
                  { key: "industry", label: "Industry" },
                  {
                    key: "plan_slug",
                    label: "Plan",
                    render: (r) => label(r.plan_slug),
                  },
                  {
                    key: "subscription_status",
                    label: "Subscription",
                    render: (r) => <Badge>{text(r.subscription_status)}</Badge>,
                  },
                  {
                    key: "created_at",
                    label: "Registered",
                    render: (r) => date(r.created_at),
                  },
                ]}
              />
            </section>
            <div className="admin-definitions">
              <h3>How these metrics are defined</h3>
              {Object.entries(data.definitions).map(([k, v]) => (
                <p key={k}>
                  <strong>{label(k)}:</strong> {v}
                </p>
              ))}
            </div>
          </>
        )
      )}
    </>
  );
}
const columns: Record<string, string[]> = {
  organizations: [
    "name",
    "industry",
    "plan_slug",
    "subscription_status",
    "is_active",
    "created_at",
  ],
  users: [
    "name",
    "email",
    "account_type",
    "email_verified",
    "is_active",
    "last_login_at",
  ],
  subscriptions: [
    "organization_name",
    "plan_slug",
    "status",
    "provider",
    "current_period_end",
  ],
  transactions: [
    "organization_name",
    "provider",
    "amount",
    "currency",
    "refunded_amount",
    "status",
    "created_at",
  ],
  support: ["name", "email", "company", "message", "created_at"],
  "audit-logs": ["action", "entity_type", "actor_id", "created_at"],
};
function AdminRecords({ kind }: { kind: string }) {
  const toast = useToast();
  const [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [page, setPage] = useState(1),
    [selected, setSelected] = useState<RecordRow | null>(null),
    [change, setChange] = useState<RecordRow | null>(null),
    [extension, setExtension] = useState<RecordRow | null>(null);
  const query = useQuery({
    queryKey: ["admin", kind, q, status, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/admin/${kind}${queryString({ q, status, page, page_size: 25 })}`,
      ),
  });
  return (
    <>
      <PageHeader
        eyebrow="PLATFORM OPERATIONS"
        title={tabs.find(([k]) => k === kind)?.[1] || label(kind)}
        description={
          kind === "audit-logs"
            ? "An auditable history of sensitive platform and billing actions."
            : kind === "support"
              ? "Contact submissions saved through the public support form."
              : "Account and subscription metadata for authorized platform administration."
        }
      />
      <div className="panel">
        <div className="table-toolbar">
          <SearchInput
            value={q}
            onChange={(v) => {
              setQ(v);
              setPage(1);
            }}
            placeholder={`Search ${kind.replaceAll("-", " ")}…`}
          />
          {["organizations", "users", "subscriptions"].includes(kind) && (
            <select
              className="filter-select"
              aria-label="Filter accounts by status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              {(kind === "users"
                ? ["active", "suspended"]
                : ["trialing", "active", "past_due", "canceled", "expired"]
              ).map((s) => (
                <option key={s} value={s}>
                  {label(s)}
                </option>
              ))}
            </select>
          )}
        </div>
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <>
            <DataTable
              rows={listItems(query.data)}
              onRow={(r) => setSelected(r)}
              columns={(columns[kind] || []).map((key) => ({
                key,
                label: label(key),
                render: (r) =>
                  key.endsWith("_at") || key === "current_period_end" ? (
                    date(r[key])
                  ) : ["status", "subscription_status"].includes(key) ? (
                    <Badge>{text(r[key])}</Badge>
                  ) : key === "is_active" ? (
                    <Badge>{r.is_active ? "active" : "suspended"}</Badge>
                  ) : key === "email_verified" ? (
                    <Badge>{r.email_verified ? "Verified" : "Pending"}</Badge>
                  ) : ["amount", "refunded_amount"].includes(key) ? (
                    money(r[key], text(r.currency))
                  ) : key === "message" ? (
                    <span className="truncate-cell">{text(r[key])}</span>
                  ) : key === "plan_slug" ? (
                    label(r[key])
                  ) : (
                    text(r[key])
                  ),
              }))}
              actions={(r) =>
                ["users", "organizations"].includes(kind) ? (
                  <button
                    className="button button-ghost button-sm"
                    onClick={() => setChange(r)}
                  >
                    {r.is_active ? "Suspend" : "Reactivate"}
                  </button>
                ) : null
              }
            />
            <Pagination
              page={page}
              total={query.data?.total || 0}
              pageSize={25}
              onChange={setPage}
            />
          </>
        )}
      </div>
      {selected && (
        <Modal
          title={text(
            selected.name || selected.organization_name || selected.action,
            "Record details",
          )}
          onClose={() => setSelected(null)}
          wide
        >
          <div className="modal-body">
            <dl className="details-grid">
              {Object.entries(selected)
                .filter(
                  ([key]) =>
                    !["id", "organization_id", "memberships"].includes(key),
                )
                .map(([key, value]) => (
                  <div
                    key={key}
                    className={
                      ["message", "details"].includes(key) ? "wide" : ""
                    }
                  >
                    <dt>{label(key)}</dt>
                    <dd className="pre-wrap">
                      {typeof value === "boolean"
                        ? value
                          ? "Yes"
                          : "No"
                        : key.endsWith("_at")
                          ? date(value)
                          : text(value)}
                    </dd>
                  </div>
                ))}
            </dl>
            {Array.isArray(selected.memberships) && (
              <>
                <h3>Organization memberships</h3>
                {(selected.memberships as RecordRow[]).map((m, i) => (
                  <div className="membership-row" key={i}>
                    <span>{text(m.organization_name)}</span>
                    <Badge>{text(m.role)}</Badge>
                    <span>{m.is_active ? "Active" : "Inactive"}</span>
                  </div>
                ))}
              </>
            )}
            {kind === "organizations" &&
              ["trialing", "expired"].includes(
                text(selected.subscription_status),
              ) && (
                <Button
                  variant="secondary"
                  onClick={() => setExtension(selected)}
                >
                  Extend trial period
                </Button>
              )}
          </div>
        </Modal>
      )}
      {change && (
        <EntityForm
          title={`${change.is_active ? "Suspend" : "Reactivate"} ${kind === "users" ? "user account" : "organization"}`}
          fields={[
            {
              key: "reason",
              label: "Reason for this account action",
              type: "textarea",
              required: true,
              wide: true,
              help: "This reason is included in the platform audit log. Suspension prevents access while preserving records.",
            },
          ]}
          onClose={() => setChange(null)}
          submitLabel={
            change.is_active ? "Confirm suspension" : "Reactivate account"
          }
          onSave={async (data) => {
            await patch(`/admin/${kind}/${change.id}`, {
              is_active: !change.is_active,
              ...data,
            });
            await query.refetch();
            setSelected(null);
            toast("Account status updated and audited.");
          }}
        />
      )}
      {extension && (
        <EntityForm
          title="Extend this organization’s trial"
          fields={[
            {
              key: "days",
              label: "Additional trial days",
              type: "number",
              required: true,
              min: 1,
              max: 365,
              default: 7,
            },
            {
              key: "reason",
              label: "Reason for extension",
              type: "textarea",
              required: true,
              wide: true,
              help: "Use at least 10 characters. This action is audited.",
            },
          ]}
          onClose={() => setExtension(null)}
          onSave={async (data) => {
            await post(
              `/admin/organizations/${extension.id}/trial-extension`,
              data,
            );
            await query.refetch();
            setSelected(null);
            toast("Trial extension recorded.");
          }}
        />
      )}
    </>
  );
}
const planFields: Field[] = [
  {
    key: "slug",
    label: "Stable plan identifier",
    required: true,
    help: "Lowercase letters, numbers, and hyphens.",
  },
  { key: "name", label: "Plan name", required: true },
  { key: "description", label: "Description", wide: true },
  { key: "monthly_price", label: "Monthly price", type: "money", min: 0 },
  { key: "annual_price", label: "Annual price", type: "money", min: 0 },
  { key: "currency", label: "Currency", default: "USD" },
  {
    key: "employee_limit",
    label: "Employee capacity",
    type: "number",
    min: 1,
    help: "Leave blank for configurable enterprise capacity.",
  },
  {
    key: "ai_monthly_limit",
    label: "AI requests / month",
    type: "number",
    min: 0,
    default: 1000,
  },
  {
    key: "storage_limit_mb",
    label: "Storage allowance (MiB)",
    type: "number",
    min: 1,
    default: 1024,
  },
  {
    key: "trial_days",
    label: "New workspace trial (days)",
    type: "number",
    min: 0,
    max: 365,
    default: 30,
  },
  {
    key: "sort_order",
    label: "Display order",
    type: "number",
    min: 0,
    default: 0,
  },
  {
    key: "features_text",
    label: "Customer-facing features",
    type: "textarea",
    wide: true,
    help: "One feature per line.",
  },
  {
    key: "entitlements_text",
    label: "Enabled paid modules",
    type: "textarea",
    wide: true,
    help: "Comma-separated: customers, projects, tasks, services, finance, agents, reports, documents, ai, news, automations.",
  },
  { key: "stripe_monthly_price_id", label: "Stripe monthly price ID" },
  { key: "stripe_annual_price_id", label: "Stripe annual price ID" },
  {
    key: "is_active",
    label: "Available for new subscriptions",
    type: "checkbox",
    default: true,
  },
];
function AdminPlans() {
  const toast = useToast();
  const [editing, setEditing] = useState<RecordRow | null | undefined>();
  const query = useQuery({
    queryKey: ["admin-plans"],
    queryFn: () => api<Collection<RecordRow>>("/admin/plans"),
  });
  return (
    <>
      <PageHeader
        eyebrow="COMMERCIAL CONFIGURATION"
        title="Plans built for your business."
        description="Configure prices, capacity, enabled modules, and external billing price mappings."
        actions={
          <Button onClick={() => setEditing(null)}>
            <Plus size={16} />
            Create a plan
          </Button>
        }
      />
      <div className="notice">
        <CreditCard size={20} />
        <span>
          Stripe price IDs must match their amount, currency, and billing
          interval. Changing a configured amount requires a new provider price.
          Plan changes do not rewrite existing provider contracts.
        </span>
      </div>
      <div className="panel">
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <DataTable
            rows={listItems(query.data)}
            columns={[
              { key: "name", label: "Plan" },
              {
                key: "monthly_price",
                label: "Monthly",
                render: (r) =>
                  r.monthly_price === null
                    ? "Custom"
                    : money(r.monthly_price, text(r.currency)),
              },
              {
                key: "annual_price",
                label: "Annual",
                render: (r) =>
                  r.annual_price === null
                    ? "Custom"
                    : money(r.annual_price, text(r.currency)),
              },
              {
                key: "employee_limit",
                label: "Employees",
                render: (r) => text(r.employee_limit, "Custom"),
              },
              { key: "ai_monthly_limit", label: "AI requests / month" },
              { key: "trial_days", label: "Trial days" },
              {
                key: "is_active",
                label: "Available",
                render: (r) => (
                  <Badge>{r.is_active ? "active" : "inactive"}</Badge>
                ),
              },
            ]}
            onRow={setEditing}
            actions={(r) => (
              <button
                className="icon-button"
                aria-label={`Edit ${text(r.name)}`}
                onClick={() => setEditing(r)}
              >
                <Pencil size={16} />
              </button>
            )}
          />
        )}
      </div>
      {editing !== undefined && (
        <EntityForm
          title={
            editing ? `Edit ${text(editing.name)}` : "Create subscription plan"
          }
          initial={{
            ...(editing || {}),
            features_text: Array.isArray(editing?.features)
              ? editing.features.join("\n")
              : "",
            entitlements_text: Array.isArray(editing?.entitlements)
              ? editing.entitlements.join(", ")
              : "customers, projects, tasks, documents",
          }}
          fields={planFields.filter((f) => !editing || f.key !== "slug")}
          onClose={() => setEditing(undefined)}
          onSave={async (body) => {
            const { features_text, entitlements_text, ...data } = body;
            const payload = {
              ...data,
              monthly_price:
                data.monthly_price === "" ? null : data.monthly_price,
              annual_price: data.annual_price === "" ? null : data.annual_price,
              employee_limit:
                data.employee_limit === 0 ? null : data.employee_limit,
              stripe_monthly_price_id: data.stripe_monthly_price_id || null,
              stripe_annual_price_id: data.stripe_annual_price_id || null,
              features: text(features_text, "")
                .split("\n")
                .map((v) => v.trim())
                .filter(Boolean),
              entitlements: text(entitlements_text, "")
                .split(",")
                .map((v) => v.trim())
                .filter(Boolean),
            };
            if (editing) await patch(`/admin/plans/${editing.id}`, payload);
            else await post("/admin/plans", payload);
            await query.refetch();
            toast("Subscription plan saved.");
          }}
        />
      )}
    </>
  );
}
function AdminContent() {
  const toast = useToast();
  const [page, setPage] = useState(1),
    [editing, setEditing] = useState<RecordRow | null | undefined>(),
    [deleting, setDeleting] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false);
  const query = useQuery({
    queryKey: ["admin-content", page],
    queryFn: () =>
      api<Collection<RecordRow>>(`/admin/content?page=${page}&page_size=25`),
  });
  return (
    <>
      <PageHeader
        eyebrow="PLATFORM COMMUNICATION"
        title="Make the important things visible."
        description="Manage published announcements, FAQs, support information, and product updates."
        actions={
          <Button onClick={() => setEditing(null)}>
            <Plus size={16} />
            New content
          </Button>
        }
      />
      <div className="panel">
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <>
            <DataTable
              rows={listItems(query.data)}
              columns={[
                { key: "title", label: "Title" },
                { key: "kind", label: "Type", render: (r) => label(r.kind) },
                {
                  key: "is_published",
                  label: "Publication",
                  render: (r) => (
                    <Badge tone={r.is_published ? "success" : "neutral"}>
                      {r.is_published ? "Published" : "Draft"}
                    </Badge>
                  ),
                },
                {
                  key: "updated_at",
                  label: "Updated",
                  render: (r) => date(r.updated_at),
                },
              ]}
              onRow={setEditing}
              actions={(r) => (
                <>
                  <button
                    className="icon-button"
                    aria-label="Edit content"
                    onClick={() => setEditing(r)}
                  >
                    <Pencil size={16} />
                  </button>
                  <button
                    className="icon-button"
                    aria-label="Delete content"
                    onClick={() => setDeleting(r)}
                  >
                    <X size={16} />
                  </button>
                </>
              )}
            />
            <Pagination
              page={page}
              total={query.data?.total || 0}
              pageSize={25}
              onChange={setPage}
            />
          </>
        )}
      </div>
      {editing !== undefined && (
        <EntityForm
          title={editing ? "Edit platform content" : "Create platform content"}
          initial={editing || {}}
          fields={[
            { key: "title", label: "Title", required: true, wide: true },
            {
              key: "kind",
              label: "Content type",
              type: "select",
              options: ["announcement", "faq", "support", "product_update"],
              default: "announcement",
            },
            {
              key: "sort_order",
              label: "Display order",
              type: "number",
              min: 0,
              default: 0,
            },
            {
              key: "body",
              label: "Content",
              type: "textarea",
              required: true,
              wide: true,
            },
            {
              key: "is_published",
              label: "Publish to public website",
              type: "checkbox",
              default: false,
            },
          ]}
          onClose={() => setEditing(undefined)}
          onSave={async (body) => {
            if (editing) await patch(`/admin/content/${editing.id}`, body);
            else await post("/admin/content", body);
            await query.refetch();
            toast("Platform content saved.");
          }}
        />
      )}
      {deleting && (
        <Confirm
          title="Delete this content?"
          description={`“${text(deleting.title)}” will be removed from the platform and public content feed.`}
          busy={busy}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            setBusy(true);
            try {
              await remove(`/admin/content/${deleting.id}`);
              await query.refetch();
              setDeleting(null);
              toast("Content removed.");
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        />
      )}
    </>
  );
}
