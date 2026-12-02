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

export type ProviderKind = "anthropic" | "openrouter" | "openai_compatible";

export interface Credential {
  id: string;
  slug: string;
  name: string;
  kind: string;
  backend: string;
  ref: string;
  last_used_at: string | null;
  /** Se o valor pode ser lido agora — falso aponta variável ausente antes de
   *  alguém descobrir isso numa chamada de produção. */
  resolvable: boolean;
  used_by_providers: number;
}

export interface Provider {
  id: string;
  slug: string;
  kind: ProviderKind;
  display_name: string;
  base_url: string | null;
  credential_id: string | null;
  credential_slug: string | null;
  capabilities: Record<string, boolean>;
  config: Record<string, unknown>;
  enabled: boolean;
  /** Nulo = nunca testado. Não é o mesmo que "ok". */
  health_status: "ok" | "degraded" | "down" | null;
  health_detail: string | null;
  health_checked_at: string | null;
  model_count: number;
  enabled_model_count: number;
}

export interface Model {
  id: string;
  provider_id: string;
  provider_slug: string | null;
  model_ref: string;
  display_name: string;
  family: string | null;
  modality: string;
  context_window: number | null;
  max_output_tokens: number | null;
  supports_tools: boolean;
  supports_vision: boolean;
  supports_streaming: boolean;
  /** Nulo = preço não configurado. Exibir como "—", nunca como 0,00. */
  price_in_per_mtok: number | null;
  price_out_per_mtok: number | null;
  embedding_dim: number | null;
  enabled: boolean;
  is_default: boolean;
  deprecated_at: string | null;
}

export interface HealthCheckResult {
  status: "ok" | "down";
  detail: string;
  checked_at: string;
}

export interface SyncResult {
  created: number;
  updated: number;
  total_in_catalog: number;
  detail: string;
}

export interface ProviderImpact {
  enabled_models: number;
  agents_affected: number;
  agents_without_fallback: number;
  routines_affected: number;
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
