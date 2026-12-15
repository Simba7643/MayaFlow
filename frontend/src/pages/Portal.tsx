import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Bell,
  Building2,
  CheckCircle2,
  ChevronRight,
  Copy,
  CreditCard,
  Download,
  FileText,
  FolderKanban,
  Globe2,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Network,
  Plus,
  ShieldCheck,
  Star,
  UserCircle,
  Workflow,
  X,
} from "lucide-react";
import { api, download, listItems, patch, post, queryString } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import {
  configureFormatting,
  date,
  initials,
  label,
  money,
  number,
  text,
} from "../lib/format";
import {
  Badge,
  Brand,
  Button,
  Confirm,
  Empty,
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
import { Comments } from "./Resources";
import { NotificationsPage } from "./Notifications";
interface PortalOverview {
  role: string;
  organization: RecordRow;
  projects: RecordRow[];
  service_requests: RecordRow[];
  invoices: RecordRow[];
  quotations: RecordRow[];
  services: RecordRow[];
  referrals: RecordRow[];
  commissions: RecordRow[];
  documents: RecordRow[];
  pagination: Record<string, { total: number }>;
  agent?: RecordRow;
  referral_url?: string;
}
const customerTabs = [
  ["overview", "Overview", LayoutDashboard],
  ["projects", "My projects", FolderKanban],
  ["service_requests", "Service requests", Workflow],
  ["services", "Service catalog", Globe2],
  ["quotations", "Quotations", FileText],
  ["invoices", "Invoices", CreditCard],
  ["documents", "Documents", FileText],
  ["notifications", "Notifications", Bell],
] as const;
const agentTabs = [
  ["overview", "Overview", LayoutDashboard],
  ["referrals", "My referrals", Network],
  ["commissions", "Commissions", CreditCard],
  ["directory", "Find organizations", Building2],
  ["notifications", "Notifications", Bell],
] as const;
export function PortalPage() {
  const auth = useAuth(),
    navigate = useNavigate(),
    toast = useToast(),
    client = useQueryClient(),
    [params, setParams] = useSearchParams();
  const [chosen, setChosen] = useState(""),
    [mobile, setMobile] = useState(false),
    [request, setRequest] = useState<RecordRow | null | undefined>(undefined),
    [referral, setReferral] = useState(false);
  const organizations = useQuery({
    queryKey: ["portal-organizations"],
    queryFn: () => api<Collection<RecordRow>>("/portal/organizations"),
  });
  const orgs = listItems(organizations.data);
  const orgId = orgs.some((o) => o.id === chosen) ? chosen : orgs[0]?.id || "";
  const current = orgs.find((o) => o.id === orgId);
  const overview = useQuery({
    queryKey: ["portal-overview", orgId],
    queryFn: () => api<PortalOverview>(`/portal/${orgId}/overview`),
    enabled: !!orgId,
  });
  if (overview.data)
    configureFormatting({
      currency: text(overview.data.organization.currency, "ETB"),
      timezone: text(overview.data.organization.timezone, "UTC"),
      locale: "en",
    });
  const agent = current
    ? current.role === "agent"
    : auth.data?.user.account_type === "agent";
  const tab = params.get("tab") || "overview";
  const nav = agent ? agentTabs : customerTabs;
  const select = (next: string) => {
    setParams({ tab: next });
    setMobile(false);
  };
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["portal-overview", orgId] });
    await client.invalidateQueries({ queryKey: ["portal-records", orgId] });
  };
  return (
    <div className={`portal-shell ${mobile ? "portal-mobile-open" : ""}`}>
      <aside className="portal-sidebar">
        <div className="sidebar-brand">
          <Brand />
          <button
            className="icon-button sidebar-close"
            onClick={() => setMobile(false)}
            aria-label="Close portal navigation"
          >
            <X size={20} />
          </button>
        </div>
        <div className="portal-label">
          <ShieldCheck size={14} />
          {agent ? "AGENT PORTAL" : "CUSTOMER PORTAL"}
        </div>
        <div className="portal-org-select">
          <label>
            Connected organization
            <select
              value={orgId}
              onChange={(e) => {
                setChosen(e.target.value);
                setParams({ tab: "overview" });
              }}
            >
              {orgs.length ? (
                orgs.map((o) => (
                  <option value={o.id} key={o.id}>
                    {text(o.name)}
                  </option>
                ))
              ) : (
                <option>No linked organizations</option>
              )}
            </select>
          </label>
        </div>
        <nav aria-label="Portal navigation">
          {nav.map(([key, title, Icon]) => (
            <button
              key={key}
              className={tab === key ? "active" : ""}
              onClick={() => select(key)}
            >
              <Icon size={18} />
              {title}
            </button>
          ))}
          <button
            className={tab === "profile" ? "active" : ""}
            onClick={() => select("profile")}
          >
            <UserCircle size={18} />
            My profile
          </button>
        </nav>
        <div className="portal-access-note">
          <ShieldCheck size={22} />
          <strong>Your private view.</strong>
          <p>
            You see only the information this organization has associated with
            your account.
          </p>
        </div>
        <div className="sidebar-user">
          <span className="avatar">
            {initials(auth.data?.user.name || "User")}
          </span>
          <div>
            <strong>{auth.data?.user.name}</strong>
            <small>{agent ? "Independent agent" : "Customer"}</small>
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
      <div className="portal-main">
        <header className="portal-topbar">
          <div>
            <button
              className="icon-button mobile-toggle"
              aria-label="Open portal menu"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <span>{text(current?.name, "Your connected portal")}</span>
            {!!current?.is_demo && <Badge tone="warning">Demo workspace</Badge>}
          </div>
          <div>
            <Link className="text-link" to="/contact">
              Need help?
              <ArrowUpRight size={14} />
            </Link>
            {auth.data?.memberships.some(
              (m) => !["agent", "customer"].includes(m.role),
            ) && (
              <Link className="button button-secondary" to="/workspace">
                My workspace
                <ArrowRight size={15} />
              </Link>
            )}
          </div>
        </header>
        <main className="portal-content">
          {tab === "profile" ? (
            <PortalProfile agent={overview.data?.agent} orgId={orgId} />
          ) : tab === "directory" ? (
            <OrganizationDirectory />
          ) : organizations.isPending ? (
            <Loading />
          ) : organizations.error ? (
            <ErrorState error={organizations.error} />
          ) : !orgId ? (
            <>
              <PageHeader
                eyebrow="WELCOME TO MAYAFLOW"
                title={`A connected start, ${auth.data?.user.name.split(" ")[0]}.`}
                description="Your organizations and shared work will appear here."
              />
              <div className="panel">
                <Empty
                  title="Your portal is ready."
                  description={
                    agent
                      ? "Apply to a participating organization, or accept an invitation from the business you work with."
                      : "Ask the organization you work with to invite this email address as a customer. Open the invitation link to connect your account."
                  }
                  icon={<Building2 size={30} />}
                  action={
                    agent ? (
                      <Button onClick={() => select("directory")}>
                        Find organizations
                        <ArrowRight size={15} />
                      </Button>
                    ) : (
                      <Link className="button button-secondary" to="/contact">
                        Get help
                        <ArrowRight size={15} />
                      </Link>
                    )
                  }
                />
              </div>
            </>
          ) : tab === "notifications" ? (
            <NotificationsPage portalOrgId={orgId} />
          ) : overview.isPending ? (
            <Loading />
          ) : overview.error ? (
            <ErrorState error={overview.error} />
          ) : (
            overview.data && (
              <>
                {tab === "overview" ? (
                  <>
                    <PageHeader
                      eyebrow={
                        agent
                          ? "YOUR REFERRAL WORKSPACE"
                          : "YOUR CUSTOMER WORKSPACE"
                      }
                      title={`Hello, ${auth.data?.user.name.split(" ")[0]}.`}
                      description={
                        agent
                          ? "Keep your opportunities and approved commissions in view."
                          : "Everything you need to stay connected with your service team."
                      }
                      actions={
                        agent ? (
                          <Button onClick={() => setReferral(true)}>
                            <Plus size={16} />
                            New referral
                          </Button>
                        ) : (
                          <Button onClick={() => setRequest(null)}>
                            <Plus size={16} />
                            Request a service
                          </Button>
                        )
                      }
                    />
                    <div className="kpi-grid">
                      {(agent
                        ? [
                            ["Referrals", "referrals", Network],
                            ["Commission records", "commissions", CreditCard],
                          ]
                        : [
                            ["Your projects", "projects", FolderKanban],
                            ["Service requests", "service_requests", Workflow],
                            ["Invoices", "invoices", CreditCard],
                            ["Quotations", "quotations", FileText],
                          ]
                      ).map(([name, key, Icon]) => {
                        const I = Icon as typeof FileText;
                        return (
                          <button
                            className="kpi-card"
                            key={String(key)}
                            onClick={() => select(String(key))}
                          >
                            <div>
                              <span>{String(name)}</span>
                              <I size={19} />
                            </div>
                            <strong>
                              {overview.data?.pagination[String(key)]?.total ??
                                0}
                            </strong>
                            <footer>
                              View your records
                              <ArrowUpRight size={14} />
                            </footer>
                          </button>
                        );
                      })}
                    </div>
                    {agent && overview.data.agent ? (
                      <section className="panel referral-share">
                        <div>
                          <div className="eyebrow">YOUR REFERRAL IDENTITY</div>
                          <h2>Turn your network into opportunities.</h2>
                          <p>
                            Use your personal code when introducing a prospect
                            to {text(current?.name)}.
                          </p>
                        </div>
                        <div>
                          <label>
                            Referral code
                            <code>
                              {text(overview.data.agent.referral_code)}
                            </code>
                          </label>
                          <Button
                            variant="secondary"
                            onClick={async () => {
                              try {
                                await navigator.clipboard.writeText(
                                  text(overview.data?.agent?.referral_code, ""),
                                );
                                toast("Referral code copied.");
                              } catch {
                                toast(
                                  "Your browser could not copy the code. Select and copy it manually.",
                                  "error",
                                );
                              }
                            }}
                          >
                            <Copy size={15} />
                            Copy code
                          </Button>
                          {overview.data.referral_url && (
                            <Button
                              variant="ghost"
                              onClick={async () => {
                                try {
                                  await navigator.clipboard.writeText(
                                    overview.data!.referral_url!,
                                  );
                                  toast("Referral link copied.");
                                } catch {
                                  toast(
                                    "Your browser could not copy this link.",
                                    "error",
                                  );
                                }
                              }}
                            >
                              Copy referral link
                              <ArrowUpRight size={14} />
                            </Button>
                          )}
                        </div>
                      </section>
                    ) : (
                      <section className="panel">
                        <div className="panel-heading">
                          <div>
                            <h2>Your work, in motion.</h2>
                            <p>
                              A quick view of the projects associated with your
                              account.
                            </p>
                          </div>
                          <button
                            className="text-link"
                            onClick={() => select("projects")}
                          >
                            View all projects
                            <ChevronRight size={15} />
                          </button>
                        </div>
                        {overview.data.projects.length ? (
                          <div className="portal-project-grid">
                            {overview.data.projects.slice(0, 4).map((p) => (
                              <div className="portal-project" key={p.id}>
                                <Badge>{text(p.status)}</Badge>
                                <h3>{text(p.name)}</h3>
                                <p>
                                  {text(
                                    p.description,
                                    "Your team is keeping this project up to date.",
                                  )}
                                </p>
                                <div className="table-progress">
                                  <div>
                                    <i
                                      style={{
                                        width: `${number(p.progress)}%`,
                                      }}
                                    />
                                  </div>
                                  <span>{number(p.progress)}%</span>
                                </div>
                                <small>Due {date(p.due_date)}</small>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <Empty
                            title="Your shared work will appear here"
                            description="The organization can link projects to your customer account."
                          />
                        )}
                      </section>
                    )}
                    <div className="portal-help-banner">
                      <MessageSquare size={25} />
                      <div>
                        <strong>
                          {agent
                            ? "Keep your opportunities in view."
                            : "A question about your work?"}
                        </strong>
                        <p>
                          {agent
                            ? "Open your referrals to review prospect details and current status."
                            : "Open a project or service request to send a message to your team."}
                        </p>
                      </div>
                      <Button
                        variant="secondary"
                        onClick={() =>
                          select(agent ? "referrals" : "service_requests")
                        }
                      >
                        View {agent ? "referrals" : "requests"}
                        <ArrowRight size={15} />
                      </Button>
                    </div>
                  </>
                ) : (
                  <PortalRecords
                    key={`${orgId}:${tab}`}
                    orgId={orgId}
                    resource={tab}
                    overview={overview.data}
                    onRequest={(service) => setRequest(service)}
                    onReferral={() => setReferral(true)}
                    onChanged={refresh}
                  />
                )}
              </>
            )
          )}
        </main>
      </div>
      {request !== undefined && (
        <ServiceRequestDialog
          orgId={orgId}
          service={request}
          onClose={() => setRequest(undefined)}
          onSaved={async () => {
            await refresh();
            select("service_requests");
            toast("Service request submitted.");
          }}
        />
      )}
      {referral && (
        <EntityForm
          title="Register a potential customer"
          fields={[
            { key: "name", label: "Prospect name", required: true },
            {
              key: "email",
              label: "Email address",
              type: "email",
              required: true,
            },
            { key: "phone", label: "Phone", type: "tel" },
            {
              key: "notes",
              label: "Referral notes",
              type: "textarea",
              wide: true,
            },
          ]}
          onClose={() => setReferral(false)}
          onSave={async (body) => {
            await post(`/portal/${orgId}/referrals`, body);
            await refresh();
            select("referrals");
            toast("Referral submitted.");
          }}
        />
      )}
    </div>
  );
}
function PortalRecords({
  orgId,
  resource,
  overview,
  onRequest,
  onReferral,
  onChanged,
}: {
  orgId: string;
  resource: string;
  overview: PortalOverview;
  onRequest: (service: RecordRow | null) => void;
  onReferral: () => void;
  onChanged: () => Promise<void>;
}) {
  const toast = useToast();
  const [page, setPage] = useState(1),
    [selected, setSelected] = useState<RecordRow | null>(null),
    [decision, setDecision] = useState<{
      row: RecordRow;
      value: string;
    } | null>(null),
    [feedback, setFeedback] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false);
  const query = useQuery({
    queryKey: ["portal-records", orgId, resource, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/portal/${orgId}/records/${resource}${queryString({ page, page_size: 20 })}`,
      ),
  });
  const rows = listItems(query.data);
  const base = `/portal/${orgId}`;
  const cols: Record<string, string[]> = {
    projects: ["name", "status", "progress", "due_date"],
    service_requests: ["title", "status", "created_at", "rating"],
    quotations: ["title", "amount", "status", "valid_until"],
    invoices: ["number", "title", "total", "paid_amount", "status", "due_date"],
    referrals: ["name", "email", "status", "created_at"],
    commissions: ["amount", "status", "rule_description", "payout_reference"],
    documents: ["filename", "size_bytes", "created_at"],
  };
  const title =
    {
      service_requests: "Your service requests",
      projects: "Your projects",
      quotations: "Quotations",
      invoices: "Your invoices",
      referrals: "Your referrals",
      commissions: "Your commissions",
      documents: "Shared documents",
      services: "Available services",
    }[resource] || label(resource);
  return (
    <>
      <PageHeader
        eyebrow={text(overview.organization.name)}
        title={title}
        description={
          resource === "commissions"
            ? "Approved commission and payout records associated with your agent account."
            : "Information shared with your account by the organization."
        }
        actions={
          resource === "service_requests" ? (
            <Button onClick={() => onRequest(null)}>
              <Plus size={16} />
              Request a service
            </Button>
          ) : resource === "referrals" ? (
            <Button onClick={onReferral}>
              <Plus size={16} />
              New referral
            </Button>
          ) : undefined
        }
      />
      {query.isPending ? (
        <Loading />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : resource === "services" ? (
        <>
          <div className="portal-services">
            {rows.map((s) => (
              <article className="panel portal-service" key={s.id}>
                <span className="feature-icon">
                  <Workflow size={25} />
                </span>
                <h2>{text(s.name)}</h2>
                <p>{text(s.description)}</p>
                <strong>{money(s.price, text(s.currency))}</strong>
                {overview.role === "customer" && (
                  <Button onClick={() => onRequest(s)}>
                    Request this service
                    <ArrowRight size={16} />
                  </Button>
                )}
              </article>
            ))}
          </div>
          {!rows.length && (
            <div className="panel">
              <Empty
                title="No services published yet"
                description="This organization will publish its available services here."
              />
            </div>
          )}
          <Pagination
            page={page}
            total={query.data?.total || 0}
            pageSize={20}
            onChange={setPage}
          />
        </>
      ) : (
        <div className="panel">
          <DataTable
            rows={rows}
            onRow={(r) => setSelected(r)}
            columns={(cols[resource] || ["name", "status"]).map((key) => ({
              key,
              label: label(key),
              render: (r) =>
                key === "status" ? (
                  <Badge>{text(r.status)}</Badge>
                ) : ["amount", "total", "paid_amount"].includes(key) ? (
                  money(r[key], text(r.currency))
                ) : key.endsWith("_at") ||
                  key.endsWith("_date") ||
                  key === "valid_until" ? (
                  date(r[key])
                ) : key === "progress" ? (
                  `${number(r.progress)}%`
                ) : key === "size_bytes" ? (
                  `${Math.max(1, Math.round(number(r.size_bytes) / 1024))} KB`
                ) : key === "rating" ? (
                  r.rating ? (
                    `${r.rating} / 5`
                  ) : (
                    "Awaiting completion"
                  )
                ) : (
                  text(r[key])
                ),
            }))}
            actions={(r) => (
              <>
                {["invoices", "documents"].includes(resource) && (
                  <button
                    className="icon-button"
                    aria-label={`Download ${resource === "invoices" ? "invoice" : "document"}`}
                    onClick={async () => {
                      try {
                        await download(
                          `${base}/${resource}/${r.id}/${resource === "invoices" ? "pdf" : "download"}`,
                          resource === "invoices"
                            ? `${text(r.number, "invoice")}.pdf`
                            : text(r.filename, "document"),
                        );
                      } catch (e) {
                        toast((e as Error).message, "error");
                      }
                    }}
                  >
                    <Download size={16} />
                  </button>
                )}
                {resource === "service_requests" &&
                  r.status === "completed" && (
                    <button
                      className="icon-button"
                      aria-label="Leave feedback"
                      onClick={() => setFeedback(r)}
                    >
                      <Star size={16} />
                    </button>
                  )}
              </>
            )}
          />
          <Pagination
            page={page}
            total={query.data?.total || 0}
            pageSize={20}
            onChange={setPage}
          />
        </div>
      )}
      {selected && (
        <Modal
          title={text(
            selected.title ||
              selected.name ||
              selected.number ||
              selected.filename,
            "Record details",
          )}
          onClose={() => setSelected(null)}
          wide
        >
          <div className="modal-body">
            {selected.status ? <Badge>{text(selected.status)}</Badge> : null}
            <dl className="details-grid">
              {Object.entries(selected)
                .filter(
                  ([key, v]) =>
                    ![
                      "id",
                      "items",
                      "payments",
                      "created_at",
                      "updated_at",
                      "customer_id",
                      "service_id",
                    ].includes(key) &&
                    v !== null &&
                    v !== "" &&
                    typeof v !== "object",
                )
                .map(([key, v]) => (
                  <div
                    key={key}
                    className={
                      [
                        "description",
                        "terms",
                        "notes",
                        "rule_description",
                        "feedback",
                      ].includes(key)
                        ? "wide"
                        : ""
                    }
                  >
                    <dt>{label(key)}</dt>
                    <dd>
                      {[
                        "amount",
                        "total",
                        "paid_amount",
                        "balance",
                        "subtotal",
                        "tax",
                      ].includes(key)
                        ? money(v, text(selected.currency))
                        : text(v)}
                    </dd>
                  </div>
                ))}
            </dl>
            {resource === "quotations" && selected.status === "sent" && (
              <div className="detail-actions">
                <Button
                  onClick={() =>
                    setDecision({ row: selected, value: "approved" })
                  }
                >
                  <CheckCircle2 size={16} />
                  Approve quotation
                </Button>
                <Button
                  variant="danger"
                  onClick={() =>
                    setDecision({ row: selected, value: "rejected" })
                  }
                >
                  Reject quotation
                </Button>
              </div>
            )}
            {resource === "projects" || resource === "service_requests" ? (
              <Comments
                entityType={resource === "projects" ? "project" : "request"}
                entityId={selected.id}
                portalBase={base}
              />
            ) : null}
          </div>
        </Modal>
      )}
      {decision && (
        <Confirm
          title={`${decision.value === "approved" ? "Approve" : "Reject"} this quotation?`}
          description={`You are recording your decision on “${text(decision.row.title)}” for ${money(decision.row.amount, text(decision.row.currency))}. The organization will see this decision.`}
          onClose={() => setDecision(null)}
          busy={busy}
          onConfirm={async () => {
            setBusy(true);
            try {
              await post(`${base}/quotations/${decision.row.id}/decision`, {
                decision: decision.value,
              });
              await query.refetch();
              await onChanged();
              setSelected(null);
              setDecision(null);
              toast("Your decision has been recorded.");
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        />
      )}{" "}
      {feedback && (
        <EntityForm
          title="How was the service?"
          initial={feedback}
          fields={[
            {
              key: "rating",
              label: "Rating (1 to 5)",
              type: "number",
              min: 1,
              max: 5,
              required: true,
              default: 5,
            },
            {
              key: "feedback",
              label: "Your feedback",
              type: "textarea",
              wide: true,
            },
          ]}
          onClose={() => setFeedback(null)}
          submitLabel="Submit feedback"
          onSave={async (body) => {
            await patch(
              `${base}/service-requests/${feedback.id}/feedback`,
              body,
            );
            await query.refetch();
            toast("Thank you for your feedback.");
          }}
        />
      )}
    </>
  );
}
function ServiceRequestDialog({
  orgId,
  service,
  onClose,
  onSaved,
}: {
  orgId: string;
  service: RecordRow | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  return (
    <EntityForm
      title={service ? `Request ${text(service.name)}` : "Request a service"}
      initial={{ title: service ? text(service.name) : "", description: "" }}
      fields={[
        {
          key: "title",
          label: "What do you need?",
          required: true,
          wide: true,
        },
        {
          key: "description",
          label: "Tell your team more",
          type: "textarea",
          wide: true,
          help: "Include the context, desired outcome, and any useful timing details.",
        },
      ]}
      onClose={onClose}
      submitLabel="Submit request"
      onSave={async (body) => {
        await post(`/portal/${orgId}/service-requests`, {
          ...body,
          service_id: service?.id || null,
        });
        await onSaved();
      }}
    />
  );
}
function PortalProfile({ agent, orgId }: { agent?: RecordRow; orgId: string }) {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const [editing, setEditing] = useState(false),
    [agentEdit, setAgentEdit] = useState(false);
  return (
    <>
      <PageHeader
        eyebrow="YOUR PORTAL ACCOUNT"
        title="Your profile"
        description="The information you share with connected organizations."
      />
      <section className="panel settings-panel">
        <div className="panel-heading">
          <div className="name-cell">
            <span className="avatar">
              {initials(auth.data?.user.name || "User")}
            </span>
            <div>
              <h2>{auth.data?.user.name}</h2>
              <p>{auth.data?.user.email}</p>
            </div>
          </div>
          <Button variant="secondary" onClick={() => setEditing(true)}>
            Edit name
          </Button>
        </div>
        <dl className="details-grid">
          <div>
            <dt>Email verification</dt>
            <dd>
              <Badge>
                {auth.data?.user.email_verified ? "Verified" : "Pending"}
              </Badge>
            </dd>
          </div>
          <div>
            <dt>Account type</dt>
            <dd>{label(auth.data?.user.account_type)}</dd>
          </div>
          {agent && (
            <>
              <div>
                <dt>Agent status</dt>
                <dd>
                  <Badge>{text(agent.status)}</Badge>
                </dd>
              </div>
              <div>
                <dt>Referral code</dt>
                <dd>{text(agent.referral_code)}</dd>
              </div>
              <div>
                <dt>Phone</dt>
                <dd>{text(agent.phone, "Not provided")}</dd>
              </div>
              <div className="wide">
                <dt>Profile summary</dt>
                <dd>{text(agent.bio, "Not provided")}</dd>
              </div>
            </>
          )}
        </dl>
        <div className="settings-actions">
          <Link to="/forgot-password" className="button button-secondary">
            Reset password
          </Link>
          {!auth.data?.user.email_verified && (
            <Link to="/verify-email" className="button button-primary">
              Verify email
            </Link>
          )}
          {agent && (
            <Button variant="secondary" onClick={() => setAgentEdit(true)}>
              Edit agent profile
            </Button>
          )}
        </div>
      </section>
      {editing && (
        <EntityForm
          title="Edit your profile"
          initial={{ name: auth.data?.user.name }}
          fields={[{ key: "name", label: "Full name", required: true }]}
          onClose={() => setEditing(false)}
          onSave={async (body) => {
            await patch("/portal/profile", body);
            await auth.refresh();
            toast("Profile updated.");
          }}
        />
      )}
      {agentEdit && (
        <EntityForm
          title="Edit your agent profile"
          initial={agent}
          fields={[
            { key: "phone", label: "Phone number", type: "tel" },
            {
              key: "bio",
              label: "Profile summary",
              type: "textarea",
              wide: true,
            },
          ]}
          onClose={() => setAgentEdit(false)}
          onSave={async (body) => {
            await patch(`/portal/${orgId}/agent-profile`, body);
            await client.invalidateQueries({
              queryKey: ["portal-overview", orgId],
            });
            toast("Agent profile updated.");
          }}
        />
      )}
    </>
  );
}
function OrganizationDirectory() {
  const toast = useToast();
  const [q, setQ] = useState(""),
    [page, setPage] = useState(1),
    [apply, setApply] = useState<RecordRow | null>(null);
  const query = useQuery({
    queryKey: ["portal-directory", q, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/portal/directory${queryString({ q, page, page_size: 20 })}`,
      ),
  });
  return (
    <>
      <PageHeader
        eyebrow="GROW YOUR NETWORK"
        title="Find a business to work with."
        description="Organizations listed here have opted to receive independent agent applications."
      />
      <div className="panel">
        <div className="table-toolbar">
          <SearchInput
            value={q}
            onChange={(v) => {
              setQ(v);
              setPage(1);
            }}
            placeholder="Search participating organizations…"
          />
        </div>
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <>
            <DataTable
              rows={listItems(query.data)}
              columns={[
                { key: "name", label: "Organization" },
                { key: "industry", label: "Industry" },
                { key: "country", label: "Country" },
              ]}
              actions={(r) => (
                <Button variant="secondary" onClick={() => setApply(r)}>
                  Apply
                  <ArrowRight size={15} />
                </Button>
              )}
              emptyTitle="No participating organizations yet"
              emptyDescription="You can also join an organization by accepting an invitation."
            />
            <Pagination
              page={page}
              total={query.data?.total || 0}
              pageSize={20}
              onChange={setPage}
            />
          </>
        )}
      </div>
      {apply && (
        <EntityForm
          title={`Apply to ${text(apply.name)}`}
          fields={[
            { key: "phone", label: "Phone number", type: "tel" },
            {
              key: "bio",
              label: "Tell the business about your experience",
              type: "textarea",
              wide: true,
            },
          ]}
          onClose={() => setApply(null)}
          submitLabel="Submit application"
          onSave={async (body) => {
            await post(`/portal/${apply.id}/apply`, body);
            toast(
              "Application submitted. The organization will review your access.",
            );
          }}
        />
      )}
    </>
  );
}
