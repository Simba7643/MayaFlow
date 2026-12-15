export interface Field {
  key: string;
  label: string;
  type?:
    | "text"
    | "email"
    | "tel"
    | "number"
    | "money"
    | "date"
    | "textarea"
    | "select"
    | "checkbox"
    | "relation";
  required?: boolean;
  options?: string[];
  source?: string;
  default?: string | number | boolean;
  min?: number;
  max?: number;
  wide?: boolean;
  help?: string;
}
export interface ResourceConfig {
  key: string;
  title: string;
  singular: string;
  description: string;
  permission: string;
  fields: Field[];
  columns: string[];
  statuses?: string[];
  nameKey?: string;
}
export { resources } from "../locales/enResources";
