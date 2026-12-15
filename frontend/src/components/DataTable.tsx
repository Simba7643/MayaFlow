import type { ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import type { RecordRow } from "../lib/types";
import { Empty } from "./UI";
export interface Column {
  key: string;
  label: string;
  render?: (row: RecordRow) => ReactNode;
  sortable?: boolean;
}
export function DataTable({
  rows,
  columns,
  onRow,
  actions,
  sort,
  order = "asc",
  onSort,
  emptyTitle = "No records found",
  emptyDescription = "Try a different search, or add your first record.",
}: {
  rows: RecordRow[];
  columns: Column[];
  onRow?: (row: RecordRow) => void;
  actions?: (row: RecordRow) => ReactNode;
  sort?: string;
  order?: string;
  onSort?: (key: string) => void;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  if (!rows.length)
    return <Empty title={emptyTitle} description={emptyDescription} />;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key}>
                {onSort && c.sortable !== false ? (
                  <button onClick={() => onSort(c.key)}>
                    {c.label}
                    {sort === c.key ? (
                      order === "asc" ? (
                        <ArrowUp size={13} />
                      ) : (
                        <ArrowDown size={13} />
                      )
                    ) : (
                      <ArrowUpDown size={12} />
                    )}
                  </button>
                ) : (
                  c.label
                )}
              </th>
            ))}
            {actions && (
              <th className="table-actions-head">
                <span className="sr-only">Actions</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              {columns.map((c, i) => (
                <td key={c.key} data-label={c.label}>
                  {i === 0 && onRow ? (
                    <button
                      className="table-primary-link"
                      onClick={() => onRow(row)}
                    >
                      {c.render ? c.render(row) : String(row[c.key] ?? "—")}
                    </button>
                  ) : c.render ? (
                    c.render(row)
                  ) : (
                    String(row[c.key] ?? "—")
                  )}
                </td>
              ))}
              {actions && <td className="table-actions">{actions(row)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
