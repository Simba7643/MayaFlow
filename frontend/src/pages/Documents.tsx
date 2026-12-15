import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Download, FileText, Sparkles, Upload } from "lucide-react";
import {
  api,
  download,
  listItems,
  post,
  queryString,
  remove,
} from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { date, text } from "../lib/format";
import {
  Badge,
  Button,
  Confirm,
  ErrorState,
  Loading,
  Modal,
  PageHeader,
  Pagination,
  useToast,
} from "../components/UI";
import { DataTable } from "../components/DataTable";
import { RelatedSelect } from "../components/EntityForm";
export function DocumentsPage({
  entityType,
  entityId,
  embedded = false,
}: {
  entityType?: string;
  entityId?: string;
  embedded?: boolean;
}) {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const writable =
    auth.can("documents.write") &&
    (!entityType ||
      auth.can(
        `${({ project: "projects", task: "tasks", request: "services", customer: "customers" } as Record<string, string>)[entityType]}.write`,
      ));
  const [page, setPage] = useState(1),
    [upload, setUpload] = useState(false),
    [archive, setArchive] = useState<RecordRow | null>(null),
    [summary, setSummary] = useState<{ title: string; answer: string } | null>(
      null,
    ),
    [busy, setBusy] = useState("");
  const base = `/orgs/${auth.orgId}/documents`;
  const query = useQuery({
    queryKey: ["documents", auth.orgId, entityType, entityId, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        base +
          queryString({
            entity_type: entityType,
            entity_id: entityId,
            page,
            page_size: 20,
          }),
      ),
  });
  return (
    <>
      {!embedded ? (
        <PageHeader
          eyebrow="SHARED CONTEXT"
          title="Documents"
          description="Keep useful information securely connected to your work."
          actions={
            writable && (
              <Button onClick={() => setUpload(true)}>
                <Upload size={16} />
                Upload document
              </Button>
            )
          }
        />
      ) : (
        <div className="section-subheader">
          <h3>Documents</h3>
          {writable && (
            <Button variant="ghost" onClick={() => setUpload(true)}>
              <Upload size={14} />
              Attach file
            </Button>
          )}
        </div>
      )}
      <div className={embedded ? "" : "panel"}>
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : (
          <>
            <DataTable
              rows={listItems(query.data)}
              columns={[
                {
                  key: "filename",
                  label: "Document",
                  render: (r) => (
                    <div className="name-cell">
                      <span className="file-icon">
                        <FileText size={19} />
                      </span>
                      <span>
                        <strong>{text(r.filename)}</strong>
                        <small>
                          {Math.max(1, Math.round(Number(r.size_bytes) / 1024))}{" "}
                          KB
                        </small>
                      </span>
                    </div>
                  ),
                },
                {
                  key: "entity_type",
                  label: "Linked to",
                  render: (r) => text(r.entity_type, "Workspace"),
                },
                {
                  key: "portal_visible",
                  label: "Access",
                  render: (r) => (
                    <Badge tone={r.portal_visible ? "warning" : "neutral"}>
                      {r.portal_visible ? "Customer visible" : "Internal"}
                    </Badge>
                  ),
                },
                {
                  key: "created_at",
                  label: "Uploaded",
                  render: (r) => date(r.created_at),
                },
              ]}
              actions={(r) => (
                <>
                  <button
                    className="icon-button"
                    aria-label={`Download ${text(r.filename)}`}
                    onClick={async () => {
                      try {
                        await download(
                          `${base}/${r.id}/download`,
                          text(r.filename, "document"),
                        );
                      } catch (e) {
                        toast((e as Error).message, "error");
                      }
                    }}
                  >
                    <Download size={16} />
                  </button>
                  {auth.can("ai.use") &&
                    ["text/plain", "text/csv", "application/pdf"].includes(
                      text(r.content_type),
                    ) && (
                      <button
                        disabled={busy === r.id}
                        className="icon-button"
                        aria-label={`Summarize ${text(r.filename)}`}
                        title="Summarize with Maya AI"
                        onClick={async () => {
                          setBusy(r.id);
                          try {
                            const result = await post<{ answer: string }>(
                              `/orgs/${auth.orgId}/ai/documents/${r.id}/summarize`,
                              {},
                            );
                            setSummary({
                              title: text(r.filename),
                              answer: result.answer,
                            });
                          } catch (e) {
                            toast((e as Error).message, "error");
                          } finally {
                            setBusy("");
                          }
                        }}
                      >
                        <Sparkles size={16} />
                      </button>
                    )}
                  {writable && (
                    <button
                      className="icon-button"
                      aria-label={`Archive ${text(r.filename)}`}
                      onClick={() => setArchive(r)}
                    >
                      <Archive size={16} />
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
          </>
        )}
      </div>
      {!embedded && (
        <p className="report-basis">
          Supported files: PDF, TXT, CSV, PNG, JPEG, and WebP. Default upload
          limit: 10 MiB. Downloads always require authorized access.
        </p>
      )}
      {upload && (
        <DocumentUpload
          entityType={entityType}
          entityId={entityId}
          onClose={() => setUpload(false)}
          onSaved={async () => {
            await client.invalidateQueries({
              queryKey: ["documents", auth.orgId],
            });
            toast("Document uploaded.");
          }}
        />
      )}
      {summary && (
        <Modal
          title={`Maya AI · ${summary.title}`}
          onClose={() => setSummary(null)}
          wide
        >
          <div className="modal-body">
            <div className="notice">
              <Sparkles size={18} />
              <span>
                Review this AI-generated summary against the original document
                before relying on it.
              </span>
            </div>
            <p className="pre-wrap">{summary.answer}</p>
          </div>
        </Modal>
      )}
      {archive && (
        <Confirm
          title="Archive this document?"
          description={`${text(archive.filename)} will be removed from active views and downloads.`}
          onClose={() => setArchive(null)}
          busy={busy === "archive"}
          onConfirm={async () => {
            setBusy("archive");
            try {
              await remove(`${base}/${archive.id}`);
              await query.refetch();
              setArchive(null);
              toast("Document archived.");
            } catch (e) {
              toast((e as Error).message, "error");
            } finally {
              setBusy("");
            }
          }}
        />
      )}
    </>
  );
}
function DocumentUpload({
  entityType,
  entityId,
  onClose,
  onSaved,
}: {
  entityType?: string;
  entityId?: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { orgId } = useAuth();
  const [file, setFile] = useState<File | null>(null),
    [kind, setKind] = useState(entityType || ""),
    [record, setRecord] = useState(entityId || ""),
    [visible, setVisible] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const sources: Record<string, string> = {
    project: "projects",
    task: "tasks",
    request: "service-requests",
    customer: "customers",
  };
  return (
    <Modal title="Upload a document" onClose={onClose}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!file) return;
          setBusy(true);
          setError("");
          try {
            const body = new FormData();
            body.append("file", file);
            if (kind) {
              body.append("entity_type", kind);
              body.append("entity_id", record);
            }
            body.append("portal_visible", String(visible));
            await api(`/orgs/${orgId}/documents`, { method: "POST", body });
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
          <label className="file-drop">
            <Upload size={28} />
            <span>{file?.name || "Choose a file to upload"}</span>
            <small>PDF, TXT, CSV, PNG, JPG, or WebP · up to 10 MiB</small>
            <input
              required
              type="file"
              accept=".pdf,.txt,.csv,.png,.jpg,.jpeg,.webp"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
          {!entityType && (
            <>
              <label className="field">
                Attach to
                <select
                  value={kind}
                  onChange={(e) => {
                    setKind(e.target.value);
                    setRecord("");
                    setVisible(false);
                  }}
                >
                  <option value="">Workspace document</option>
                  <option value="project">Project</option>
                  <option value="task">Task</option>
                  <option value="request">Service request</option>
                  <option value="customer">Customer</option>
                </select>
              </label>
              {kind && (
                <label className="field">
                  Choose the related record
                  <RelatedSelect
                    source={sources[kind]}
                    value={record}
                    onChange={setRecord}
                    required
                  />
                </label>
              )}
            </>
          )}
          {["project", "request", "customer"].includes(kind) && (
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={visible}
                onChange={(e) => setVisible(e.target.checked)}
              />
              <span>
                Make available to the associated customer in their portal
              </span>
            </label>
          )}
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
            Upload document
          </Button>
        </div>
      </form>
    </Modal>
  );
}
