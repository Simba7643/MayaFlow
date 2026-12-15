let defaults = { currency: "USD", timezone: "UTC", locale: "en" };
export const defaultCurrency = () => defaults.currency;
export function configureFormatting(settings: {
  currency?: string;
  timezone?: string;
  locale?: string;
}) {
  defaults = { ...defaults, ...settings };
}
export const text = (value: unknown, fallback = "—"): string =>
  value === null || value === undefined || value === ""
    ? fallback
    : typeof value === "object"
      ? JSON.stringify(value)
      : String(value);
export const number = (value: unknown): number => Number(value) || 0;
export const label = (value: unknown) =>
  text(value, "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
export const initials = (name: string) =>
  name
    .split(" ")
    .slice(0, 2)
    .map((x) => x.charAt(0))
    .join("")
    .toUpperCase();
export function money(value: unknown, currency = defaults.currency) {
  try {
    return new Intl.NumberFormat(defaults.locale, {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(number(value));
  } catch {
    return `${currency} ${number(value).toFixed(2)}`;
  }
}
export function date(value: unknown, timezone = defaults.timezone) {
  if (!value) return "No date";
  const raw = String(value);
  const isDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(raw);
  const d = new Date(isDateOnly ? raw + "T12:00:00Z" : raw);
  return Number.isNaN(d.getTime())
    ? "—"
    : new Intl.DateTimeFormat(defaults.locale, {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: isDateOnly ? "UTC" : timezone,
      }).format(d);
}
export function relativeDate(value: unknown) {
  if (!value) return "";
  const delta = Date.now() - new Date(String(value)).getTime();
  if (delta < 60000) return "Just now";
  if (delta < 3600000) return `${Math.floor(delta / 60000)}m ago`;
  if (delta < 86400000) return `${Math.floor(delta / 3600000)}h ago`;
  return date(value);
}
export const today = () => new Date().toISOString().slice(0, 10);
export function saveCsv(rows: Record<string, unknown>[], name: string) {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const escape = (v: unknown) => {
    let s = text(v, "");
    if (/^[=+@\-\t\r]/.test(s)) s = `'${s}`;
    return `"${s.replaceAll('"', '""')}"`;
  };
  const csv = [
    keys.map(escape).join(","),
    ...rows.map((r) => keys.map((k) => escape(r[k])).join(",")),
  ].join("\r\n");
  const url = URL.createObjectURL(
    new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
