import type { Organization, Plan } from "./types";

export function planPrice(plan: Plan, annual: boolean): string | null {
  return (annual ? plan.annual_price : plan.monthly_price) ?? null;
}

/** Mirrors the server's access display; the API remains authoritative for every write. */
export function workspaceHasWriteAccess(
  organization: Organization,
  at = Date.now(),
): boolean {
  if (!organization.is_active) return false;
  const end =
    organization.subscription_status === "trialing"
      ? organization.trial_ends_at
      : organization.subscription_status === "active"
        ? organization.subscription_ends_at
        : undefined;
  return !!end && new Date(end).getTime() > at;
}
