import type { Collection, RecordRow } from "./types";
export const API = "/api/v1";
export class ApiError extends Error {
  status: number;
  details: unknown;
  constructor(status: number, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}
export function csrfToken() {
  return (
    document.cookie
      .split("; ")
      .find((x) => x.startsWith("mayaflow_csrf="))
      ?.split("=")
      .slice(1)
      .join("=") || ""
  );
}
function describeError(payload: unknown): string {
  if (typeof payload === "string") return payload;
  if (payload && typeof payload === "object" && "detail" in payload) {
    const d = (payload as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d))
      return d
        .map(
          (x) =>
            `${Array.isArray(x.loc) ? x.loc.filter((v: string) => v !== "body").join(".") : ""}: ${x.msg || "Invalid value"}`,
        )
        .join("; ");
  }
  return "The request could not be completed. Please try again.";
}
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && init.body)
    headers.set("Content-Type", "application/json");
  if (
    init.method &&
    !["GET", "HEAD", "OPTIONS"].includes(init.method.toUpperCase())
  )
    headers.set("X-CSRF-Token", decodeURIComponent(csrfToken()));
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      0,
      "Unable to reach MayaFlow. Check your connection and try again.",
    );
  }
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new ApiError(res.status, describeError(payload), payload);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
export const post = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const patch = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const remove = (path: string) => api<void>(path, { method: "DELETE" });
export function listItems<T = RecordRow>(
  data: Collection<T> | T[] | undefined,
): T[] {
  return Array.isArray(data) ? data : data?.items || [];
}
export function queryString(
  values: Record<string, string | number | undefined>,
) {
  const p = new URLSearchParams();
  Object.entries(values).forEach(([k, v]) => {
    if (v !== undefined && v !== "") p.set(k, String(v));
  });
  return p.size ? `?${p}` : "";
}
export async function download(path: string, filename: string) {
  const res = await fetch(`${API}${path}`, { credentials: "include" });
  if (!res.ok)
    throw new ApiError(
      res.status,
      describeError(await res.json().catch(() => null)),
    );
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
