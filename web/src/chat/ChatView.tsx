import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { ChatMessage, Conversation, MessageBlock, Page, PublicAgent } from '../api/types'
import { Button } from '../components/Button'
import { ErrorState } from '../components/ErrorState'
import { Skeleton } from '../components/Skeleton'
import { relative, usd } from '../components/format'
import { Tooltip } from '../ui/Tooltip'
import { Markdown } from './Markdown'
import { useChatStream } from './useChatStream'
import styles from './ChatView.module.css'

function Tools({ blocks }: { blocks: MessageBlock[] }) {
  if (blocks.length === 0) return null
  return (
    <div className={styles.tools}>
      {blocks.map((b, i) => (
        <Tooltip
          key={b.id ?? `${b.name}-${i}`}
          content={b.result ? b.result.slice(0, 300) : 'executando…'}
        >
          <span
            className={[styles.tool, b.status === 'error' ? styles.toolError : ''].join(' ')}
          >
            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden>
              <path d="M14.5 5.5a4 4 0 0 0 5 5L21 9v6l-7 7-5-5 7-7z" />
            </svg>
            {b.name}
            {b.duration_ms !== undefined && b.duration_ms > 0 ? ` ${b.duration_ms}ms` : ''}
          </span>
        </Tooltip>
      ))}
    </div>
  )
}

function Message({ message }: { message: ChatMessage }) {
  const texto = message.content
    .filter((b) => b.type === 'text')
    .map((b) => b.text ?? '')
    .join('')
  const ferramentas = message.content.filter((b) => b.type === 'tool_finished' || b.type === 'tool')
  const erro = message.content.find((b) => b.type === 'error')

  if (message.role === 'user') {
    return <div className={styles.user}>{texto}</div>
  }

  return (
    <div>
      <Tools blocks={ferramentas} />
      {erro ? <div className={styles.error}>{erro.text}</div> : null}
      {texto ? (
        <div className={styles.assistant}>
          <Markdown>{texto}</Markdown>
        </div>
      ) : null}
      <div className={styles.msgFoot}>
        {message.cost_usd !== null ? <span>{usd(message.cost_usd, 4)}</span> : null}
        {message.tokens_out !== null ? <span>{message.tokens_out} tokens</span> : null}
        {message.used_fallback ? (
          <Tooltip content="O modelo primário falhou e outro respondeu. Vale olhar o provedor.">
            <span className={styles.fallback}>fallback</span>
          </Tooltip>
        ) : null}
      </div>
    </div>
  )
}

/** Chat de um agente (ADR-0029). Usa sempre a versão publicada. */
export function ChatView({ urlPath }: { urlPath: string }) {
  const qc = useQueryClient()
  const [conversaId, setConversaId] = useState<string | null>(null)
  const [rascunho, setRascunho] = useState('')
  const { turn, streaming, send, reset } = useChatStream(urlPath)
  const fim = useRef<HTMLDivElement>(null)
  const campo = useRef<HTMLTextAreaElement>(null)

  const agente = useQuery({
    queryKey: ['chat-agent', urlPath],
    queryFn: () => api<PublicAgent>(`/a/${urlPath}`),
    retry: false,
  })

  const conversas = useQuery({
    queryKey: ['conversations', urlPath],
    queryFn: () => api<Page<Conversation>>(`/a/${urlPath}/conversations`),
  })

  const conversa = useQuery({
    queryKey: ['conversation', urlPath, conversaId],
    queryFn: () => api<Conversation>(`/a/${urlPath}/conversations/${conversaId}`),
    enabled: conversaId !== null,
  })

  const mensagens = conversa.data?.messages ?? []

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [mensagens.length, turn.text, turn.tools.length])

  async function enviar() {
    const texto = rascunho.trim()
    if (!texto || streaming) return
    setRascunho('')
    const id = await send(texto, conversaId)
    if (id && id !== conversaId) setConversaId(id)
    // Recarrega do servidor: o turno ao vivo some e vira mensagem persistida.
    await qc.invalidateQueries({ queryKey: ['conversation', urlPath, id ?? conversaId] })
    await qc.invalidateQueries({ queryKey: ['conversations', urlPath] })
    reset()
    campo.current?.focus()
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter envia, Shift+Enter quebra linha — o que todo mundo já espera.
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void enviar()
    }
  }

  if (agente.isPending) {
    return (
      <div style={{ padding: 'var(--space-7)' }}>
        <Skeleton width={240} height={24} />
      </div>
    )
  }
  if (agente.isError || !agente.data) {
    return <ErrorState error={agente.error} onRetry={() => void agente.refetch()} />
  }

  const naoPublicado = agente.data.lifecycle !== 'published'

  return (
    <div className={styles.shell}>
      <aside className={styles.side}>
        <div className={styles.sideHead}>
          <Button
            size="sm"
            onClick={() => {
              setConversaId(null)
              reset()
              campo.current?.focus()
            }}
            style={{ width: '100%' }}
          >
            Nova conversa
          </Button>
        </div>
        <div className={styles.sideList}>
          {(conversas.data?.data ?? []).length === 0 ? (
            <p className={styles.sideEmpty}>
              Nenhuma conversa ainda. A primeira mensagem abre uma.
            </p>
          ) : (
            (conversas.data?.data ?? []).map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => {
                  setConversaId(c.id)
                  reset()
                }}
                className={[styles.conv, c.id === conversaId ? styles.convActive : ''].join(' ')}
              >
                {c.title ?? 'Sem título'}
                <div className={styles.convMeta}>
                  {c.message_count} msg · {relative(c.last_activity_at)}
                </div>
              </button>
            ))
          )}
        </div>
      </aside>

      <div className={styles.main}>
        <header className={styles.header}>
          <Tooltip content="Voltar ao catálogo de agentes">
            <Link to="/agentes" className={styles.back} aria-label="Voltar ao catálogo">
              <span className={styles.signal} aria-hidden>
                <i />
                <i />
                <i />
              </span>
            </Link>
          </Tooltip>
          <div style={{ minWidth: 0 }}>
            <div className={styles.agentName}>{agente.data.name}</div>
            <div className={styles.agentSub}>{agente.data.description}</div>
          </div>
          <div className={styles.headerRight}>
            {agente.data.model_ref ? (
              <Tooltip content="Modelo primário. Se ele falhar, a cadeia de fallback assume.">
                <span className="mono muted" style={{ fontSize: 'var(--text-meta)' }}>
                  {agente.data.model_ref}
                </span>
              </Tooltip>
            ) : null}
          </div>
        </header>

        <div className={styles.thread}>
          <div className={styles.inner}>
            {naoPublicado ? (
              <div className={styles.error}>
                Este agente ainda não foi publicado. O chat usa sempre a versão
                publicada — publique uma para poder conversar.
              </div>
            ) : null}

            {mensagens.map((m) => (
              <Message key={m.id} message={m} />
            ))}

            {!turn.finished || turn.text || turn.tools.length > 0 ? (
              <div>
                <Tools blocks={turn.tools} />
                {turn.error ? <div className={styles.error}>{turn.error}</div> : null}
                {turn.text ? (
                  <div className={styles.assistant}>
                    <Markdown>{turn.text}</Markdown>
                  </div>
                ) : null}
                {!turn.finished && !turn.text ? (
                  <div className={styles.thinking}>
                    <span className={styles.dots} aria-hidden>
                      <i />
                      <i />
                      <i />
                    </span>
                    pensando
                  </div>
                ) : null}
              </div>
            ) : null}

            <div ref={fim} />
          </div>
        </div>

        <div className={styles.composer}>
          <div className={styles.composerInner}>
            <textarea
              ref={campo}
              className={styles.input}
              value={rascunho}
              onChange={(e) => setRascunho(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={naoPublicado ? 'Publique o agente para conversar' : 'Escreva sua mensagem…'}
              disabled={naoPublicado}
              rows={1}
              aria-label="Mensagem"
            />
            <button
              type="button"
              className={styles.send}
              onClick={() => void enviar()}
              disabled={streaming || !rascunho.trim() || naoPublicado}
              aria-label="Enviar"
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </button>
          </div>
          <p className={styles.composerHint}>
            Enter envia · Shift+Enter quebra linha
            {agente.data.tools.length > 0
              ? ` · ferramentas: ${agente.data.tools.join(', ')}`
              : ''}
          </p>
        </div>
      </div>
    </div>
  )
}
