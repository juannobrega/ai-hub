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

export type ProviderKind = 'anthropic' | 'openrouter' | 'openai' | 'custom'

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

// ─── Agentes ────────────────────────────────────────────────────────────────

export interface Agent {
  id: string
  slug: string
  /** Caminho público em /a/{url_path}. Contrato: não muda depois de publicado. */
  url_path: string
  name: string
  description: string
  owner_team_id: string | null
  owner_team_slug: string | null
  lifecycle: 'draft' | 'published' | 'deprecated'
  tags: string[]
  visibility: string
  current_version: number | null
  draft_version: number | null
  model_ref: string | null
  tool_count: number
  created_at: string
  updated_at: string

  /** Uso dos últimos 7 dias, para o card do catálogo. */
  runs_7d: number
  /** Nulo quando nenhuma execução teve custo apurado — diferente de zero. */
  cost_7d: number | string | null
  errors_7d: number
  last_run_at: string | null
  /** Status da execução mais recente — o card mostra "Falha" quando quebrou. */
  last_run_status: string | null
  /** Janela de 7 dias anterior, base da variação. */
  runs_prev_7d: number
  cost_prev_7d: number | string | null
  /** Execuções por dia, do mais antigo ao mais recente. */
  runs_series: number[]
  errors_series: number[]
}

export interface PublicAgent {
  slug: string
  url_path: string
  name: string
  description: string
  lifecycle: string
  tools: string[]
  model_ref: string | null
}

// ─── Pipeline de criação ────────────────────────────────────────────────────

export type PipelineStatus =
  | 'queued'
  | 'running'
  | 'awaiting_input'
  | 'succeeded'
  | 'failed'
  | 'cancelled'

export type StepStatus =
  | 'pending'
  | 'running'
  | 'completed'
  | 'failed'
  | 'skipped'
  | 'awaiting_input'

export interface PipelineStep {
  name: string
  position: number
  status: StepStatus
  attempts: number
  artifact: Record<string, unknown> | null
  error: Record<string, unknown> | null
  tokens_in: number
  tokens_out: number
  cost_usd: number | null
  model_ref: string | null
  duration_ms: number | null
}

export interface OpenQuestion {
  id: string
  question: string
  why: string
  priority: 'critical' | 'important' | 'optional'
  options: string[]
}

export interface Pipeline {
  id: string
  description: string
  status: PipelineStatus
  current_step: string | null
  agent_id: string | null
  agent_slug: string | null
  url_path: string | null
  open_questions: OpenQuestion[]
  error: Record<string, unknown> | null
  tokens_in: number
  tokens_out: number
  cost_usd: number | null
  max_cost_usd: number
  created_at: string
  finished_at: string | null
  steps: PipelineStep[]
  blueprint?: Record<string, unknown> | null
  specification?: Record<string, unknown> | null
}

// ─── Chat ───────────────────────────────────────────────────────────────────

export interface MessageBlock {
  type: string
  /** Id da chamada de ferramenta — correlaciona `tool_started` e
   *  `tool_finished` quando a mesma ferramenta roda mais de uma vez. */
  id?: string
  text?: string
  name?: string
  result?: string
  status?: string
  duration_ms?: number
}

export interface ChatMessage {
  id: string
  seq: number
  role: 'user' | 'assistant'
  content: MessageBlock[]
  tokens_in: number | null
  tokens_out: number | null
  cost_usd: number | null
  model_ref: string | null
  used_fallback: boolean
  created_at: string
}

export interface Conversation {
  id: string
  agent_id: string | null
  title: string | null
  channel: string
  last_activity_at: string | null
  created_at: string
  message_count: number
  messages?: ChatMessage[]
}

// ─── Linha do tempo do agente ───────────────────────────────────────────────

export interface VersionDiff {
  capabilities_added: string[]
  capabilities_removed: string[]
  capabilities_reworded: string[]
  tools_added: string[]
  tools_removed: string[]
  model_from: string | null
  model_to: string | null
  fallbacks_changed: boolean
  limits_changed: string[]
  params_changed: string[]
  prompt_delta_chars: number
  prompt_changed: boolean
}

export interface TimelineEntry {
  version: number
  created_at: string
  published_at: string | null
  is_current: boolean
  /** O que ficou gravado quando a versão nasceu. */
  changelog: string
  /** Recalculado do diff real na leitura — é o que a tela mostra. */
  summary: string
  origin: 'pipeline' | 'manual'
  capabilities: string[]
  diff: VersionDiff
  model_ref: string | null
  tool_count: number
  runs: number
  cost_usd: number | string | null
  errors: number
}

export interface AgentTimeline {
  agent_slug: string
  agent_name: string
  /** Da mais recente para a mais antiga. */
  entries: TimelineEntry[]
}

// ─── Monitoramento ──────────────────────────────────────────────────────────
//
// `cost_usd` nulo significa "não sei", não "foi de graça": o custo fica sem
// apurar quando algum modelo usado não tem preço configurado. Por isso cada
// agregado traz também quantos ficaram de fora da conta.

export interface Totals {
  runs: number
  cost_usd: number | string | null
  runs_without_cost: number
  tokens_in: number
  tokens_out: number
  errors: number
  fallback_runs: number
  p50_ms: number | null
  p95_ms: number | null
}

export interface CostPoint {
  day: string
  runs: number
  cost_usd: number | string | null
  errors: number
}

export interface AgentCost {
  agent_id: string
  slug: string
  name: string
  runs: number
  cost_usd: number | string | null
  runs_without_cost: number
  errors: number
  avg_ms: number | null
}

export interface ModelCost {
  model_ref: string
  provider: string
  calls: number
  tokens_in: number
  tokens_out: number
  cost_usd: number | string | null
  calls_without_cost: number
  errors: number
}

export interface TriggerCost {
  source: string
  runs: number
  cost_usd: number | string | null
}

export interface MetricsOverview {
  window: string
  days: number
  since: string
  totals: Totals
  series: CostPoint[]
  by_agent: AgentCost[]
  by_model: ModelCost[]
  by_trigger: TriggerCost[]
}

export interface SimilarAgent {
  id: string
  slug: string
  name: string
  description: string
  lifecycle: string
  /** Sinal fraco nesta escala de catálogo — leia junto de `matched_terms`. */
  similarity: number
  matched_terms: string[]
  capabilities: string[]
  model_ref: string | null
}

export interface Insight {
  kind: string
  severity: 'high' | 'medium' | 'low'
  title: string
  detail: string
  evidence: string[]
  /** Texto pronto para o pipeline de evolução. Vazio quando o problema não
   *  se resolve mudando o agente — fallback é problema de provedor. */
  suggestion: string
  affected_runs: number
}

export interface AgentInsights {
  agent_slug: string
  days: number
  runs: number
  insights: Insight[]
}
