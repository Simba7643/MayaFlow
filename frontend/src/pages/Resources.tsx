import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowUpRight,
  CalendarDays,
  Check,
  CheckCircle2,
  Circle,
  Columns3,
  Download,
  GripVertical,
  LayoutList,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  Upload,
} from "lucide-react";
import {
  api,
  download,
  listItems,
  patch,
  post,
  queryString,
  remove,
} from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import {
  date,
  defaultCurrency,
  initials,
  label,
  money,
  number,
  relativeDate,
  saveCsv,
  text,
  today,
} from "../lib/format";
import { resources } from "../lib/resources";
import type { ResourceConfig } from "../lib/resources";
import { useAuth } from "../contexts/AuthContext";
import {
  Badge,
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
import {
  CustomerContacts,
  InviteCustomer,
  ProjectTeam,
} from "../components/RelationshipDetails";
import { DocumentsPage } from "./Documents";
export function ResourcePage({
  resource,
  embedded = false,
}: {
  resource: string;
  embedded?: boolean;
}) {
  const config = resources[resource],
    auth = useAuth(),
    client = useQueryClient(),
    toast = useToast(),
    [params, setParams] = useSearchParams();
  const [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [page, setPage] = useState(1),
    [sort, setSort] = useState("created_at"),
    [order, setOrder] = useState("desc");
  const [view, setView] = useState("list"),
    [editing, setEditing] = useState<RecordRow | null | undefined>(undefined),
    [detail, setDetail] = useState<string | undefined>(
      params.get("focus") || undefined,
    ),
    [archive, setArchive] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false),
    [exporting, setExporting] = useState(false),
    [importOpen, setImportOpen] = useState(false);
  const pageSize = view === "list" ? 20 : 100;
  const base = `/orgs/${auth.orgId}/${resource}`;
  const query = useQuery({
    queryKey: [
      "resource",
      auth.orgId,
      resource,
      q,
      status,
      page,
      sort,
      order,
      pageSize,
    ],
    queryFn: () =>
      api<Collection<RecordRow>>(
        base +
          queryString({ q, status, page, page_size: pageSize, sort, order }),
      ),
  });
  const rows = listItems(query.data);
  const writable = auth.can(`${config.permission}.write`);
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["resource", auth.orgId] });
    await client.invalidateQueries({ queryKey: ["dashboard", auth.orgId] });
    await client.invalidateQueries({ queryKey: ["related", auth.orgId] });
  };
  useEffect(() => {
    setPage(1);
  }, [q, status, view]);
  useEffect(() => {
    if (params.get("focus")) setDetail(params.get("focus")!);
  }, [params]);
  const columns = useMemo(
    () =>
      config.columns.map((key) => ({
        key,
        sortable: ([
          "customers",
          "projects",
          "tasks",
          "services",
          "service-requests",
        ].includes(resource)
          ? [
              "name",
              "title",
              "status",
              "created_at",
              "updated_at",
              "due_date",
              "priority",
              "price",
              "progress",
              "company",
              "email",
            ]
          : [
              "name",
              "title",
              "email",
              "number",
              "status",
              "amount",
              "total",
              "created_at",
              "due_date",
              "expense_date",
            ]
        ).includes(key),
        label: config.fields.find((f) => f.key === key)?.label || label(key),
        render: (row: RecordRow) => renderValue(key, row, config),
      })),
    [config, resource],
  );
  async function exportRows() {
    setExporting(true);
    try {
      if (resource === "customers") {
        await download(base + "/export", "mayaflow-customers.csv");
      } else {
        let all: RecordRow[] = [];
        let p = 1,
          total = Infinity;
        while (all.length < total) {
          const res = await api<Collection<RecordRow>>(
            base +
              queryString({ q, status, page: p, page_size: 100, sort, order }),
          );
          all = all.concat(listItems(res));
          total = res.total;
          if (!res.items.length) break;
          p++;
        }
        saveCsv(all, `mayaflow-${resource}.csv`);
      }
      toast("Export downloaded.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setExporting(false);
    }
  }
  const move = async (row: RecordRow, newStatus: string) => {
    try {
      await patch(`${base}/${row.id}`, { status: newStatus });
      await refresh();
      toast(
        `${label(config.singular)} moved to ${label(newStatus).toLowerCase()}.`,
      );
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <section
      className={
        embedded ? "resource-section resource-embedded" : "resource-section"
      }
    >
      {!embedded && (
        <PageHeader
          eyebrow="CONNECTED WORKSPACE"
          title={config.title}
          description={config.description}
          actions={
            <>
              {resource === "customers" && writable && (
                <Button variant="secondary" onClick={() => setImportOpen(true)}>
                  <Upload size={16} />
                  Import
                </Button>
              )}
              <Button variant="secondary" busy={exporting} onClick={exportRows}>
                <Download size={16} />
                Export
              </Button>
              {writable && (
                <Button onClick={() => setEditing(null)}>
                  <Plus size={17} />
                  New {config.singular}
                </Button>
              )}
            </>
          }
        />
      )}
      <div className="panel resource-panel">
        <div className="table-toolbar">
          <SearchInput
            value={q}
            onChange={setQ}
            placeholder={`Search ${config.title.toLowerCase()}…`}
          />
          <div className="table-toolbar-actions">
            {config.statuses && (
              <select
                className="filter-select"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                aria-label="Filter by status"
              >
                <option value="">All statuses</option>
                {config.statuses.map((s) => (
                  <option value={s} key={s}>
                    {label(s)}
                  </option>
                ))}
              </select>
            )}
            {["projects", "tasks"].includes(resource) && (
              <div className="view-toggle" aria-label="View">
                <button
                  aria-label="List view"
                  title="List view"
                  className={view === "list" ? "active" : ""}
                  onClick={() => setView("list")}
                >
                  <LayoutList size={17} />
                </button>
                <button
                  aria-label="Kanban view"
                  title="Kanban view"
                  className={view === "board" ? "active" : ""}
                  onClick={() => setView("board")}
                >
                  <Columns3 size={17} />
                </button>
                <button
                  aria-label="Calendar view"
                  title="Calendar view"
                  className={view === "calendar" ? "active" : ""}
                  onClick={() => setView("calendar")}
                >
                  <CalendarDays size={17} />
                </button>
                {resource === "projects" && (
                  <button
                    aria-label="Timeline view"
                    title="Timeline view"
                    className={view === "timeline" ? "active" : ""}
                    onClick={() => setView("timeline")}
                  >
                    <GripVertical size={17} />
                  </button>
                )}
              </div>
            )}
            {embedded && (
              <>
                <Button
                  variant="secondary"
                  busy={exporting}
                  onClick={exportRows}
                >
                  <Download size={15} />
                  Export
                </Button>
                {writable && (
                  <Button onClick={() => setEditing(null)}>
                    <Plus size={16} />
                    New {config.singular}
                  </Button>
                )}
              </>
            )}
          </div>
        </div>
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} retry={() => query.refetch()} />
        ) : (
          <>
            {view === "list" ? (
              <DataTable
                rows={rows}
                columns={columns}
                onRow={(row) => setDetail(row.id)}
                sort={sort}
                order={order}
                onSort={(key) => {
                  setSort(key);
                  setOrder(sort === key && order === "asc" ? "desc" : "asc");
                }}
                actions={(row) => (
                  <>
                    {writable &&
                      !(
                        resource === "commissions" && row.status !== "pending"
                      ) &&
                      !(
                        resource === "quotations" &&
                        ["approved", "rejected"].includes(text(row.status))
                      ) && (
                        <>
                          <button
                            className="icon-button"
                            aria-label={`Edit ${text(row[config.nameKey || "name"], config.singular)}`}
                            onClick={() => setEditing(row)}
                          >
                            <Pencil size={15} />
                          </button>
                          <button
                            className="icon-button"
                            aria-label={`Archive ${text(row[config.nameKey || "name"], config.singular)}`}
                            onClick={() => setArchive(row)}
                          >
                            <Archive size={15} />
                          </button>
                        </>
                      )}
                  </>
                )}
              />
            ) : view === "board" ? (
              <Kanban
                rows={rows}
                config={config}
                onOpen={(r) => setDetail(r.id)}
                onMove={move}
                writable={writable}
              />
            ) : view === "calendar" ? (
              <CalendarView rows={rows} onOpen={(r) => setDetail(r.id)} />
            ) : (
              <Timeline rows={rows} onOpen={(r) => setDetail(r.id)} />
            )}
            <Pagination
              page={page}
              total={query.data?.total || 0}
              pageSize={pageSize}
              onChange={setPage}
            />
            {view !== "list" && (query.data?.total || 0) > pageSize && (
              <div className="view-page-notice">
                This view shows the current filtered page. Use pagination to
                explore all {query.data?.total} records.
              </div>
            )}
          </>
        )}
      </div>
      {editing !== undefined && (
        <EntityForm
          title={`${editing ? "Edit" : "New"} ${config.singular}`}
          fields={config.fields}
          initial={editing || { currency: defaultCurrency() }}
          onClose={() => setEditing(undefined)}
          onSave={async (body) => {
            if (editing) await patch(`${base}/${editing.id}`, body);
            else await post(base, body);
            await refresh();
            toast(
              `${label(config.singular)} ${editing ? "updated" : "created"}.`,
            );
          }}
          submitLabel={editing ? "Save changes" : `Create ${config.singular}`}
        />
      )}{" "}
      {detail && (
        <RecordDetail
          resource={resource}
          id={detail}
          onClose={() => {
            setDetail(undefined);
            if (params.has("focus")) {
              params.delete("focus");
              setParams(params);
            }
          }}
          onEdit={(row) => {
            setDetail(undefined);
            setEditing(row);
          }}
          onRefresh={refresh}
        />
      )}{" "}
      {archive && (
        <Confirm
          title={`Archive this ${config.singular}?`}
          description="This record will be removed from active views. Related records and history are retained according to the application's retention policy."
          busy={busy}
          onClose={() => setArchive(null)}
          onConfirm={async () => {
            setBusy(true);
            try {
              await remove(`${base}/${archive.id}`);
              await refresh();
              setArchive(null);
              toast(`${label(config.singular)} archived.`);
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        />
      )}{" "}
      {importOpen && (
        <ImportCustomers
          onClose={() => setImportOpen(false)}
          onComplete={refresh}
        />
      )}
    </section>
  );
}
function renderValue(key: string, row: RecordRow, config: ResourceConfig) {
  const v = row[key];
  if (["name", "title"].includes(key))
    return (
      <div className="name-cell">
        {config.key === "customers" || config.key === "agents" ? (
          <span className="avatar avatar-table">{initials(text(v, ""))}</span>
        ) : (
          <span className={`record-symbol ${config.key}`}>
            {config.key === "tasks" ? <Check size={14} /> : <span />}
          </span>
        )}
        <span>
          <strong>{text(v)}</strong>
          {row.email && key === "name" ? (
            <small>{text(row.company || row.email, "")}</small>
          ) : null}
        </span>
      </div>
    );
  if (key === "status" || key === "priority")
    return (
      <Badge
        tone={
          key === "priority"
            ? v === "urgent"
              ? "danger"
              : v === "high"
                ? "warning"
                : "neutral"
            : undefined
        }
      >
        {text(v)}
      </Badge>
    );
  if (key === "progress")
    return (
      <div className="table-progress">
        <div>
          <i style={{ width: `${number(v)}%` }} />
        </div>
        <span>{number(v)}%</span>
      </div>
    );
  if (["price", "amount", "budget", "total"].includes(key))
    return (
      <strong className="tabular">
        {money(v, typeof row.currency === "string" ? row.currency : undefined)}
      </strong>
    );
  if (key.includes("date") || key.endsWith("_at") || key === "valid_until")
    return (
      <span
        className={
          key === "due_date" &&
          v &&
          String(v) < today() &&
          !["done", "completed"].includes(text(row.status))
            ? "overdue-text"
            : ""
        }
      >
        {date(v)}
      </span>
    );
  if (key.startsWith("is_"))
    return <Badge tone={v ? "success" : "neutral"}>{v ? "Yes" : "No"}</Badge>;
  if (key.endsWith("_id"))
    return (
      <span>
        {text(
          row[key.replace("_id", "_name")],
          v ? "Assigned" : "Not assigned",
        )}
      </span>
    );
  if (key === "commission_rate") return `${number(v)}%`;
  if (key === "referral_code")
    return <code className="small-code">{text(v)}</code>;
  return text(v);
}
function Kanban({
  rows,
  config,
  onOpen,
  onMove,
  writable,
}: {
  rows: RecordRow[];
  config: ResourceConfig;
  onOpen: (r: RecordRow) => void;
  onMove: (r: RecordRow, status: string) => void;
  writable: boolean;
}) {
  const [dragId, setDragId] = useState("");
  return (
    <div className="kanban-board">
      {config.statuses?.map((status) => {
        const cards = rows.filter((r) => r.status === status);
        return (
          <div
            className="kanban-column"
            key={status}
            onDragOver={(e) => {
              if (writable) e.preventDefault();
            }}
            onDrop={(e) => {
              e.preventDefault();
              const row = rows.find(
                (r) =>
                  r.id === (e.dataTransfer.getData("text/plain") || dragId),
              );
              if (row && row.status !== status) onMove(row, status);
              setDragId("");
            }}
          >
            <h3>
              <i className={`status-dot status-${status}`} />
              {label(status)}
              <span>{cards.length}</span>
            </h3>
            <div className="kanban-cards">
              {cards.map((r) => (
                <article
                  key={r.id}
                  className="kanban-card"
                  draggable={writable}
                  onDragStart={(e) => {
                    e.dataTransfer.setData("text/plain", r.id);
                    setDragId(r.id);
                  }}
                >
                  <div>
                    <Badge>{text(r.priority, "medium")}</Badge>
                    {writable && <GripVertical size={15} className="muted" />}
                  </div>
                  <button
                    className="kanban-card-title"
                    onClick={() => onOpen(r)}
                  >
                    {text(r.name || r.title)}
                  </button>
                  {!!r.description && <p>{text(r.description)}</p>}
                  {config.key === "projects" && (
                    <div className="table-progress">
                      <div>
                        <i style={{ width: `${number(r.progress)}%` }} />
                      </div>
                      <span>{number(r.progress)}%</span>
                    </div>
                  )}
                  <footer>
                    <span>
                      <CalendarDays size={13} />
                      {r.due_date ? date(r.due_date) : "No deadline"}
                    </span>
                    {writable && (
                      <select
                        aria-label={`Move ${text(r.name || r.title)} to status`}
                        value={status}
                        onChange={(e) => onMove(r, e.target.value)}
                      >
                        {config.statuses?.map((s) => (
                          <option key={s} value={s}>
                            {label(s)}
                          </option>
                        ))}
                      </select>
                    )}
                  </footer>
                </article>
              ))}
            </div>
            {!cards.length && (
              <p className="kanban-empty">
                {writable ? "Drop work here" : "No work in this stage"}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
function CalendarView({
  rows,
  onOpen,
}: {
  rows: RecordRow[];
  onOpen: (r: RecordRow) => void;
}) {
  const [month, setMonth] = useState(() =>
    new Date().toISOString().slice(0, 7),
  );
  const [year, m] = month.split("-").map(Number);
  const offset = new Date(year, m - 1, 1).getDay(),
    days = new Date(year, m, 0).getDate();
  return (
    <div className="calendar-view">
      <div className="calendar-toolbar">
        <h3>Deadlines at a glance</h3>
        <input
          type="month"
          aria-label="Calendar month"
          value={month}
          onChange={(e) => setMonth(e.target.value)}
        />
      </div>
      <div className="calendar-grid">
        {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
          <div className="calendar-day-label" key={d}>
            {d}
          </div>
        ))}
        {Array.from({ length: offset }, (_, i) => (
          <div key={`blank-${i}`} className="calendar-cell calendar-muted" />
        ))}
        {Array.from({ length: days }, (_, i) => {
          const key = `${month}-${String(i + 1).padStart(2, "0")}`;
          return (
            <div
              key={key}
              className={`calendar-cell ${key === today() ? "calendar-today" : ""}`}
            >
              <span>{i + 1}</span>
              {rows
                .filter((r) => String(r.due_date || "").slice(0, 10) === key)
                .map((r) => (
                  <button key={r.id} onClick={() => onOpen(r)}>
                    {text(r.name || r.title)}
                  </button>
                ))}
            </div>
          );
        })}
      </div>
      <p className="muted calendar-note">
        {rows.filter((r) => !r.due_date).length} records on this page have no
        deadline. Open a record to add one.
      </p>
    </div>
  );
}
function Timeline({
  rows,
  onOpen,
}: {
  rows: RecordRow[];
  onOpen: (r: RecordRow) => void;
}) {
  const dates = rows.flatMap((r) =>
    [r.start_date, r.due_date]
      .filter(Boolean)
      .map((v) => new Date(String(v)).getTime()),
  );
  const min = dates.length ? Math.min(...dates) : Date.now(),
    max = dates.length ? Math.max(...dates) : Date.now() + 30 * 86400000;
  const span = Math.max(86400000, max - min);
  return (
    <div className="timeline-view">
      <div className="timeline-labels">
        <span>{date(new Date(min).toISOString())}</span>
        <span>{date(new Date(max).toISOString())}</span>
      </div>
      {rows.length ? (
        rows.map((r) => {
          const start = r.start_date
              ? new Date(String(r.start_date)).getTime()
              : min,
            end = r.due_date
              ? new Date(String(r.due_date)).getTime()
              : start + 86400000;
          return (
            <div className="timeline-row" key={r.id}>
              <button onClick={() => onOpen(r)}>{text(r.name)}</button>
              <div className="timeline-track">
                {r.start_date || r.due_date ? (
                  <button
                    className={`timeline-bar status-${r.status}`}
                    style={{
                      left: `${Math.min(95, ((start - min) / span) * 95)}%`,
                      width: `${Math.max(5, ((end - start) / span) * 95)}%`,
                    }}
                    onClick={() => onOpen(r)}
                    title={`${text(r.name)}: ${date(r.start_date)} – ${date(r.due_date)}`}
                  >
                    <span>{number(r.progress)}%</span>
                  </button>
                ) : (
                  <span className="muted">No dates scheduled</span>
                )}
              </div>
            </div>
          );
        })
      ) : (
        <Empty />
      )}
    </div>
  );
}
function RecordDetail({
  resource,
  id,
  onClose,
  onEdit,
  onRefresh,
}: {
  resource: string;
  id: string;
  onClose: () => void;
  onEdit: (r: RecordRow) => void;
  onRefresh: () => Promise<void>;
}) {
  const config = resources[resource],
    auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const [payout, setPayout] = useState(false);
  const query = useQuery({
    queryKey: ["record", auth.orgId, resource, id],
    queryFn: () => api<RecordRow>(`/orgs/${auth.orgId}/${resource}/${id}`),
  });
  const row = query.data;
  const writable = auth.can(`${config.permission}.write`);
  const entityType = {
    projects: "project",
    tasks: "task",
    "service-requests": "request",
    customers: "customer",
  }[resource];
  return (
    <Modal
      title={
        row
          ? text(row.name || row.title, `${label(config.singular)} details`)
          : `${label(config.singular)} details`
      }
      onClose={onClose}
      wide
    >
      <div className="modal-body">
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          row && (
            <>
              <div className="detail-heading">
                {row.status ? <Badge>{text(row.status)}</Badge> : <span />}
                {writable &&
                  !(resource === "commissions" && row.status !== "pending") &&
                  !(
                    resource === "quotations" &&
                    ["approved", "rejected"].includes(text(row.status))
                  ) && (
                    <Button variant="secondary" onClick={() => onEdit(row)}>
                      <Pencil size={14} />
                      Edit {config.singular}
                    </Button>
                  )}
              </div>
              <dl className="details-grid">
                {config.fields
                  .filter(
                    (f) =>
                      row[f.key] !== undefined &&
                      row[f.key] !== null &&
                      row[f.key] !== "",
                  )
                  .map((f) => (
                    <div className={f.wide ? "wide" : ""} key={f.key}>
                      <dt>{f.label}</dt>
                      <dd>
                        {f.type === "checkbox"
                          ? row[f.key]
                            ? "Yes"
                            : "No"
                          : f.type === "date"
                            ? date(row[f.key])
                            : f.type === "money"
                              ? money(
                                  row[f.key],
                                  typeof row.currency === "string"
                                    ? row.currency
                                    : undefined,
                                )
                              : f.type === "relation"
                                ? text(
                                    row[f.key.replace("_id", "_name")],
                                    row[f.key]
                                      ? "Linked record"
                                      : "Not assigned",
                                  )
                                : text(row[f.key])}
                      </dd>
                    </div>
                  ))}
              </dl>
              <div className="record-meta">
                Created {date(row.created_at)} · Updated{" "}
                {relativeDate(row.updated_at)}
              </div>
              {resource === "commissions" && writable && (
                <div className="detail-actions">
                  {row.status === "pending" && (
                    <Button
                      onClick={async () => {
                        try {
                          await post(
                            `/orgs/${auth.orgId}/commissions/${id}/approve`,
                            {},
                          );
                          await query.refetch();
                          await onRefresh();
                          toast("Commission approved.");
                        } catch (e) {
                          toast((e as Error).message, "error");
                        }
                      }}
                    >
                      Approve commission
                    </Button>
                  )}
                  {row.status === "approved" && (
                    <Button onClick={() => setPayout(true)}>
                      Record completed payout
                    </Button>
                  )}
                  <p className="muted">
                    Payout records document transfers made through your verified
                    payment process. This action does not transfer funds.
                  </p>
                </div>
              )}
              {resource === "agents" && row.referral_code && (
                <div className="notice">
                  <ArrowUpRight size={17} />
                  <span>
                    Referral code: <code>{text(row.referral_code)}</code>
                  </span>
                  <Button
                    variant="ghost"
                    onClick={async () => {
                      await navigator.clipboard.writeText(
                        text(row.referral_code),
                      );
                      toast("Referral code copied.");
                    }}
                  >
                    Copy code
                  </Button>
                </div>
              )}
              {resource === "customers" && (
                <>
                  <InviteCustomer customer={row} />
                  <CustomerContacts customerId={id} />
                </>
              )}
              {resource === "projects" && (
                <>
                  <ProjectTeam projectId={id} />
                  <Milestones projectId={id} />
                </>
              )}{" "}
              {entityType && auth.can("documents.read") && (
                <DocumentsPage entityType={entityType} entityId={id} embedded />
              )}{" "}
              {entityType && <Comments entityType={entityType} entityId={id} />}
            </>
          )
        )}
      </div>
      {payout && (
        <EntityForm
          title="Record an approved payout"
          fields={[
            {
              key: "reference",
              label: "Verified external payment reference",
              required: true,
              help: "Record the reference from your completed bank or payment-provider transfer.",
            },
          ]}
          onClose={() => setPayout(false)}
          onSave={async (body) => {
            await post(`/orgs/${auth.orgId}/commissions/${id}/payouts`, body);
            await query.refetch();
            await onRefresh();
            client.invalidateQueries({ queryKey: ["record"] });
            toast("Payout recorded.");
          }}
        />
      )}
    </Modal>
  );
}
export function Comments({
  entityType,
  entityId,
  portalBase,
}: {
  entityType: string;
  entityId: string;
  portalBase?: string;
}) {
  const auth = useAuth(),
    { orgId } = auth,
    toast = useToast();
  const canPost =
    !!portalBase ||
    auth.can(
      `${({ project: "projects", task: "tasks", request: "services", customer: "customers" } as Record<string, string>)[entityType]}.write`,
    );
  const [body, setBody] = useState(""),
    [visible, setVisible] = useState(false),
    [busy, setBusy] = useState(false);
  const base = portalBase
    ? `${portalBase}/messages`
    : `/orgs/${orgId}/comments`;
  const query = useQuery({
    queryKey: ["comments", portalBase || orgId, entityType, entityId],
    queryFn: () =>
      api<Collection<RecordRow>>(
        base + queryString({ entity_type: entityType, entity_id: entityId }),
      ),
  });
  return (
    <section className="comments-section">
      <h3>
        <MessageSquare size={17} />
        {portalBase ? "Messages" : "Conversation & notes"}
      </h3>
      {query.isPending ? (
        <Loading rows={2} />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : listItems(query.data).length ? (
        <div className="comment-list">
          {listItems(query.data).map((c) => (
            <article key={c.id}>
              <span className="avatar avatar-small">
                {initials(text(c.author_name, "Team member"))}
              </span>
              <div>
                <header>
                  <strong>{text(c.author_name, "Team member")}</strong>
                  <small>{relativeDate(c.created_at)}</small>
                  {!!c.portal_visible && (
                    <Badge tone="neutral">Customer visible</Badge>
                  )}
                </header>
                <p>{text(c.body)}</p>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <p className="muted">Start a conversation about this work.</p>
      )}
      {canPost && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            try {
              await post(base, {
                entity_type: entityType,
                entity_id: entityId,
                body,
                ...(!portalBase ? { portal_visible: visible } : {}),
              });
              setBody("");
              await query.refetch();
              toast("Message added.");
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        >
          <textarea
            required
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Add context, ask a question, or share an update…"
            maxLength={10000}
            aria-label="Message"
          />
          <div>
            {!portalBase && entityType !== "customer" && (
              <label className="checkbox-field">
                <input
                  type="checkbox"
                  checked={visible}
                  onChange={(e) => setVisible(e.target.checked)}
                />
                Visible in the customer portal
              </label>
            )}
            <Button busy={busy} type="submit" disabled={!body.trim()}>
              <Send size={15} />
              Post message
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
function Milestones({ projectId }: { projectId: string }) {
  const auth = useAuth(),
    toast = useToast();
  const [adding, setAdding] = useState(false);
  const base = `/orgs/${auth.orgId}/projects/${projectId}/milestones`;
  const query = useQuery({
    queryKey: ["milestones", auth.orgId, projectId],
    queryFn: () => api<Collection<RecordRow>>(base),
  });
  return (
    <section className="milestones-section">
      <header>
        <h3>Milestones</h3>
        {auth.can("projects.write") && (
          <Button variant="ghost" onClick={() => setAdding(true)}>
            <Plus size={14} />
            Add milestone
          </Button>
        )}
      </header>
      {query.error ? (
        <ErrorState error={query.error} />
      ) : listItems(query.data).length ? (
        listItems(query.data).map((m) => (
          <div className="milestone" key={m.id}>
            <button
              className="icon-button"
              aria-label={`${m.is_completed ? "Reopen" : "Complete"} milestone ${text(m.title)}`}
              disabled={!auth.can("projects.write")}
              onClick={async () => {
                try {
                  await patch(`${base}/${m.id}`, {
                    is_completed: !m.is_completed,
                  });
                  await query.refetch();
                } catch (e) {
                  toast((e as Error).message, "error");
                }
              }}
            >
              {m.is_completed ? (
                <CheckCircle2 className="teal" size={20} />
              ) : (
                <Circle size={20} />
              )}
            </button>
            <span className={m.is_completed ? "completed-text" : ""}>
              {text(m.title)}
            </span>
            <small>{date(m.due_date)}</small>
          </div>
        ))
      ) : (
        <p className="muted">Mark the meaningful moments in your project.</p>
      )}
      {adding && (
        <EntityForm
          title="Add milestone"
          fields={[
            { key: "title", label: "Milestone", required: true },
            { key: "due_date", label: "Due date", type: "date" },
          ]}
          onClose={() => setAdding(false)}
          onSave={async (data) => {
            await post(base, data);
            await query.refetch();
            toast("Milestone added.");
          }}
        />
      )}
    </section>
  );
}
function ImportCustomers({
  onClose,
  onComplete,
}: {
  onClose: () => void;
  onComplete: () => Promise<void>;
}) {
  const { orgId } = useAuth(),
    toast = useToast();
  const [file, setFile] = useState<File | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <Modal title="Import customers from CSV" onClose={onClose}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!file) return;
          setBusy(true);
          setError("");
          try {
            const data = new FormData();
            data.append("file", file);
            const res = await api<{ imported?: number; created?: number }>(
              `/orgs/${orgId}/customers/import`,
              { method: "POST", body: data },
            );
            await onComplete();
            toast(
              `${res.imported ?? res.created ?? "Your"} customers imported.`,
            );
            onClose();
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="modal-body">
          <p>
            Upload a CSV with a <code>name</code> column. Optional columns:
            email, phone, company, kind, category, status, notes.
          </p>
          <p className="muted">
            All rows are validated before the import is saved. Existing records
            are not silently overwritten.
          </p>
          <label className="file-drop">
            <Upload size={28} />
            <span>{file?.name || "Choose a CSV file"}</span>
            <input
              type="file"
              accept=".csv,text/csv"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
        </div>
        <div className="modal-footer">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={busy} disabled={!file}>
            Import customers
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function ServicesPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") || "catalog";
  return (
    <>
      <PageHeader
        eyebrow="SERVICE OPERATIONS"
        title="Great service, from start to finish."
        description="Connect your offerings, incoming requests, and delivery team."
      />
      <div className="tabs">
        <button
          className={tab === "catalog" ? "active" : ""}
          onClick={() => setParams({ tab: "catalog" })}
        >
          Service catalog
        </button>
        <button
          className={tab === "requests" ? "active" : ""}
          onClick={() => setParams({ tab: "requests" })}
        >
          Customer requests
        </button>
      </div>
      <ResourcePage
        key={tab}
        resource={tab === "requests" ? "service-requests" : "services"}
        embedded
      />
    </>
  );
}
export function AgentsPage() {
  const auth = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = ["agents", "referrals", "commissions"].includes(
    params.get("tab") || "",
  )
    ? params.get("tab")!
    : "agents";
  return (
    <>
      <PageHeader
        eyebrow="YOUR BUSINESS NETWORK"
        title="Agents & referrals"
        description="Build relationships that help your business grow."
      />
      <div className="tabs">
        {["agents", "referrals", "commissions"]
          .filter((t) => t !== "commissions" || auth.can("finance.read"))
          .map((t) => (
            <button
              key={t}
              className={t === tab ? "active" : ""}
              onClick={() => setParams({ tab: t })}
            >
              {label(t)}
            </button>
          ))}
      </div>
      <ResourcePage key={tab} resource={tab} embedded />
    </>
  );
}
