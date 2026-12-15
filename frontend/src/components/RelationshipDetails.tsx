import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Mail, Pencil, Plus, Trash2, UserPlus } from "lucide-react";
import { api, listItems, patch, post, remove } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { initials, text } from "../lib/format";
import {
  Badge,
  Button,
  Confirm,
  ErrorState,
  Loading,
  Modal,
  SearchInput,
  useToast,
} from "./UI";
import { EntityForm } from "./EntityForm";
export function CustomerContacts({ customerId }: { customerId: string }) {
  const auth = useAuth(),
    toast = useToast();
  const [editing, setEditing] = useState<RecordRow | null | undefined>(),
    [archive, setArchive] = useState<RecordRow | null>(null),
    [busy, setBusy] = useState(false);
  const base = `/orgs/${auth.orgId}/customers/${customerId}/contacts`;
  const query = useQuery({
    queryKey: ["customer-contacts", auth.orgId, customerId],
    queryFn: () => api<Collection<RecordRow>>(base),
  });
  return (
    <section className="relationship-section">
      <header>
        <h3>Customer contacts</h3>
        {auth.can("customers.write") && (
          <Button variant="ghost" onClick={() => setEditing(null)}>
            <Plus size={14} />
            Add contact
          </Button>
        )}
      </header>
      {query.isPending ? (
        <Loading rows={2} />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : listItems(query.data).length ? (
        <div className="contact-record-list">
          {listItems(query.data).map((c) => (
            <div key={c.id}>
              <span className="avatar avatar-small">
                {initials(text(c.name, ""))}
              </span>
              <div>
                <strong>{text(c.name)}</strong>
                <small>
                  {text(c.job_title, "Contact")}
                  {c.email ? ` · ${text(c.email)}` : ""}
                  {c.phone ? ` · ${text(c.phone)}` : ""}
                </small>
              </div>
              {auth.can("customers.write") && (
                <>
                  <button
                    className="icon-button"
                    aria-label={`Edit contact ${text(c.name)}`}
                    onClick={() => setEditing(c)}
                  >
                    <Pencil size={14} />
                  </button>
                  <button
                    className="icon-button"
                    aria-label={`Archive contact ${text(c.name)}`}
                    onClick={() => setArchive(c)}
                  >
                    <Trash2 size={14} />
                  </button>
                </>
              )}
            </div>
          ))}
        </div>
      ) : (
        <p className="muted">Add the people you work with at this customer.</p>
      )}
      {editing !== undefined && (
        <EntityForm
          title={editing ? "Edit customer contact" : "Add customer contact"}
          initial={editing || {}}
          fields={[
            { key: "name", label: "Contact name", required: true },
            { key: "email", label: "Email", type: "email" },
            { key: "phone", label: "Phone", type: "tel" },
            { key: "job_title", label: "Job title" },
          ]}
          onClose={() => setEditing(undefined)}
          onSave={async (data) => {
            if (editing) await patch(`${base}/${editing.id}`, data);
            else await post(base, data);
            await query.refetch();
            toast("Contact saved.");
          }}
        />
      )}
      {archive && (
        <Confirm
          title="Archive this contact?"
          description={`${text(archive.name)} will be removed from this customer's active contacts.`}
          onClose={() => setArchive(null)}
          busy={busy}
          onConfirm={async () => {
            setBusy(true);
            try {
              await remove(`${base}/${archive.id}`);
              await query.refetch();
              setArchive(null);
              toast("Contact archived.");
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
export function ProjectTeam({ projectId }: { projectId: string }) {
  const auth = useAuth(),
    toast = useToast();
  const [editing, setEditing] = useState(false);
  const base = `/orgs/${auth.orgId}/projects/${projectId}/members`;
  const query = useQuery({
    queryKey: ["project-team", auth.orgId, projectId],
    queryFn: () => api<Collection<RecordRow>>(base),
  });
  return (
    <section className="relationship-section">
      <header>
        <h3>Project team</h3>
        {auth.can("projects.write") && (
          <Button variant="ghost" onClick={() => setEditing(true)}>
            <UserPlus size={14} />
            Assign people
          </Button>
        )}
      </header>
      {query.isPending ? (
        <Loading rows={2} />
      ) : query.error ? (
        <ErrorState error={query.error} />
      ) : listItems(query.data).length ? (
        <div className="project-member-list">
          {listItems(query.data).map((m) => (
            <div key={text(m.user_id)}>
              <span className="avatar avatar-small">
                {initials(text(m.name, ""))}
              </span>
              <div>
                <strong>{text(m.name)}</strong>
                <small>{text(m.email)}</small>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="muted">Assign the people delivering this project.</p>
      )}
      {editing && (
        <ProjectTeamEditor
          selected={listItems(query.data).map((m) => text(m.user_id))}
          onClose={() => setEditing(false)}
          onSave={async (userIds) => {
            await api(base, {
              method: "PUT",
              body: JSON.stringify({ user_ids: userIds }),
            });
            await query.refetch();
            toast("Project team updated.");
          }}
        />
      )}
    </section>
  );
}
function ProjectTeamEditor({
  selected,
  onClose,
  onSave,
}: {
  selected: string[];
  onClose: () => void;
  onSave: (ids: string[]) => Promise<void>;
}) {
  const auth = useAuth();
  const [ids, setIds] = useState(selected),
    [q, setQ] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const members = useQuery({
    queryKey: ["project-team-options", auth.orgId, q],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/orgs/${auth.orgId}/members?q=${encodeURIComponent(q)}&page_size=100`,
      ),
  });
  return (
    <Modal title="Assign the project team" onClose={onClose}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            await onSave(ids);
            onClose();
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="modal-body">
          <SearchInput
            value={q}
            onChange={setQ}
            placeholder="Search workspace members…"
          />
          <p className="field-help">
            {ids.length} people selected. Search the directory to find any
            member.
          </p>
          {members.isPending ? (
            <Loading rows={3} />
          ) : members.error ? (
            <ErrorState error={members.error} />
          ) : (
            <div className="member-options">
              {listItems(members.data)
                .filter(
                  (m) =>
                    m.is_active &&
                    !["customer", "agent"].includes(text(m.role)),
                )
                .map((m) => (
                  <label className="checkbox-field" key={m.id}>
                    <input
                      type="checkbox"
                      checked={ids.includes(text(m.user_id))}
                      onChange={(e) =>
                        setIds((v) =>
                          e.target.checked
                            ? [...v, text(m.user_id)]
                            : v.filter((id) => id !== m.user_id),
                        )
                      }
                    />
                    <span>
                      <strong>{text(m.name)}</strong>
                      <small>{text(m.email)}</small>
                    </span>
                    <Badge>{text(m.role)}</Badge>
                  </label>
                ))}
            </div>
          )}
          {error && <div className="form-error">{error}</div>}
        </div>
        <div className="modal-footer">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} type="submit">
            Save project team
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function InviteCustomer({ customer }: { customer: RecordRow }) {
  const auth = useAuth(),
    toast = useToast();
  const [open, setOpen] = useState(false);
  if (!auth.can("members.write") || !auth.can("customers.write")) return null;
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        <Mail size={14} />
        Invite to customer portal
      </Button>
      {open && (
        <EntityForm
          title="Invite this customer to their portal"
          initial={{ email: text(customer.email, "") }}
          fields={[
            {
              key: "email",
              label: "Customer email address",
              type: "email",
              required: true,
              help: "The invitation links this exact customer record to the account that accepts it.",
            },
          ]}
          onClose={() => setOpen(false)}
          submitLabel="Send customer invitation"
          onSave={async (body) => {
            const result = await post<{ delivery: string }>(
              `/orgs/${auth.orgId}/invitations`,
              { ...body, role: "customer", customer_id: customer.id },
            );
            toast(
              result.delivery === "development_outbox"
                ? "Customer invitation queued in the development outbox."
                : "Customer invitation queued for delivery.",
            );
          }}
        />
      )}
    </>
  );
}
