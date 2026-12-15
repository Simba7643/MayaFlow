import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  BarChart,
  Bar,
} from "recharts";
import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Download,
  FolderKanban,
  Plus,
  Sparkles,
  Users,
  Workflow,
} from "lucide-react";
import { api, download, queryString } from "../lib/api";
import type { DashboardData, RecordRow } from "../lib/types";
import {
  date,
  label,
  money,
  number,
  relativeDate,
  text,
  today,
} from "../lib/format";
import { useAuth } from "../contexts/AuthContext";
import {
  Badge,
  Button,
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  useToast,
} from "../components/UI";
const colors = ["#00aa91", "#51a4d6", "#efb84a", "#c2ced6", "#7168c6"];
export function DateRange({
  from,
  to,
  onFrom,
  onTo,
}: {
  from: string;
  to: string;
  onFrom: (v: string) => void;
  onTo: (v: string) => void;
}) {
  return (
    <div className="date-range">
      <CalendarDays size={16} />
      <input
        aria-label="Start date"
        type="date"
        value={from}
        onChange={(e) => onFrom(e.target.value)}
      />
      <span>—</span>
      <input
        aria-label="End date"
        type="date"
        value={to}
        onChange={(e) => onTo(e.target.value)}
      />
    </div>
  );
}
export function RevenueChart({
  data,
  currency = "USD",
}: {
  data: { month: string; revenue: unknown; expenses?: unknown }[];
  currency?: string;
}) {
  return data.length ? (
    <div className="chart-container">
      <ResponsiveContainer width="100%" height={260}>
        <AreaChart
          data={data.map((d) => ({
            ...d,
            revenue: number(d.revenue),
            expenses: number(d.expenses),
          }))}
          margin={{ top: 16, right: 12, bottom: 0, left: 4 }}
        >
          <defs>
            <linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#00aa91" stopOpacity={0.15} />
              <stop offset="100%" stopColor="#00aa91" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="3 5"
            vertical={false}
            stroke="var(--line)"
          />
          <XAxis
            dataKey="month"
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 11 }}
            tickFormatter={(v) => {
              const d = new Date(`${v}-01T12:00:00Z`);
              return Number.isNaN(d.getTime())
                ? v
                : d.toLocaleDateString("en", { month: "short" });
            }}
            dy={8}
          />
          <YAxis
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 11 }}
            tickFormatter={(v) =>
              Math.abs(v) >= 1000 ? `${v / 1000}k` : String(v)
            }
            width={44}
          />
          <Tooltip
            contentStyle={{
              background: "var(--panel)",
              border: "1px solid var(--line)",
              borderRadius: 8,
              fontSize: 12,
            }}
            formatter={(v) => money(v, currency)}
          />
          <Area
            type="monotone"
            dataKey="revenue"
            name="Revenue"
            stroke="#00aa91"
            strokeWidth={2.5}
            fill="url(#revenueFill)"
          />
          <Area
            type="monotone"
            dataKey="expenses"
            name="Expenses"
            stroke="#8da5ba"
            strokeWidth={1.5}
            fill="transparent"
            strokeDasharray="4 4"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  ) : (
    <Empty
      title="A clearer picture starts here"
      description="Your chart will update as payment and expense records are added."
    />
  );
}
export function StatusChart({
  data,
}: {
  data: { name: string; value: number }[];
}) {
  const total = data.reduce((n, v) => n + v.value, 0);
  return total ? (
    <div className="status-chart">
      <div>
        <ResponsiveContainer width="100%" height={190}>
          <PieChart>
            <Pie
              data={data.map((d) => ({ ...d, name: label(d.name) }))}
              innerRadius={58}
              outerRadius={76}
              paddingAngle={3}
              dataKey="value"
              stroke="none"
            >
              {data.map((d, i) => (
                <Cell fill={colors[i % colors.length]} key={d.name} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                background: "var(--panel)",
                border: "1px solid var(--line)",
                borderRadius: 8,
                fontSize: 12,
              }}
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-total">
          <strong>{total}</strong>
          <span>total projects</span>
        </div>
      </div>
      <div className="chart-legend">
        {data.map((d, i) => (
          <div key={d.name}>
            <i style={{ background: colors[i % colors.length] }} />
            <span>{label(d.name)}</span>
            <strong>{d.value}</strong>
          </div>
        ))}
      </div>
    </div>
  ) : (
    <Empty
      title="Your projects will appear here"
      description="Create a project to start tracking its progress."
    />
  );
}
export function OverviewPage() {
  const auth = useAuth();
  const [from, setFrom] = useState(
      new Date(Date.now() - 150 * 86400000).toISOString().slice(0, 10),
    ),
    [to, setTo] = useState(today());
  const query = useQuery({
    queryKey: ["dashboard", auth.orgId, from, to],
    queryFn: () =>
      api<DashboardData>(
        `/orgs/${auth.orgId}/dashboard${queryString({ from, to })}`,
      ),
  });
  const data = query.data;
  const name = auth.data?.user.name.split(" ")[0] || "there";
  const hasFinance = auth.can("finance.read");
  return (
    <>
      <PageHeader
        eyebrow={auth.membership?.organization_name || "YOUR WORKSPACE"}
        title={`Good to see you, ${name}.`}
        description="Here’s the bigger picture. Let’s make today a good one."
        actions={
          <>
            <DateRange from={from} to={to} onFrom={setFrom} onTo={setTo} />
            {auth.can("projects.write") && (
              <Link to="/workspace/projects" className="button button-primary">
                <Plus size={17} />
                Create a project
              </Link>
            )}
          </>
        }
      />
      {query.isPending ? (
        <Loading rows={8} />
      ) : query.error ? (
        <ErrorState error={query.error} retry={() => query.refetch()} />
      ) : (
        data && (
          <>
            <div className="kpi-grid">
              {[
                {
                  label: "Customers",
                  value: data.metrics.customers,
                  icon: Users,
                  to: "/workspace/customers",
                  note: "Connected relationships",
                },
                {
                  label: "Active projects",
                  value: data.metrics.active_projects,
                  icon: FolderKanban,
                  to: "/workspace/projects",
                  note: "Moving toward delivery",
                },
                {
                  label: "Tasks to complete",
                  value: data.metrics.pending_tasks,
                  icon: CheckCircle2,
                  to: "/workspace/tasks",
                  note: `${data.metrics.completed_tasks} completed`,
                },
                {
                  label: hasFinance
                    ? "Revenue received"
                    : "Open service requests",
                  value: hasFinance
                    ? money(data.metrics.revenue, data.organization.currency)
                    : data.metrics.open_requests,
                  icon: hasFinance ? CircleDollarSign : Workflow,
                  to: hasFinance
                    ? "/workspace/finance"
                    : "/workspace/services?tab=requests",
                  note: hasFinance
                    ? `Recorded in ${data.organization.currency}`
                    : "Ready for the next step",
                },
              ].map(({ label: title, value, icon: Icon, to, note }) => (
                <Link className="kpi-card" key={title} to={to}>
                  <div>
                    <span>{title}</span>
                    <span className="kpi-icon">
                      <Icon size={18} />
                    </span>
                  </div>
                  <strong>{value === undefined ? "—" : value}</strong>
                  <footer>
                    {note}
                    <ArrowUpRight size={14} />
                  </footer>
                </Link>
              ))}
            </div>
            <div className="dashboard-main-grid">
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>
                      {hasFinance ? "Business performance" : "Work, in motion"}
                    </h2>
                    <p>
                      {hasFinance
                        ? "Cash received and expenses in your reporting currency."
                        : "A connected view of the work happening in your team."}
                    </p>
                  </div>
                  {hasFinance && (
                    <div className="inline-legend">
                      <span>
                        <i className="teal-dot" />
                        Revenue
                      </span>
                      <span>
                        <i />
                        Expenses
                      </span>
                    </div>
                  )}
                </div>
                {hasFinance ? (
                  <RevenueChart
                    data={data.revenue_trend || []}
                    currency={data.organization.currency}
                  />
                ) : (
                  <div className="operational-summary">
                    <div>
                      <FolderKanban size={26} />
                      <strong>{data.metrics.active_projects}</strong>
                      <span>Active projects</span>
                    </div>
                    <div>
                      <CheckCircle2 size={26} />
                      <strong>{data.metrics.completed_tasks}</strong>
                      <span>Completed tasks</span>
                    </div>
                    <div>
                      <Clock3 size={26} />
                      <strong>{data.metrics.pending_tasks}</strong>
                      <span>Pending tasks</span>
                    </div>
                  </div>
                )}
              </section>
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>Project health</h2>
                    <p>Every stage, at a glance.</p>
                  </div>
                  <Link
                    to="/workspace/projects"
                    className="icon-button"
                    aria-label="View projects"
                  >
                    <ArrowUpRight size={17} />
                  </Link>
                </div>
                <StatusChart data={data.project_status || []} />
              </section>
            </div>
            <div className="dashboard-lower-grid">
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Coming up next</h2>
                    <p>Keep your commitments in sight.</p>
                  </div>
                  <Link to="/workspace/tasks" className="text-link">
                    All tasks
                    <ChevronRight size={15} />
                  </Link>
                </div>
                {data.upcoming_tasks?.length ? (
                  <div className="upcoming-list">
                    {data.upcoming_tasks.map((t) => (
                      <Link key={t.id} to={`/workspace/tasks?focus=${t.id}`}>
                        <span className="task-check">
                          <CheckCircle2 size={18} />
                        </span>
                        <div>
                          <strong>{text(t.title)}</strong>
                          <small>
                            {text(t.project_name, "Workspace task")}
                          </small>
                        </div>
                        <Badge>{text(t.priority, "medium")}</Badge>
                        <span
                          className={
                            String(t.due_date) < today() ? "overdue-text" : ""
                          }
                        >
                          {date(t.due_date)}
                        </span>
                        <ChevronRight size={15} />
                      </Link>
                    ))}
                  </div>
                ) : (
                  <Empty
                    title="A little breathing room"
                    description="Upcoming task deadlines will appear here."
                    action={
                      <Link to="/workspace/tasks" className="text-link">
                        Plan your next task
                        <ArrowRight size={15} />
                      </Link>
                    }
                  />
                )}
              </section>
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Recent activity</h2>
                    <p>The latest across your workspace.</p>
                  </div>
                </div>
                {data.recent_activity?.length ? (
                  <div className="activity-list">
                    {data.recent_activity.slice(0, 7).map((a) => (
                      <div key={a.id}>
                        <span className="activity-dot" />
                        <div>
                          <p>{label(a.action).replaceAll(".", " · ")}</p>
                          <small>{relativeDate(a.created_at)}</small>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty
                    title="Your story starts here"
                    description="Workspace activity will appear as your team gets to work."
                  />
                )}
              </section>
            </div>
            {auth.can("ai.use") && (
              <div className="ai-nudge">
                <span className="ai-nudge-icon">
                  <Sparkles size={24} />
                </span>
                <div>
                  <strong>A little clarity, on demand.</strong>
                  <p>
                    Ask Maya AI to summarize your projects or help plan your
                    next steps.
                  </p>
                </div>
                <Link className="button button-secondary" to="/workspace/ai">
                  Open Maya AI
                  <ArrowRight size={16} />
                </Link>
              </div>
            )}
          </>
        )
      )}
    </>
  );
}
interface ReportsData {
  from: string;
  to: string;
  currency: string;
  has_finance: boolean;
  basis: string;
  metrics: Record<string, number | string>;
  revenue_trend: { month: string; revenue: string; expenses: string }[];
  customer_acquisition: { month: string; customers: number }[];
  project_status: { name: string; value: number }[];
  task_status: { name: string; value: number }[];
  service_performance: { name: string; value: number }[];
  employee_productivity: { name: string; completed_tasks: number }[];
  agent_referrals: { name: string; referrals: number }[];
  outstanding_invoices: RecordRow[];
}
export function ReportsPage() {
  const auth = useAuth(),
    toast = useToast();
  const [from, setFrom] = useState(
      new Date(Date.now() - 150 * 86400000).toISOString().slice(0, 10),
    ),
    [to, setTo] = useState(today()),
    [busy, setBusy] = useState("");
  const query = useQuery({
    queryKey: ["reports", auth.orgId, from, to],
    queryFn: () =>
      api<ReportsData>(
        `/orgs/${auth.orgId}/reports${queryString({ from, to })}`,
      ),
  });
  const data = query.data;
  async function exportReport(format: string) {
    setBusy(format);
    try {
      await download(
        `/orgs/${auth.orgId}/reports/export${queryString({ format, from, to })}`,
        `mayaflow-business-report.${format}`,
      );
      toast("Your report is ready.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="BUSINESS INTELLIGENCE"
        title="Clarity you can act on."
        description="A measured view of customer growth, delivery, and business performance."
        actions={
          <>
            <Button
              variant="secondary"
              busy={busy === "csv"}
              onClick={() => exportReport("csv")}
            >
              <Download size={16} />
              CSV
            </Button>
            <Button
              variant="secondary"
              busy={busy === "pdf"}
              onClick={() => exportReport("pdf")}
            >
              <Download size={16} />
              PDF report
            </Button>
          </>
        }
      />
      <div className="report-filter-bar">
        <DateRange from={from} to={to} onFrom={setFrom} onTo={setTo} />
        <span>Reporting period</span>
      </div>
      {query.isPending ? (
        <Loading rows={8} />
      ) : query.error ? (
        <ErrorState error={query.error} retry={() => query.refetch()} />
      ) : (
        data && (
          <>
            <div className="kpi-grid">
              {Object.entries(data.metrics)
                .slice(0, 8)
                .map(([key, value]) => (
                  <div className="kpi-card" key={key}>
                    <div>
                      <span>{label(key)}</span>
                      <BarChartIcon />
                    </div>
                    <strong>
                      {[
                        "revenue",
                        "expenses",
                        "net_cash",
                        "outstanding",
                      ].includes(key)
                        ? money(value, data.currency)
                        : key.includes("rate")
                          ? `${value}%`
                          : value}
                    </strong>
                    <footer>Within your selected period</footer>
                  </div>
                ))}
            </div>
            <div className="dashboard-main-grid">
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>
                      {data.has_finance
                        ? "Revenue & expenses"
                        : "Customer acquisition"}
                    </h2>
                    <p>
                      {data.has_finance
                        ? `Reporting currency: ${data.currency}`
                        : "Customer records created by month."}
                    </p>
                  </div>
                </div>
                {data.has_finance ? (
                  <RevenueChart
                    data={data.revenue_trend}
                    currency={data.currency}
                  />
                ) : (
                  <SmallBarChart
                    data={data.customer_acquisition}
                    xKey="month"
                    valueKey="customers"
                  />
                )}
              </section>
              <section className="panel chart-panel">
                <div className="panel-heading">
                  <h2>Project performance</h2>
                </div>
                <StatusChart data={data.project_status} />
              </section>
            </div>
            <div className="three-grid report-secondary">
              {[
                {
                  title: "Task completion",
                  rows: data.task_status,
                  key: "value",
                  name: "name",
                },
                {
                  title: "Service requests",
                  rows: data.service_performance,
                  key: "value",
                  name: "name",
                },
                {
                  title: "Team delivery",
                  rows: data.employee_productivity,
                  key: "completed_tasks",
                  name: "name",
                },
              ].map(({ title, rows, key, name }) => (
                <section className="panel" key={title}>
                  <div className="panel-heading">
                    <h2>{title}</h2>
                  </div>
                  <SmallBarChart data={rows} xKey={name} valueKey={key} />
                </section>
              ))}
            </div>
            {data.outstanding_invoices?.length > 0 && (
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Outstanding invoices</h2>
                    <p>Open balances across your customers.</p>
                  </div>
                  <Link to="/workspace/finance" className="text-link">
                    View all
                    <ArrowRight size={15} />
                  </Link>
                </div>
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Invoice</th>
                        <th>Customer</th>
                        <th>Due date</th>
                        <th>Outstanding</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.outstanding_invoices.map((i) => (
                        <tr key={i.id}>
                          <td>{text(i.number, i.title as string)}</td>
                          <td>{text(i.customer_name)}</td>
                          <td>{date(i.due_date)}</td>
                          <td>
                            {money(
                              number(i.total) - number(i.paid_amount),
                              text(i.currency),
                            )}
                          </td>
                          <td>
                            <Badge>{text(i.status)}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
            <p className="report-basis">{data.basis}</p>
          </>
        )
      )}
    </>
  );
}
function BarChartIcon() {
  return <ArrowUpRight size={16} className="muted" />;
}
function SmallBarChart({
  data,
  xKey,
  valueKey,
}: {
  data: unknown[];
  xKey: string;
  valueKey: string;
}) {
  return data.length ? (
    <div className="chart-container">
      <ResponsiveContainer width="100%" height={240}>
        <BarChart
          data={data}
          margin={{ top: 15, right: 18, left: 0, bottom: 8 }}
        >
          <CartesianGrid
            vertical={false}
            strokeDasharray="3 4"
            stroke="var(--line)"
          />
          <XAxis
            dataKey={xKey}
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 10 }}
            tickFormatter={(v) => label(v)}
          />
          <YAxis
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 10 }}
            allowDecimals={false}
          />
          <Tooltip
            contentStyle={{
              background: "var(--panel)",
              border: "1px solid var(--line)",
              fontSize: 12,
            }}
          />
          <Bar
            dataKey={valueKey}
            fill="#00aa91"
            radius={[4, 4, 0, 0]}
            maxBarSize={40}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  ) : (
    <Empty
      title="No activity in this period"
      description="Try a different date range."
    />
  );
}
