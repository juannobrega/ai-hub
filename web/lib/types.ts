export type Role = "viewer" | "builder" | "operator" | "platform" | "admin";

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: Role;
  avatar_url: string | null;
  last_login_at: string | null;
}

export interface Principal {
  kind: "user" | "api_key";
  role: Role;
  workspace_id: string;
  user: User | null;
}

export interface WorkspaceDefaults {
  max_iterations: number;
  timeout_s: number;
  max_cost_usd: number;
}

export interface Workspace {
  id: string;
  slug: string;
  name: string;
  defaults: WorkspaceDefaults;
}

export interface Team {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  contact_email: string | null;
  member_count: number;
  created_at: string;
}

export interface Page<T> {
  data: T[];
  next_cursor: string | null;
  total: number | null;
}

/** RFC 9457 — o `type` é estável; o `detail` é texto e pode mudar. */
export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  errors?: { field: string; message: string; type: string }[];
}
