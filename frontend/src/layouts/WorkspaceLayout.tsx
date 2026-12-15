import { useEffect, useState } from "react";
import { workspaceHasWriteAccess } from "../lib/billing";
import {
  Link,
  NavLink,
  Navigate,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3,
  Bell,
  BriefcaseBusiness,
  ChevronsLeft,
  ChevronRight,
  CircleHelp,
  Command,
  CreditCard,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Network,
  Newspaper,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Sun,
  Users,
  Workflow,
  X,
  ListChecks,
} from "lucide-react";
import { api, listItems, post } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge, Brand, Modal, useToast } from "../components/UI";
import { configureFormatting, initials, text } from "../lib/format";
import type { Collection, Organization, RecordRow } from "../lib/types";
import { en } from "../locales/en";
const navigation = [
  {
    path: "",
    name: en.nav.overview,
    icon: LayoutDashboard,
    permission: "dashboard.read",
  },
  {
    path: "customers",
    name: en.nav.customers,
    icon: Users,
    permission: "customers.read",
  },
  {
    path: "projects",
    name: en.nav.projects,
    icon: FolderKanban,
    permission: "projects.read",
  },
  {
    path: "tasks",
    name: en.nav.tasks,
    icon: ListChecks,
    permission: "tasks.read",
  },
  {
    path: "services",
    name: en.nav.services,
    icon: Workflow,
    permission: "services.read",
  },
  {
    path: "employees",
    name: en.nav.employees,
    icon: BriefcaseBusiness,
    permission: "members.read",
  },
  {
    path: "agents",
    name: en.nav.agents,
    icon: Network,
    permission: "agents.read",
  },
  {
    path: "finance",
    name: en.nav.finance,
    icon: CreditCard,
    permission: "finance.read",
  },
  {
    path: "reports",
    name: en.nav.reports,
    icon: BarChart3,
    permission: "reports.read",
  },
  {
    path: "documents",
    name: en.nav.documents,
    icon: FileText,
    permission: "documents.read",
  },
];
export function WorkspaceLayout() {
  const auth = useAuth(),
    location = useLocation(),
    navigate = useNavigate(),
    toast = useToast(),
    client = useQueryClient();
  const [mobile, setMobile] = useState(false),
    [collapsed, setCollapsed] = useState(false),
    [searchOpen, setSearchOpen] = useState(false),
    [dark, setDark] = useState(
      () => localStorage.getItem("mayaflow_theme") === "dark",
    );
  const org = useQuery({
    queryKey: ["org", auth.orgId],
    queryFn: () => api<Organization>(`/orgs/${auth.orgId}`),
    enabled: !!auth.orgId,
  });
  const notifications = useQuery({
    queryKey: ["notifications", auth.orgId],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/orgs/${auth.orgId}/notifications?page_size=100`,
      ),
    enabled: !!auth.orgId,
    refetchInterval: 60000,
  });
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("mayaflow_theme", dark ? "dark" : "light");
    return () => {
      document.documentElement.dataset.theme = "light";
    };
  }, [dark]);
  useEffect(() => {
    setMobile(false);
  }, [location.pathname]);
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setSearchOpen((x) => !x);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);
  useEffect(() => {
    if (!auth.orgId) return;
    let ws: WebSocket | undefined;
    try {
      ws = new WebSocket(
        `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/api/v1/ws/notifications?org_id=${encodeURIComponent(auth.orgId)}`,
      );
      ws.onmessage = () =>
        client.invalidateQueries({ queryKey: ["notifications", auth.orgId] });
    } catch {
      /* Polling remains available. */
    }
    return () => ws?.close();
  }, [auth.orgId, client]);
  if (org.data)
    configureFormatting({
      currency: org.data.currency,
      timezone: org.data.timezone,
      locale: "en",
    });
  if (!auth.orgId)
    return (
      <Navigate
        to={
          auth.data?.memberships.some((m) =>
            ["customer", "agent"].includes(m.role),
          )
            ? "/portal"
            : "/workspace/new"
        }
        replace
      />
    );
  const active = navigation.find(
    (n) => n.path && location.pathname.startsWith(`/workspace/${n.path}`),
  );
  const section =
    active?.name ||
    {
      "/workspace/ai": "Maya AI",
      "/workspace/news": "News & intelligence",
      "/workspace/notifications": "Notifications",
      "/workspace/settings": "Settings",
    }[location.pathname] ||
    "Overview";
  const unread = listItems(notifications.data).filter((n) => !n.is_read).length;
  const trial = org.data?.subscription_status === "trialing";
  const days = org.data?.trial_ends_at
    ? Math.max(
        0,
        Math.ceil(
          (new Date(org.data.trial_ends_at).getTime() - Date.now()) / 86400000,
        ),
      )
    : 0;
  return (
    <div
      className={`app-shell ${collapsed ? "sidebar-collapsed" : ""} ${mobile ? "sidebar-mobile-open" : ""}`}
    >
      <a href="#workspace-content" className="skip-link">
        Skip to content
      </a>
      {mobile && (
        <div className="sidebar-scrim" onClick={() => setMobile(false)} />
      )}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <Brand compact={collapsed} />
          <button
            className="icon-button sidebar-collapse"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed(!collapsed)}
          >
            <ChevronsLeft size={17} />
          </button>
          <button
            className="icon-button sidebar-close"
            aria-label="Close menu"
            onClick={() => setMobile(false)}
          >
            <X size={20} />
          </button>
        </div>
        <div className="workspace-switcher">
          <div className="workspace-initial">
            {org.data?.logo_document_id ? (
              <img
                alt="Organization logo"
                src={`/api/v1/orgs/${auth.orgId}/documents/${org.data.logo_document_id}/download`}
              />
            ) : (
              initials(
                org.data?.name ||
                  auth.membership?.organization_name ||
                  "Workspace",
              )
            )}
          </div>
          {!collapsed && (
            <label>
              <span className="sr-only">Switch workspace</span>
              <select
                value={auth.orgId}
                onChange={(e) => {
                  auth.setOrgId(e.target.value);
                  navigate("/workspace");
                }}
              >
                {auth.data?.memberships
                  .filter((m) => !["customer", "agent"].includes(m.role))
                  .map((m) => (
                    <option value={m.organization_id} key={m.id}>
                      {m.organization_name}
                    </option>
                  ))}
              </select>
              <small>
                {auth.membership?.role?.replaceAll("_", " ")} workspace
              </small>
            </label>
          )}
        </div>
        <div className="sidebar-scroll">
          <span className="nav-section-label">WORKSPACE</span>
          <nav aria-label="Workspace navigation">
            {navigation
              .filter((n) => n.path === "" || auth.can(n.permission))
              .map(({ path, name, icon: Icon }) => (
                <NavLink
                  key={path}
                  end={path === ""}
                  to={`/workspace${path ? "/" + path : ""}`}
                  title={collapsed ? name : undefined}
                >
                  <Icon size={18} />
                  {!collapsed && <span>{name}</span>}
                </NavLink>
              ))}
          </nav>
          <span className="nav-section-label">INTELLIGENCE</span>
          <nav aria-label="Intelligence navigation">
            {auth.can("ai.use") && (
              <NavLink to="/workspace/ai">
                <Sparkles size={18} />
                {!collapsed && (
                  <>
                    <span>Maya AI</span>
                    <span className="new-label">AI</span>
                  </>
                )}
              </NavLink>
            )}
            {auth.can("news.read") && (
              <NavLink to="/workspace/news">
                <Newspaper size={18} />
                {!collapsed && <span>News & intelligence</span>}
              </NavLink>
            )}
          </nav>
          <span className="nav-section-label">MANAGE</span>
          <nav aria-label="Account navigation">
            <NavLink to="/workspace/notifications">
              <Bell size={18} />
              {!collapsed && (
                <>
                  <span>Notifications</span>
                  {unread > 0 && <b className="nav-count">{unread}</b>}
                </>
              )}
            </NavLink>
            <NavLink to="/workspace/settings">
              <Settings2 size={18} />
              {!collapsed && <span>Settings</span>}
            </NavLink>
            {auth.data?.user.is_platform_admin && (
              <NavLink to="/admin">
                <ShieldCheck size={18} />
                {!collapsed && <span>Administration</span>}
              </NavLink>
            )}
          </nav>
        </div>
        {!collapsed && (
          <div className="sidebar-trial">
            <div>
              <span className="teal-dot" />
              <strong>
                {trial
                  ? `${days} days left in your trial`
                  : text(org.data?.plan_slug, "Your workspace")}
              </strong>
            </div>
            <p>
              {trial
                ? "Make room for your next chapter."
                : "A connected home for your business."}
            </p>
            <Link to="/workspace/settings?tab=billing">
              {trial ? "Explore plans" : "Manage subscription"}
              <ArrowIcon />
            </Link>
          </div>
        )}
        <div className="sidebar-user">
          <span className="avatar">
            {initials(auth.data?.user.name || "User")}
          </span>
          {!collapsed && (
            <div>
              <strong>{auth.data?.user.name}</strong>
              <small>{auth.data?.user.email}</small>
            </div>
          )}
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
      <div className="app-main">
        <header className="app-topbar">
          <div className="breadcrumb">
            <button
              className="icon-button mobile-toggle"
              aria-label="Open menu"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{section}</strong>
            {org.data?.is_demo && <Badge tone="warning">Demo workspace</Badge>}
          </div>
          <div className="topbar-actions">
            <button
              className="global-search-button"
              onClick={() => setSearchOpen(true)}
            >
              <Search size={16} />
              <span>Search your workspace</span>
              <kbd>
                <Command size={11} />K
              </kbd>
            </button>
            <button
              className="icon-button"
              aria-label={
                dark ? "Switch to light theme" : "Switch to dark theme"
              }
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun size={19} /> : <Moon size={19} />}
            </button>
            <Link
              className="icon-button"
              to="/contact"
              aria-label="Help and support"
            >
              <CircleHelp size={19} />
            </Link>
            <Link
              className="icon-button notification-button"
              to="/workspace/notifications"
              aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}
            >
              <Bell size={19} />
              {unread > 0 && <i />}
            </Link>
            <span className="avatar avatar-small">
              {initials(auth.data?.user.name || "User")}
            </span>
          </div>
        </header>
        {auth.data && !auth.data.user.email_verified && (
          <div className="verification-banner">
            <MailIcon />
            <span>Verify your email to secure your account.</span>
            <Link to="/verify-email">Enter verification token</Link>
            <button
              onClick={async () => {
                try {
                  await post("/auth/resend-verification", {});
                  toast(
                    auth.data?.email_configured
                      ? "Verification email queued."
                      : "Verification message queued in the development outbox.",
                  );
                } catch (e) {
                  toast((e as Error).message, "error");
                }
              }}
            >
              Resend email
            </button>
          </div>
        )}
        {org.data && !workspaceHasWriteAccess(org.data) && (
          <div className="verification-banner warning">
            <ShieldCheck size={16} />
            <span>
              Your workspace is in read-only mode. Your information is
              preserved.
            </span>
            <Link to="/workspace/settings?tab=billing">
              Restore paid access
            </Link>
          </div>
        )}
        <main id="workspace-content" className="workspace-content">
          <Outlet />
        </main>
        <footer className="app-footer">
          <span>MayaFlow · Business Operations Cloud</span>
          <Link to="/contact">
            Help & support
            <ArrowIcon />
          </Link>
        </footer>
      </div>
      {searchOpen && <GlobalSearch onClose={() => setSearchOpen(false)} />}
    </div>
  );
}
function ArrowIcon() {
  return <ChevronRight size={14} />;
}
function MailIcon() {
  return <Bell size={15} />;
}
function GlobalSearch({ onClose }: { onClose: () => void }) {
  const auth = useAuth(),
    navigate = useNavigate();
  const [q, setQ] = useState("");
  const query = useQuery({
    queryKey: ["global-search", auth.orgId, q],
    queryFn: async () => {
      const types = ["customers", "projects", "tasks"].filter((t) =>
        auth.can(`${t}.read`),
      );
      const results = await Promise.allSettled(
        types.map((type) =>
          api<Collection<RecordRow>>(
            `/orgs/${auth.orgId}/${type}?q=${encodeURIComponent(q)}&page_size=5`,
          ),
        ),
      );
      return results.flatMap((r, i) =>
        r.status === "fulfilled"
          ? listItems(r.value).map(
              (row: RecordRow) =>
                ({ ...row, type: types[i] }) as RecordRow & { type: string },
            )
          : [],
      );
    },
    enabled: q.trim().length > 1,
  });
  return (
    <Modal title="Search your workspace" onClose={onClose}>
      <div className="modal-body">
        <label className="search-input large">
          <Search size={19} />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Find customers, projects, and tasks…"
          />
        </label>
        <div className="global-search-results">
          {q.trim().length < 2 ? (
            <p className="muted">
              Type at least two characters to start searching.
            </p>
          ) : query.isPending ? (
            <p className="muted">Searching…</p>
          ) : query.data?.length ? (
            query.data.map((row) => (
              <button
                key={row.id}
                onClick={() => {
                  navigate(`/workspace/${row.type}?focus=${row.id}`);
                  onClose();
                }}
              >
                <div>
                  <strong>{text(row.name || row.title)}</strong>
                  <small>{row.type}</small>
                </div>
                <ChevronRight size={16} />
              </button>
            ))
          ) : (
            <p className="muted">
              No matching records in the areas you can access.
            </p>
          )}
        </div>
      </div>
    </Modal>
  );
}
