/** Tipos da API v1. Escritos à mão enquanto a superfície é pequena; a geração
 *  a partir do OpenAPI entra quando o catálogo de agentes chegar. */

export type Role = 'viewer' | 'builder' | 'operator' | 'platform' | 'admin'

export interface User {
  id: string
  email: string
  display_name: string
  role: Role
  avatar_url: string | null
  last_login_at: string | null
}

export interface Principal {
  kind: 'user' | 'api_key'
  role: Role
  workspace_id: string
  user: User | null
}

export interface Workspace {
  id: string
  slug: string
  name: string
  defaults: { max_iterations: number; timeout_s: number; max_cost_usd: number }
}

export interface Team {
  id: string
  slug: string
  name: string
  description: string | null
  contact_email: string | null
  member_count: number
  created_at: string
}

export type ProviderKind = 'anthropic' | 'openrouter' | 'custom'

export interface Credential {
  id: string
  slug: string
  name: string
  kind: string
  backend: string
  ref: string | null
  /** Prefixo e últimos caracteres. O valor nunca é devolvido pela API. */
  hint: string | null
  last_used_at: string | null
  resolvable: boolean
  resolve_error: string | null
  used_by_providers: number
}

export interface Provider {
  id: string
  slug: string
  kind: ProviderKind
  display_name: string
  base_url: string | null
  credential_id: string | null
  credential_slug: string | null
  credential_hint: string | null
  credential_backend: string | null
  capabilities: Record<string, boolean>
  config: Record<string, unknown>
  enabled: boolean
  /** Ordem de tentativa entre provedores: menor tenta primeiro. */
  priority: number
  /** Nulo = nunca testado. Não é o mesmo que "ok". */
  health_status: 'ok' | 'degraded' | 'down' | null
  health_detail: string | null
  health_checked_at: string | null
  model_count: number
  enabled_model_count: number
  /** Quantos modelos deste provedor estão na cadeia de fallback. */
  chain_length: number
}

export interface Model {
  id: string
  provider_id: string
  provider_slug: string | null
  model_ref: string
  display_name: string
  family: string | null
  modality: string
  context_window: number | null
  max_output_tokens: number | null
  supports_tools: boolean
  supports_vision: boolean
  supports_streaming: boolean
  /** Nulo = preço não configurado. Exibir como "—", nunca como 0,00. */
  price_in_per_mtok: number | null
  price_out_per_mtok: number | null
  embedding_dim: number | null
  enabled: boolean
  is_default: boolean
  /** Posição na cadeia do provedor; nulo = fora da cadeia. */
  fallback_order: number | null
  deprecated_at: string | null
}

export interface ChainStep {
  position: number
  provider_slug: string
  provider_priority: number
  model_id: string
  model_ref: string
  display_name: string
  fallback_order: number
  context_window: number | null
  supports_tools: boolean
  price_in_per_mtok: number | null
  price_out_per_mtok: number | null
  usable: boolean
  blocked_reason: string | null
}

export interface Chain {
  steps: ChainStep[]
  usable_steps: number
}

export interface HealthCheckResult {
  status: 'ok' | 'down'
  detail: string
  checked_at: string
}

export interface SyncResult {
  created: number
  updated: number
  total_in_catalog: number
  detail: string
}

export interface Page<T> {
  data: T[]
  next_cursor: string | null
  total: number | null
}
