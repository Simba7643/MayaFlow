import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  CreditCard,
  Download,
  FileCheck2,
  FileText,
  Plus,
  Trash2,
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
import { useAuth } from "../contexts/AuthContext";
import { date, defaultCurrency, money, number, text } from "../lib/format";
import {
  Badge,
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
import { EntityForm, RelatedSelect } from "../components/EntityForm";
import { ResourcePage } from "./Resources";
export function FinancePage() {
  const [params, setParams] = useSearchParams();
  const tab = ["invoices", "quotations", "expenses"].includes(
    params.get("tab") || "",
  )
    ? params.get("tab")!
    : "invoices";
  return (
    <>
      <PageHeader
        eyebrow="BUSINESS FINANCE"
        title="The numbers behind your work."
        description="Quotations, invoices, payments, and expenses, clearly connected."
      />
      <div className="tabs">
        {["invoices", "quotations", "expenses"].map((t) => (
          <button
            key={t}
            className={tab === t ? "active" : ""}
            onClick={() => setParams({ tab: t })}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>
      {tab === "invoices" ? (
        <Invoices />
      ) : (
        <ResourcePage resource={tab} key={tab} embedded />
      )}
      <p className="report-basis">
        Operational business finance. Use your statutory accounting system for
        tax filings and formal financial statements.
      </p>
    </>
  );
}
function Invoices() {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [page, setPage] = useState(1),
    [editing, setEditing] = useState<RecordRow | null | undefined>(),
    [selected, setSelected] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ["invoices", auth.orgId, q, status, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/orgs/${auth.orgId}/invoices${queryString({ q, status, page, page_size: 20 })}`,
      ),
  });
  const refresh = () =>
    client.invalidateQueries({ queryKey: ["invoices", auth.orgId] });
  return (
    <>
      <div className="panel">
        <div className="table-toolbar">
          <SearchInput
            value={q}
            onChange={(v) => {
              setQ(v);
              setPage(1);
            }}
            placeholder="Search invoices…"
          />
          <div className="table-toolbar-actions">
            <select
              className="filter-select"
              aria-label="Invoice status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              {["draft", "issued", "partially_paid", "paid"].map((s) => (
                <option key={s} value={s}>
                  {s.charAt(0).toUpperCase() + s.slice(1)}
                </option>
              ))}
            </select>
            {auth.can("finance.write") && (
              <Button onClick={() => setEditing(null)}>
                <Plus size={16} />
                Create invoice
              </Button>
            )}
          </div>
        </div>
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <>
            <DataTable
              rows={listItems(query.data)}
              onRow={(r) => setSelected(r.id)}
              columns={[
                {
                  key: "number",
                  label: "Invoice",
                  render: (r) => (
                    <span className="invoice-name">
                      <FileText size={18} />
                      <span>
                        <strong>{text(r.number, "Draft invoice")}</strong>
                        <small>{text(r.title)}</small>
                      </span>
                    </span>
                  ),
                },
                { key: "customer_name", label: "Customer" },
                {
                  key: "due_date",
                  label: "Due date",
                  render: (r) => date(r.due_date),
                },
                {
                  key: "total",
                  label: "Total",
                  render: (r) => money(r.total, text(r.currency)),
                },
                {
                  key: "balance",
                  label: "Balance",
                  render: (r) =>
                    money(
                      r.balance ?? number(r.total) - number(r.paid_amount),
                      text(r.currency),
                    ),
                },
                {
                  key: "status",
                  label: "Status",
                  render: (r) => <Badge>{text(r.status)}</Badge>,
                },
              ]}
              actions={(r) => (
                <button
                  className="icon-button"
                  aria-label={`Download invoice ${text(r.number, "draft")}`}
                  onClick={async () => {
                    try {
                      await download(
                        `/orgs/${auth.orgId}/invoices/${r.id}/pdf`,
                        `${text(r.number, "invoice")}.pdf`,
                      );
                    } catch (e) {
                      toast((e as Error).message, "error");
                    }
                  }}
                >
                  <Download size={16} />
                </button>
              )}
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
      {editing !== undefined && (
        <InvoiceForm
          initial={editing}
          onClose={() => setEditing(undefined)}
          onSaved={async () => {
            await refresh();
            toast(editing ? "Invoice updated." : "Draft invoice created.");
          }}
        />
      )}
      {selected && (
        <InvoiceDetail
          id={selected}
          onClose={() => setSelected(null)}
          onEdit={(row) => {
            setSelected(null);
            setEditing(row);
          }}
          onChanged={refresh}
        />
      )}
    </>
  );
}
interface InvoiceLine {
  description: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
}
function InvoiceForm({
  initial,
  onClose,
  onSaved,
}: {
  initial: RecordRow | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { orgId } = useAuth();
  const [customer, setCustomer] = useState(text(initial?.customer_id, "")),
    [title, setTitle] = useState(text(initial?.title, "Invoice")),
    [currency, setCurrency] = useState(
      text(initial?.currency, defaultCurrency()),
    ),
    [due, setDue] = useState(text(initial?.due_date, "")),
    [notes, setNotes] = useState(text(initial?.notes, ""));
  const [lines, setLines] = useState<InvoiceLine[]>(() =>
    (
      (initial?.items as Record<string, unknown>[] | undefined) || [
        { description: "", quantity: "1", unit_price: "0.00", tax_rate: "0" },
      ]
    ).map((l) => ({
      description: text(l.description, ""),
      quantity: text(l.quantity, "1"),
      unit_price: text(l.unit_price, "0.00"),
      tax_rate: text(l.tax_rate, "0"),
    })),
  );
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const changeLine = (index: number, key: keyof InvoiceLine, value: string) =>
    setLines((ls) =>
      ls.map((l, i) => (i === index ? { ...l, [key]: value } : l)),
    );
  return (
    <Modal
      title={initial ? "Edit draft invoice" : "Create an invoice"}
      onClose={onClose}
      wide
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            const payload = {
              customer_id: customer,
              title,
              currency: currency.toUpperCase(),
              due_date: due || null,
              notes,
              items: lines,
            };
            if (initial)
              await patch(`/orgs/${orgId}/invoices/${initial.id}`, payload);
            else await post(`/orgs/${orgId}/invoices`, payload);
            await onSaved();
            onClose();
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="modal-body">
          <div className="form-grid">
            <label className="field">
              Customer *
              <RelatedSelect
                source="customers"
                value={customer}
                onChange={setCustomer}
                required
              />
            </label>
            <label className="field">
              Invoice title *
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={200}
              />
            </label>
            <label className="field">
              Currency
              <input
                required
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                pattern="[A-Za-z]{3}"
                maxLength={3}
              />
            </label>
            <label className="field">
              Due date
              <input
                type="date"
                value={due}
                onChange={(e) => setDue(e.target.value)}
              />
            </label>
          </div>
          <h3 className="form-section-heading">Invoice items</h3>
          <div className="invoice-line-header">
            <span>Description</span>
            <span>Quantity</span>
            <span>Unit price</span>
            <span>Tax %</span>
            <span />
          </div>
          {lines.map((line, i) => (
            <div className="invoice-line" key={i}>
              <input
                aria-label={`Item ${i + 1} description`}
                required
                value={line.description}
                onChange={(e) => changeLine(i, "description", e.target.value)}
                placeholder="Service or deliverable"
                maxLength={500}
              />
              <input
                aria-label={`Item ${i + 1} quantity`}
                required
                type="number"
                min="0.001"
                step="0.001"
                value={line.quantity}
                onChange={(e) => changeLine(i, "quantity", e.target.value)}
              />
              <input
                aria-label={`Item ${i + 1} unit price`}
                required
                type="number"
                min="0"
                step="0.01"
                value={line.unit_price}
                onChange={(e) => changeLine(i, "unit_price", e.target.value)}
              />
              <input
                aria-label={`Item ${i + 1} tax rate`}
                required
                type="number"
                min="0"
                max="100"
                step="0.001"
                value={line.tax_rate}
                onChange={(e) => changeLine(i, "tax_rate", e.target.value)}
              />
              <button
                type="button"
                className="icon-button"
                disabled={lines.length === 1}
                aria-label={`Remove item ${i + 1}`}
                onClick={() => setLines((ls) => ls.filter((_, n) => n !== i))}
              >
                <Trash2 size={16} />
              </button>
            </div>
          ))}
          <Button
            variant="ghost"
            type="button"
            onClick={() =>
              setLines((ls) => [
                ...ls,
                {
                  description: "",
                  quantity: "1",
                  unit_price: "0.00",
                  tax_rate: "0",
                },
              ])
            }
          >
            <Plus size={15} />
            Add line item
          </Button>
          <p className="field-help">
            Totals and taxes are calculated by the server using decimal-safe
            arithmetic when the draft is saved.
          </p>
          <label className="field">
            Notes
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              maxLength={10000}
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
          <Button type="submit" busy={busy}>
            Save draft invoice
          </Button>
        </div>
      </form>
    </Modal>
  );
}
function InvoiceDetail({
  id,
  onClose,
  onEdit,
  onChanged,
}: {
  id: string;
  onClose: () => void;
  onEdit: (row: RecordRow) => void;
  onChanged: () => Promise<void>;
}) {
  const auth = useAuth(),
    toast = useToast();
  const [action, setAction] = useState<"issue" | "archive" | "payment" | null>(
      null,
    ),
    [busy, setBusy] = useState(false);
  const base = `/orgs/${auth.orgId}/invoices/${id}`;
  const query = useQuery({
    queryKey: ["invoice", auth.orgId, id],
    queryFn: () => api<RecordRow>(base),
  });
  const row = query.data;
  const items = (row?.items as RecordRow[] | undefined) || [],
    payments = (row?.payments as RecordRow[] | undefined) || [];
  return (
    <Modal title={text(row?.number, "Invoice details")} onClose={onClose} wide>
      <div className="modal-body">
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          row && (
            <>
              <div className="detail-heading">
                <Badge>{text(row.status)}</Badge>
                <div className="page-actions">
                  <Button
                    variant="secondary"
                    onClick={async () => {
                      try {
                        await download(
                          base + "/pdf",
                          `${text(row.number, "invoice")}.pdf`,
                        );
                      } catch (e) {
                        toast((e as Error).message, "error");
                      }
                    }}
                  >
                    <Download size={15} />
                    PDF invoice
                  </Button>
                  {auth.can("finance.write") && row.status === "draft" && (
                    <Button variant="secondary" onClick={() => onEdit(row)}>
                      Edit draft
                    </Button>
                  )}
                </div>
              </div>
              <div className="invoice-detail-title">
                <div>
                  <h2>{text(row.title)}</h2>
                  <p>
                    {text(row.customer_name)}
                    <br />
                    {text(row.customer_email, "")}
                  </p>
                </div>
                <div>
                  <span>Due date</span>
                  <strong>{date(row.due_date)}</strong>
                </div>
              </div>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Description</th>
                      <th>Quantity</th>
                      <th>Unit price</th>
                      <th>Tax</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((l, i) => (
                      <tr key={l.id || i}>
                        <td>{text(l.description)}</td>
                        <td>{text(l.quantity)}</td>
                        <td>{money(l.unit_price, text(row.currency))}</td>
                        <td>{number(l.tax_rate)}%</td>
                        <td>{money(l.total, text(row.currency))}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="invoice-totals">
                <div>
                  <span>Subtotal</span>
                  <strong>{money(row.subtotal, text(row.currency))}</strong>
                </div>
                <div>
                  <span>Tax</span>
                  <strong>{money(row.tax, text(row.currency))}</strong>
                </div>
                <div>
                  <span>Total</span>
                  <strong>{money(row.total, text(row.currency))}</strong>
                </div>
                <div>
                  <span>Payments recorded</span>
                  <strong>{money(row.paid_amount, text(row.currency))}</strong>
                </div>
                <div className="balance">
                  <span>Outstanding balance</span>
                  <strong>
                    {money(
                      row.balance ??
                        number(row.total) - number(row.paid_amount),
                      text(row.currency),
                    )}
                  </strong>
                </div>
              </div>
              {!!row.notes && (
                <p className="muted pre-wrap">{text(row.notes)}</p>
              )}
              <h3>Payment history</h3>
              {payments.length ? (
                <div className="payment-history">
                  {payments.map((p) => (
                    <div key={p.id}>
                      <CreditCard size={18} />
                      <div>
                        <strong>{money(p.amount, text(p.currency))}</strong>
                        <span>
                          {text(p.method).replaceAll("_", " ")} ·{" "}
                          {text(p.reference)}
                        </span>
                      </div>
                      <small>{date(p.created_at)}</small>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  No payments have been recorded for this invoice.
                </p>
              )}
              {auth.can("finance.write") && (
                <div className="detail-actions">
                  {row.status === "draft" ? (
                    <>
                      <Button onClick={() => setAction("issue")}>
                        <FileCheck2 size={16} />
                        Issue invoice
                      </Button>
                      <Button
                        variant="danger"
                        onClick={() => setAction("archive")}
                      >
                        <Archive size={16} />
                        Archive draft
                      </Button>
                    </>
                  ) : (
                    !["paid", "void"].includes(text(row.status)) && (
                      <Button onClick={() => setAction("payment")}>
                        <Plus size={16} />
                        Record received payment
                      </Button>
                    )
                  )}
                </div>
              )}
            </>
          )
        )}
      </div>
      {action === "payment" && row && (
        <EntityForm
          title="Record a received payment"
          fields={[
            {
              key: "amount",
              label: `Received amount (${text(row.currency)})`,
              type: "money",
              required: true,
              min: 0.01,
              default: text(
                row.balance ?? number(row.total) - number(row.paid_amount),
              ),
            },
            {
              key: "method",
              label: "Payment method",
              type: "select",
              options: ["bank_transfer", "cash", "cheque", "external_gateway"],
              default: "bank_transfer",
            },
            {
              key: "reference",
              label: "Verified payment reference",
              required: true,
              wide: true,
              help: "Use the reference from your received bank, cash, or verified gateway payment. This creates an audited manual payment record.",
            },
            { key: "note", label: "Notes", type: "textarea", wide: true },
          ]}
          onClose={() => setAction(null)}
          onSave={async (body) => {
            await post(base + "/payments", body);
            await query.refetch();
            await onChanged();
            toast("Payment recorded.");
          }}
        />
      )}
      {(action === "issue" || action === "archive") && (
        <Confirm
          title={
            action === "issue" ? "Issue this invoice?" : "Archive this draft?"
          }
          description={
            action === "issue"
              ? "The invoice receives a unique number and its customer details and financial lines are finalized. It becomes available to the associated customer."
              : "The draft will be removed from active views. This action does not delete existing customer history."
          }
          busy={busy}
          onClose={() => setAction(null)}
          onConfirm={async () => {
            setBusy(true);
            try {
              if (action === "issue") {
                await post(base + "/issue", {});
                await query.refetch();
              } else {
                await remove(base);
                onClose();
              }
              await onChanged();
              toast(action === "issue" ? "Invoice issued." : "Draft archived.");
              setAction(null);
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy(false);
            }
          }}
        />
      )}
    </Modal>
  );
}
