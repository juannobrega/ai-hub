/**
 * Consumo de Server-Sent Events sobre `fetch`.
 *
 * `EventSource` não serve aqui: ele só faz GET, e tanto a criação de agente
 * quanto o chat mandam um corpo. Então lemos o `ReadableStream` à mão e
 * recortamos os eventos no formato `event:` / `data:`.
 */

import { ApiError, type Problem } from './client'

export interface SSEvent {
  type: string
  data: Record<string, unknown>
}

interface StreamOptions {
  method?: 'GET' | 'POST'
  json?: unknown
  signal?: AbortSignal
  /** Chamado com os cabeçalhos da resposta, antes do primeiro evento. */
  onOpen?: (headers: Headers) => void
}

function problemFrom(status: number, body: string): Problem {
  try {
    const parsed = JSON.parse(body) as Partial<Problem>
    return {
      type: parsed.type ?? 'unknown',
      title: parsed.title ?? 'Erro',
      status,
      detail: parsed.detail ?? body.slice(0, 200),
      errors: parsed.errors,
    }
  } catch {
    return { type: 'http-error', title: 'Erro', status, detail: body.slice(0, 200) }
  }
}

export async function* streamSSE(
  path: string,
  { method = 'POST', json, signal, onOpen }: StreamOptions = {},
): AsyncGenerator<SSEvent> {
  const headers = new Headers({ Accept: 'text/event-stream' })
  if (json !== undefined) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: 'include',
      body: json !== undefined ? JSON.stringify(json) : undefined,
      signal,
    })
  } catch (cause) {
    if (signal?.aborted) return
    throw new ApiError({
      type: 'network-error',
      title: 'Sem conexão com a API',
      status: 0,
      detail: `Não foi possível alcançar ${path}.`,
    })
  }

  if (!response.ok) {
    throw new ApiError(problemFrom(response.status, await response.text()))
  }
  onOpen?.(response.headers)

  const reader = response.body?.getReader()
  if (!reader) return

  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // Eventos são separados por linha em branco; o último pedaço pode estar
      // incompleto e fica no buffer até o próximo chunk.
      let corte = buffer.indexOf('\n\n')
      while (corte !== -1) {
        const bruto = buffer.slice(0, corte)
        buffer = buffer.slice(corte + 2)
        const evento = parseEvent(bruto)
        if (evento) yield evento
        corte = buffer.indexOf('\n\n')
      }
    }
  } finally {
    reader.releaseLock()
  }
}

function parseEvent(bruto: string): SSEvent | null {
  let type = 'message'
  const dados: string[] = []
  for (const linha of bruto.split('\n')) {
    if (linha.startsWith('event:')) type = linha.slice(6).trim()
    else if (linha.startsWith('data:')) dados.push(linha.slice(5).trim())
  }
  if (dados.length === 0) return null
  try {
    return { type, data: JSON.parse(dados.join('\n')) as Record<string, unknown> }
  } catch {
    return null
  }
}

/**
 * Leitura de campos do payload de um evento.
 *
 * Cada tipo de evento traz um conjunto diferente de campos, então o payload é
 * `Record<string, unknown>` e cada leitura confere o tipo. Um `as` no objeto
 * inteiro calaria o compilador sem tornar o dado mais confiável.
 */
export function texto(d: Record<string, unknown>, campo: string): string | null {
  const valor = d[campo]
  return typeof valor === 'string' ? valor : null
}

export function numero(d: Record<string, unknown>, campo: string): number | null {
  const valor = d[campo]
  if (typeof valor === 'number' && Number.isFinite(valor)) return valor
  if (typeof valor === 'string' && valor.trim() !== '') {
    const convertido = Number(valor)
    if (Number.isFinite(convertido)) return convertido
  }
  return null
}

export function booleano(d: Record<string, unknown>, campo: string): boolean {
  return d[campo] === true
}

export function objeto(d: Record<string, unknown>, campo: string): Record<string, unknown> | null {
  const valor = d[campo]
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor)
    ? (valor as Record<string, unknown>)
    : null
}

export function lista(d: Record<string, unknown>, campo: string): unknown[] {
  const valor = d[campo]
  return Array.isArray(valor) ? valor : []
}
