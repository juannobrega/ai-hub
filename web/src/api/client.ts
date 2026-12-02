/**
 * Cliente HTTP único.
 *
 * Todo caminho é relativo a `/api`: em desenvolvimento o Vite encaminha para o
 * contêiner da API, e em produção o proxy do Coolify faz o mesmo no mesmo
 * domínio. Isso elimina CORS e cookie entre portas, e mantém o código do
 * navegador idêntico nos dois ambientes.
 *
 * O erro da API vem em RFC 9457 (Problem Details). `ApiError` preserva os
 * campos — em especial `type`, que é identificador estável, e `errors`, que
 * traz a validação campo a campo.
 */

export interface ProblemField {
  field: string
  message: string
  type: string
}

export interface Problem {
  type: string
  title: string
  status: number
  detail: string
  instance?: string
  errors?: ProblemField[]
}

export class ApiError extends Error {
  readonly problem: Problem
  readonly status: number

  constructor(problem: Problem) {
    super(problem.detail || problem.title)
    this.name = 'ApiError'
    this.problem = problem
    this.status = problem.status
  }

  /** Mensagem do campo, quando a falha foi de validação. */
  fieldError(field: string): string | undefined {
    return this.problem.errors?.find((e) => e.field === field)?.message
  }
}

let onSessionLost: (() => void) | null = null

export const session = {
  onLost(handler: (() => void) | null) {
    onSessionLost = handler
  },
}

function networkProblem(path: string): Problem {
  return {
    type: 'network-error',
    title: 'Sem conexão com a API',
    status: 0,
    detail: `Não foi possível alcançar ${path}. Verifique se o serviço está de pé.`,
  }
}

export async function api<T = unknown>(
  path: string,
  init: RequestInit & { json?: unknown } = {},
): Promise<T> {
  const { json, ...rest } = init
  const headers = new Headers(rest.headers)
  if (json !== undefined) headers.set('Content-Type', 'application/json')

  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      ...rest,
      headers,
      credentials: 'include',
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    })
  } catch {
    throw new ApiError(networkProblem(path))
  }

  if (res.status === 401 && !path.startsWith('/v1/auth/login')) {
    onSessionLost?.()
  }

  if (!res.ok) {
    let problem: Problem
    try {
      const body = (await res.json()) as Partial<Problem>
      problem = {
        type: body.type ?? 'unknown',
        title: body.title ?? 'Erro',
        status: res.status,
        detail: body.detail ?? res.statusText,
        instance: body.instance,
        errors: body.errors,
      }
    } catch {
      problem = { type: 'http-error', title: 'Erro', status: res.status, detail: res.statusText }
    }
    throw new ApiError(problem)
  }

  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

/** Mensagem pronta para toast, a partir de qualquer erro. */
export function errorMessage(error: unknown, fallback = 'Algo falhou.'): string {
  if (error instanceof ApiError) return error.problem.detail || error.problem.title
  if (error instanceof Error) return error.message
  return fallback
}
