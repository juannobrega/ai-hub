import { useCallback, useRef, useState } from 'react'
import { booleano, numero, streamSSE, texto } from '../api/sse'
import { errorMessage } from '../api/client'
import type { MessageBlock } from '../api/types'

export interface LiveTurn {
  tools: MessageBlock[]
  text: string
  error: string | null
  finished: boolean
  cost: number | null
  model: string | null
  usedFallback: boolean
}

const VAZIO: LiveTurn = {
  tools: [],
  text: '',
  error: null,
  finished: true,
  cost: null,
  model: null,
  usedFallback: false,
}

/**
 * Consome o SSE de uma mensagem do chat.
 *
 * O turno em andamento fica em estado separado do histórico: só vira mensagem
 * persistida quando termina. Mesclar os dois durante o streaming faria a
 * resposta parcial parecer salva — e ela não está, até o run fechar.
 */
export function useChatStream(urlPath: string) {
  const [turn, setTurn] = useState<LiveTurn>(VAZIO)
  const [streaming, setStreaming] = useState(false)
  const abort = useRef<AbortController | null>(null)

  const cancel = useCallback(() => {
    abort.current?.abort()
    abort.current = null
    setStreaming(false)
  }, [])

  const send = useCallback(
    async (message: string, conversationId: string | null): Promise<string | null> => {
      cancel()
      const controller = new AbortController()
      abort.current = controller
      setStreaming(true)
      setTurn({ ...VAZIO, finished: false })

      let conversa = conversationId

      try {
        for await (const evento of streamSSE(`/a/${urlPath}/chat`, {
          json: { message, conversation_id: conversationId },
          signal: controller.signal,
          onOpen: (headers) => {
            // O servidor diz em qual conversa escreveu — pode ter aberto uma.
            conversa = headers.get('X-Conversation-Id') ?? conversationId
          },
        })) {
          const d = evento.data
          switch (evento.type) {
            case 'text_delta': {
              const pedaco = texto(d, 'text') ?? ''
              setTurn((t) => ({ ...t, text: t.text + pedaco }))
              break
            }
            case 'tool_started': {
              const nome = texto(d, 'name') ?? 'ferramenta'
              const id = texto(d, 'id') ?? nome
              setTurn((t) => ({
                ...t,
                tools: [...t.tools, { type: 'tool', id, name: nome, status: 'running' }],
              }))
              break
            }
            case 'tool_finished': {
              // Correlaciona pelo id da chamada, não pelo nome: a mesma
              // ferramenta pode rodar várias vezes no mesmo turno.
              const id = texto(d, 'id')
              const status = texto(d, 'status') ?? 'ok'
              const resultado = texto(d, 'result') ?? ''
              const duracao = numero(d, 'duration_ms') ?? 0
              setTurn((t) => ({
                ...t,
                tools: t.tools.map((ferramenta) =>
                  ferramenta.id === id
                    ? { ...ferramenta, status, result: resultado, duration_ms: duracao }
                    : ferramenta,
                ),
              }))
              break
            }
            case 'run_finished': {
              const custo = numero(d, 'cost_usd')
              const fallback = booleano(d, 'used_fallback')
              setTurn((t) => ({ ...t, finished: true, cost: custo, usedFallback: fallback }))
              break
            }
            case 'run_failed': {
              const mensagem = texto(d, 'message') ?? 'A execução falhou.'
              setTurn((t) => ({ ...t, finished: true, error: mensagem }))
              break
            }
            default:
              break
          }
        }
      } catch (erro) {
        if (!controller.signal.aborted) {
          setTurn((t) => ({
            ...t,
            finished: true,
            error: errorMessage(erro, 'A conexão caiu durante a resposta.'),
          }))
        }
      } finally {
        setStreaming(false)
        abort.current = null
      }

      return conversa
    },
    [urlPath, cancel],
  )

  const reset = useCallback(() => setTurn(VAZIO), [])

  return { turn, streaming, send, cancel, reset }
}
