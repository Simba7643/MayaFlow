export type RecordRow = { id: string; [key: string]: unknown };
export interface Collection<T = RecordRow> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export interface User {
  id: string;
  name: string;
  email: string;
  email_verified: boolean;
  is_platform_admin: boolean;
  account_type?: string;
}
export interface Membership {
  id: string;
  organization_id: string;
  organization_name: string;
  role: string;
  permissions: string[];
  is_demo?: boolean;
}
export interface AuthResponse {
  user: User;
  memberships: Membership[];
  csrf_token: string;
  email_configured: boolean;
  verification_required?: boolean;
}
export interface Organization {
  id: string;
  name: string;
  industry: string;
  country: string;
  timezone: string;
  currency: string;
  language: string;
  is_demo: boolean;
  is_active: boolean;
  plan_slug: string;
  subscription_status: string;
  trial_ends_at: string;
  subscription_ends_at?: string;
  logo_document_id?: string;
  settings_json?: Record<string, unknown>;
}
export interface DashboardData {
  metrics: {
    customers: number;
    active_projects: number;
    pending_tasks: number;
    completed_tasks: number;
    employees: number;
    open_requests: number;
    outstanding: string | number;
    revenue: string | number;
  };
  revenue_trend: { month: string; revenue: number; expenses: number }[];
  project_status: { name: string; value: number }[];
  recent_activity: RecordRow[];
  upcoming_tasks: RecordRow[];
  organization: Organization;
}
export interface Plan extends RecordRow {
  slug: string;
  name: string;
  monthly_price: string | null;
  annual_price: string | null;
  currency: string;
  employee_limit: number | null;
  features: string[] | Record<string, unknown>;
  ai_monthly_limit: number;
}
