import type {
  Chain,
  Credential,
  HealthCheckResult,
  Model,
  Page,
  Principal,
  Problem,
  Provider,
  ProviderImpact,
  ProviderKind,
  SyncResult,
  Team,
  Workspace,
} from "./types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Erro que carrega o Problem Details inteiro, para a UI poder mostrar type e detail. */
export class ApiError extends Error {
  constructor(
    readonly problem: Problem,
    readonly status: number,
  ) {
    super(problem.detail || problem.title);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      // Cookie de sessão: a API roda em outra porta em desenvolvimento.
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      {
        type: "network-error",
        title: "Sem conexão com a API",
        status: 0,
        detail: `Não foi possível alcançar ${BASE}. Verifique se o serviço está de pé.`,
      },
      0,
    );
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  const body: unknown = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const problem = (body ?? {}) as Partial<Problem>;
    throw new ApiError(
      {
        type: problem.type ?? "unknown",
        title: problem.title ?? "Erro",
        status: response.status,
        detail: problem.detail ?? response.statusText,
        instance: problem.instance,
        errors: problem.errors,
      },
      response.status,
    );
  }
  return body as T;
}

export const api = {
  health: () => request<{ status: string; version: string }>("/healthz"),
  readiness: () =>
    request<{
      status: string;
      version: string;
      checks: Record<string, { ok: boolean; error: string | null }>;
    }>("/readyz"),

  login: (email: string, password: string) =>
    request<Principal["user"]>("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<void>("/v1/auth/logout", { method: "POST" }),
  me: () => request<Principal>("/v1/auth/me"),

  workspace: () => request<Workspace>("/v1/workspace"),

  teams: (q?: string) =>
    request<Page<Team>>(`/v1/teams${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  createTeam: (payload: { slug: string; name: string; description?: string }) =>
    request<Team>("/v1/teams", { method: "POST", body: JSON.stringify(payload) }),

  // ─── Credenciais: a API nunca devolve o valor de um segredo ──────────────
  credentials: () => request<Page<Credential>>("/v1/credentials"),
  createCredential: (payload: {
    slug: string;
    name: string;
    kind?: string;
    backend: string;
    /** Somente escrita: cifrado na recepção, nunca devolvido. */
    secret?: string;
    ref?: string;
  }) =>
    request<Credential>("/v1/credentials", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCredential: (id: string, payload: { name?: string; secret?: string; ref?: string }) =>
    request<Credential>(`/v1/credentials/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteCredential: (id: string) =>
    request<void>(`/v1/credentials/${id}`, { method: "DELETE" }),

  // ─── Provedores ─────────────────────────────────────────────────────────
  providers: () => request<Page<Provider>>("/v1/providers"),
  provider: (idOrSlug: string) => request<Provider>(`/v1/providers/${idOrSlug}`),
  createProvider: (payload: {
    slug: string;
    kind: ProviderKind;
    display_name: string;
    base_url?: string | null;
    /** Somente escrita: vira credencial cifrada do provedor. */
    api_key?: string | null;
    credential_id?: string | null;
    priority?: number;
  }) =>
    request<Provider>("/v1/providers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateProvider: (
    idOrSlug: string,
    payload: Partial<{
      display_name: string;
      base_url: string | null;
      api_key: string;
      credential_id: string | null;
      priority: number;
      enabled: boolean;
    }>,
  ) =>
    request<Provider>(`/v1/providers/${idOrSlug}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  providerHealthCheck: (idOrSlug: string) =>
    request<HealthCheckResult>(`/v1/providers/${idOrSlug}/health-check`, {
      method: "POST",
    }),
  providerSyncModels: (idOrSlug: string) =>
    request<SyncResult>(`/v1/providers/${idOrSlug}/sync-models`, { method: "POST" }),
  providerImpact: (idOrSlug: string) =>
    request<ProviderImpact>(`/v1/providers/${idOrSlug}/impact`),

  // ─── Cadeia de fallback ─────────────────────────────────────────────────
  chain: () => request<Chain>("/v1/providers/chain"),
  setFallbackChain: (idOrSlug: string, modelIds: string[]) =>
    request<Page<Model>>(`/v1/providers/${idOrSlug}/fallback-chain`, {
      method: "PUT",
      body: JSON.stringify({ model_ids: modelIds }),
    }),

  // ─── Modelos ────────────────────────────────────────────────────────────
  models: (params: { provider?: string; enabled?: boolean; q?: string; limit?: number } = {}) => {
    const search = new URLSearchParams();
    if (params.provider) search.set("provider", params.provider);
    if (params.enabled !== undefined) search.set("enabled", String(params.enabled));
    if (params.q) search.set("q", params.q);
    search.set("limit", String(params.limit ?? 200));
    return request<Page<Model>>(`/v1/models?${search.toString()}`);
  },
  updateModel: (
    id: string,
    payload: Partial<{
      enabled: boolean;
      is_default: boolean;
      fallback_order: number | null;
      price_in_per_mtok: number | null;
      price_out_per_mtok: number | null;
      context_window: number;
      max_output_tokens: number;
    }>,
  ) =>
    request<Model>(`/v1/models/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
};
