import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Field } from "../lib/resources";
import type { Collection, RecordRow } from "../lib/types";
import { api, listItems } from "../lib/api";
import { label, text } from "../lib/format";
import { Button, Modal } from "./UI";
import { useAuth } from "../contexts/AuthContext";
export function RelatedSelect({
  source,
  value,
  onChange,
  required = false,
}: {
  source: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
}) {
  const { orgId } = useAuth();
  const [q, setQ] = useState("");
  const rows = useQuery({
    queryKey: ["related", orgId, source, q],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/orgs/${orgId}/${source}?page_size=100&q=${encodeURIComponent(q)}`,
      ),
  });
  const selected = useQuery({
    queryKey: ["related-single", orgId, source, value],
    queryFn: () => api<RecordRow>(`/orgs/${orgId}/${source}/${value}`),
    enabled:
      !!value &&
      source !== "members" &&
      !listItems(rows.data).some((r) => r.id === value),
    retry: false,
  });
  const items = listItems(rows.data);
  return (
    <div className="related-select">
      <input
        aria-label={`Search ${source}`}
        placeholder={`Search ${source.replaceAll("-", " ")}…`}
        value={q}
        onChange={(e) => setQ(e.target.value)}
        type="search"
      />
      <select
        aria-label={`Choose ${source}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
      >
        <option value="">
          {required ? "Select a record" : "Not assigned"}
        </option>
        {value &&
          !items.some(
            (r) => (source === "members" ? r.user_id : r.id) === value,
          ) && (
            <option value={value}>
              {text(
                selected.data?.name ||
                  selected.data?.title ||
                  selected.data?.number,
                value,
              )}
            </option>
          )}
        {items.map((r) => (
          <option
            key={r.id}
            value={String(source === "members" ? r.user_id : r.id)}
          >
            {text(r.name || r.title || r.number || r.email, r.id)}
          </option>
        ))}
      </select>
      {rows.error && (
        <small className="field-error">{(rows.error as Error).message}</small>
      )}
      {(rows.data?.total || 0) > 100 && (
        <small className="field-help">
          Search to find any of the {rows.data?.total} available records.
        </small>
      )}
    </div>
  );
}
export function EntityForm({
  title,
  fields,
  initial = {},
  onSave,
  onClose,
  submitLabel = "Save changes",
}: {
  title: string;
  fields: Field[];
  initial?: Record<string, unknown>;
  onSave: (data: Record<string, unknown>) => Promise<void>;
  onClose: () => void;
  submitLabel?: string;
}) {
  const [values, setValues] = useState<Record<string, unknown>>(() =>
    Object.fromEntries(
      fields.map((f) => [
        f.key,
        initial[f.key] ?? f.default ?? (f.type === "checkbox" ? false : ""),
      ]),
    ),
  );
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const update = (key: string, value: unknown) =>
    setValues((v) => ({ ...v, [key]: value }));
  return (
    <Modal title={title} onClose={onClose} wide={fields.length > 5}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          const body = Object.fromEntries(
            fields.map((f) => {
              let v = values[f.key];
              if (f.type === "number") v = v === "" ? 0 : Number(v);
              if ((f.type === "relation" || f.type === "date") && v === "")
                v = null;
              return [f.key, v];
            }),
          );
          try {
            await onSave(body);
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
            {fields.map((f) => (
              <label
                key={f.key}
                className={`field ${f.wide || f.type === "textarea" ? "field-wide" : ""} ${f.type === "checkbox" ? "checkbox-field" : ""}`}
              >
                {f.type === "checkbox" ? (
                  <>
                    <input
                      type="checkbox"
                      checked={!!values[f.key]}
                      onChange={(e) => update(f.key, e.target.checked)}
                    />
                    <span>{f.label}</span>
                  </>
                ) : (
                  <>
                    <span>
                      {f.label}
                      {f.required && " *"}
                    </span>
                    {f.type === "textarea" ? (
                      <textarea
                        rows={4}
                        value={text(values[f.key], "")}
                        onChange={(e) => update(f.key, e.target.value)}
                        required={f.required}
                        maxLength={10000}
                      />
                    ) : f.type === "select" ? (
                      <select
                        value={text(values[f.key], "")}
                        onChange={(e) => update(f.key, e.target.value)}
                        required={f.required}
                      >
                        {!f.required && !f.default && (
                          <option value="">Select…</option>
                        )}
                        {f.options?.map((o) => (
                          <option key={o} value={o}>
                            {label(o)}
                          </option>
                        ))}
                      </select>
                    ) : f.type === "relation" ? (
                      <RelatedSelect
                        source={f.source!}
                        value={text(values[f.key], "")}
                        required={f.required}
                        onChange={(v) => update(f.key, v)}
                      />
                    ) : (
                      <input
                        type={f.type === "money" ? "number" : f.type || "text"}
                        value={text(values[f.key], "")}
                        onChange={(e) => update(f.key, e.target.value)}
                        required={f.required}
                        min={f.min}
                        max={f.max}
                        step={
                          f.type === "money"
                            ? "0.01"
                            : f.type === "number"
                              ? "any"
                              : undefined
                        }
                        maxLength={f.key === "currency" ? 3 : undefined}
                      />
                    )}
                  </>
                )}
                {f.help && <small className="field-help">{f.help}</small>}
              </label>
            ))}
          </div>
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
            {submitLabel}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
