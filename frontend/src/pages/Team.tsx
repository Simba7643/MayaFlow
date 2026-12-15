import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Mail, Pencil, Plus, ShieldCheck, UserPlus, X } from "lucide-react";
import { api, listItems, patch, post, queryString, remove } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { date, initials, label, text } from "../lib/format";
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
import { EntityForm } from "../components/EntityForm";
export function TeamPage() {
  const auth = useAuth(),
    toast = useToast(),
    [params, setParams] = useSearchParams();
  const tab = params.get("tab") || "people";
  const [q, setQ] = useState(""),
    [page, setPage] = useState(1),
    [invite, setInvite] = useState(false),
    [editing, setEditing] = useState<RecordRow | null>(null),
    [revoke, setRevoke] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false);
  const base = `/orgs/${auth.orgId}`;
  const people = useQuery({
    queryKey: ["members", auth.orgId, q, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `${base}/members${queryString({ q, page, page_size: 20 })}`,
      ),
  });
  const invites = useQuery({
    queryKey: ["invitations", auth.orgId],
    queryFn: () => api<Collection<RecordRow>>(`${base}/invitations`),
    enabled: auth.can("members.write"),
  });
  const roles = useQuery({
    queryKey: ["roles", auth.orgId],
    queryFn: () =>
      api<Collection<RecordRow> & { available_permissions: string[] }>(
        `${base}/roles`,
      ),
    enabled: auth.can("roles.read"),
  });
  const roleNames = listItems(roles.data)
    .map((r) => text(r.name))
    .filter((n) => n !== "owner");
  const roleOptions = roleNames.length
    ? roleNames
    : [
        "admin",
        "manager",
        "employee",
        "finance",
        "sales",
        "support",
        "customer",
        "agent",
      ];
  return (
    <>
      <PageHeader
        eyebrow="PEOPLE & ACCESS"
        title="Good work happens together."
        description="Give everyone a role, a place, and the context to do their best work."
        actions={
          auth.can("members.write") && (
            <Button onClick={() => setInvite(true)}>
              <UserPlus size={17} />
              Invite someone
            </Button>
          )
        }
      />
      <div className="tabs">
        <button
          className={tab === "people" ? "active" : ""}
          onClick={() => setParams({ tab: "people" })}
        >
          People
        </button>
        {auth.can("members.write") && (
          <button
            className={tab === "invitations" ? "active" : ""}
            onClick={() => setParams({ tab: "invitations" })}
          >
            Invitations
            <span>
              {
                listItems(invites.data).filter(
                  (i) => !i.accepted_at && !i.revoked_at,
                ).length
              }
            </span>
          </button>
        )}
        {auth.can("roles.read") && (
          <button
            className={tab === "roles" ? "active" : ""}
            onClick={() => setParams({ tab: "roles" })}
          >
            Roles & permissions
          </button>
        )}
      </div>
      {tab === "roles" ? (
        <RolesPanel />
      ) : (
        <div className="panel">
          {tab === "people" ? (
            <>
              <div className="table-toolbar">
                <SearchInput
                  value={q}
                  onChange={(v) => {
                    setQ(v);
                    setPage(1);
                  }}
                  placeholder="Find a team member…"
                />
                <span className="muted">
                  {people.data?.total || 0} people in this workspace
                </span>
              </div>
              {people.isPending ? (
                <Loading />
              ) : people.error ? (
                <ErrorState error={people.error} />
              ) : (
                <>
                  <DataTable
                    rows={listItems(people.data)}
                    columns={[
                      {
                        key: "name",
                        label: "Person",
                        render: (r) => (
                          <div className="name-cell">
                            <span className="avatar avatar-table">
                              {initials(text(r.name, ""))}
                            </span>
                            <span>
                              <strong>{text(r.name)}</strong>
                              <small>{text(r.email)}</small>
                            </span>
                          </div>
                        ),
                      },
                      {
                        key: "role",
                        label: "Role",
                        render: (r) => <Badge>{text(r.role)}</Badge>,
                      },
                      { key: "department", label: "Department" },
                      {
                        key: "is_active",
                        label: "Account",
                        render: (r) => (
                          <Badge>{r.is_active ? "active" : "inactive"}</Badge>
                        ),
                      },
                      {
                        key: "last_login_at",
                        label: "Last active",
                        render: (r) =>
                          r.last_login_at
                            ? date(r.last_login_at)
                            : "Not yet logged in",
                      },
                    ]}
                    actions={(r) =>
                      auth.can("members.write") && r.role !== "owner" ? (
                        <button
                          className="icon-button"
                          onClick={() => setEditing(r)}
                          aria-label={`Edit ${text(r.name)}`}
                        >
                          <Pencil size={16} />
                        </button>
                      ) : null
                    }
                  />
                  <Pagination
                    page={page}
                    total={people.data?.total || 0}
                    pageSize={20}
                    onChange={setPage}
                  />
                </>
              )}
            </>
          ) : (
            <>
              <div className="panel-heading">
                <div>
                  <h2>Invitations</h2>
                  <p>Invite people to join with the right level of access.</p>
                </div>
                <Mail size={22} className="muted" />
              </div>
              {invites.isPending ? (
                <Loading />
              ) : invites.error ? (
                <ErrorState error={invites.error} />
              ) : (
                <DataTable
                  rows={listItems(invites.data)}
                  columns={[
                    { key: "email", label: "Email address" },
                    {
                      key: "role",
                      label: "Role",
                      render: (r) => <Badge>{text(r.role)}</Badge>,
                    },
                    {
                      key: "expires_at",
                      label: "Expires",
                      render: (r) => date(r.expires_at),
                    },
                    {
                      key: "status",
                      label: "Status",
                      render: (r) => (
                        <Badge>
                          {r.accepted_at
                            ? "accepted"
                            : r.revoked_at
                              ? "revoked"
                              : new Date(String(r.expires_at)) < new Date()
                                ? "expired"
                                : "pending"}
                        </Badge>
                      ),
                    },
                  ]}
                  actions={(r) =>
                    !r.accepted_at && !r.revoked_at ? (
                      <button
                        className="icon-button"
                        aria-label={`Revoke invitation for ${text(r.email)}`}
                        onClick={() => setRevoke(r)}
                      >
                        <X size={16} />
                      </button>
                    ) : null
                  }
                />
              )}
            </>
          )}
        </div>
      )}
      {invite && (
        <EntityForm
          title="Invite someone to your workspace"
          fields={[
            {
              key: "email",
              label: "Email address",
              type: "email",
              required: true,
              wide: true,
            },
            {
              key: "role",
              label: "Role",
              type: "select",
              options: roleOptions,
              default: "employee",
            },
            { key: "department", label: "Department" },
            {
              key: "customer_id",
              label: "Customer record (customer invitations only)",
              type: "relation",
              source: "customers",
              wide: true,
              help: "Select the matching customer record when inviting a customer. Leave blank for employees and agents.",
            },
          ]}
          onClose={() => setInvite(false)}
          submitLabel="Send invitation"
          onSave={async (body) => {
            const result = await post<{ delivery: string }>(
              `${base}/invitations`,
              body,
            );
            await invites.refetch();
            toast(
              result.delivery === "development_outbox"
                ? "Invitation queued in the development email outbox."
                : "Invitation email queued.",
            );
          }}
        />
      )}
      {editing && (
        <EntityForm
          title={`Edit ${text(editing.name)}`}
          initial={editing}
          fields={[
            {
              key: "role",
              label: "Role",
              type: "select",
              options: roleOptions,
            },
            { key: "department", label: "Department" },
            {
              key: "is_active",
              label: "Account is active in this workspace",
              type: "checkbox",
            },
          ]}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            await patch(`${base}/members/${editing.id}`, body);
            await people.refetch();
            await auth.refresh();
            toast("Team member updated.");
          }}
        />
      )}
      {revoke && (
        <Confirm
          title="Revoke this invitation?"
          description={`The invitation sent to ${text(revoke.email)} will no longer be usable.`}
          onClose={() => setRevoke(null)}
          busy={busy}
          onConfirm={async () => {
            setBusy(true);
            try {
              await remove(`${base}/invitations/${revoke.id}`);
              await invites.refetch();
              setRevoke(null);
              toast("Invitation revoked.");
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
export function RolesPanel() {
  const auth = useAuth(),
    toast = useToast();
  const [editing, setEditing] = useState<RecordRow | null | undefined>(
    undefined,
  );
  const query = useQuery({
    queryKey: ["roles", auth.orgId],
    queryFn: () =>
      api<Collection<RecordRow> & { available_permissions: string[] }>(
        `/orgs/${auth.orgId}/roles`,
      ),
  });
  return (
    <>
      <div className="section-subheader">
        <div>
          <h2>Access with intention.</h2>
          <p>
            Roles define which parts of this workspace each person can read or
            change.
          </p>
        </div>
        {auth.can("roles.write") && (
          <Button onClick={() => setEditing(null)}>
            <Plus size={16} />
            Create custom role
          </Button>
        )}
      </div>
      {query.isPending ? (
        <Loading />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : (
        <div className="roles-grid">
          {listItems(query.data).map((role) => (
            <button
              className="role-card panel"
              key={role.id}
              onClick={() => setEditing(role)}
            >
              <span className="feature-icon">
                <ShieldCheck size={22} />
              </span>
              <div>
                <h3>{label(role.name)}</h3>
                <p>
                  {text(
                    role.description,
                    "A defined set of workspace permissions.",
                  )}
                </p>
                <small>
                  {Array.isArray(role.permissions)
                    ? role.permissions.length
                    : 0}{" "}
                  permissions ·{" "}
                  {role.is_builtin || String(role.id).startsWith("builtin")
                    ? "Built-in role"
                    : "Custom role"}
                </small>
              </div>
              <Pencil size={16} />
            </button>
          ))}
        </div>
      )}
      {editing !== undefined && (
        <RoleEditor
          initial={editing}
          available={
            query.data?.available_permissions ||
            auth.membership?.permissions ||
            []
          }
          onClose={() => setEditing(undefined)}
          onSave={async (data) => {
            if (editing)
              await patch(`/orgs/${auth.orgId}/roles/${editing.id}`, data);
            else await post(`/orgs/${auth.orgId}/roles`, data);
            await query.refetch();
            toast("Role saved.");
          }}
          readOnly={
            !auth.can("roles.write") ||
            (!!editing &&
              (!!editing.is_builtin ||
                String(editing.id).startsWith("builtin")))
          }
        />
      )}
    </>
  );
}
function RoleEditor({
  initial,
  available,
  onClose,
  onSave,
  readOnly,
}: {
  initial: RecordRow | null;
  available: string[];
  onClose: () => void;
  onSave: (data: Record<string, unknown>) => Promise<void>;
  readOnly: boolean;
}) {
  const [name, setName] = useState(text(initial?.name, "")),
    [description, setDescription] = useState(text(initial?.description, "")),
    [permissions, setPermissions] = useState<string[]>(
      Array.isArray(initial?.permissions)
        ? (initial.permissions as string[])
        : [],
    ),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const all = [...new Set([...available, ...permissions])].sort();
  return (
    <Modal
      title={
        initial ? `${label(initial.name)} permissions` : "Create a custom role"
      }
      onClose={onClose}
      wide
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            await onSave({
              ...(!initial ? { name } : {}),
              description,
              permissions,
            });
            onClose();
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="modal-body">
          {readOnly && (
            <div className="notice">
              <ShieldCheck size={18} />
              <span>
                Built-in roles have a defined permission set. Create a custom
                role to tailor access.
              </span>
            </div>
          )}
          <div className="form-grid">
            <label className="field">
              Role name
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={!!initial || readOnly}
                pattern="[a-z][a-z0-9_-]{2,59}"
                placeholder="project-coordinator"
              />
              <small className="field-help">
                3–60 lowercase letters, numbers, hyphens, or underscores.
              </small>
            </label>
            <label className="field">
              Description
              <input
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                disabled={readOnly}
              />
            </label>
          </div>
          <div className="permission-grid">
            {all.map((permission) => (
              <label className="checkbox-field" key={permission}>
                <input
                  type="checkbox"
                  checked={permissions.includes(permission)}
                  disabled={readOnly || !available.includes(permission)}
                  onChange={(e) =>
                    setPermissions((ps) =>
                      e.target.checked
                        ? [...ps, permission]
                        : ps.filter((p) => p !== permission),
                    )
                  }
                />
                <span>{label(permission.replace(".", " · "))}</span>
              </label>
            ))}
          </div>
          {error && <div className="form-error">{error}</div>}
        </div>
        <div className="modal-footer">
          <Button variant="secondary" type="button" onClick={onClose}>
            {readOnly ? "Close" : "Cancel"}
          </Button>
          {!readOnly && (
            <Button busy={busy} type="submit">
              Save role
            </Button>
          )}
        </div>
      </form>
    </Modal>
  );
}
