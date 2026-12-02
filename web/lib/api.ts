import type { Page, Principal, Problem, Team, Workspace } from "./types";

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
};
