import styles from './StatusBadge.module.css'

export type Tone = 'ok' | 'warn' | 'error' | 'info' | 'neutral'

/**
 * Status nunca é comunicado só por cor: o rótulo textual sempre acompanha.
 * Cobre daltonismo, alto contraste e captura de tela em preto e branco.
 */
export function Badge({
  tone,
  label,
  pulsing,
}: {
  tone: Tone
  label: string
  pulsing?: boolean
}) {
  return (
    <span className={[styles.badge, styles[tone], pulsing ? styles.pulsing : ''].join(' ')}>
      <span className={styles.dot} aria-hidden="true" />
      <span>{label}</span>
    </span>
  )
}

/** Os seis estados do sistema, mapeados uma vez só. */
const SYSTEM: Record<string, { tone: Tone; label: string; pulsing?: boolean }> = {
  draft: { tone: 'neutral', label: 'rascunho' },
  queued: { tone: 'neutral', label: 'na fila' },
  pending: { tone: 'neutral', label: 'pendente' },
  ok: { tone: 'ok', label: 'ok' },
  ready: { tone: 'ok', label: 'pronta' },
  succeeded: { tone: 'ok', label: 'concluído' },
  published: { tone: 'ok', label: 'publicado' },
  running: { tone: 'info', label: 'executando', pulsing: true },
  indexing: { tone: 'info', label: 'indexando', pulsing: true },
  awaiting_approval: { tone: 'warn', label: 'aguardando aprovação' },
  degraded: { tone: 'warn', label: 'degradado' },
  stale: { tone: 'warn', label: 'desatualizada' },
  failed: { tone: 'error', label: 'falhou' },
  down: { tone: 'error', label: 'falhou' },
  error: { tone: 'error', label: 'erro' },
  deprecated: { tone: 'error', label: 'descontinuado' },
  cancelled: { tone: 'neutral', label: 'cancelado' },
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const spec = SYSTEM[status] ?? { tone: 'neutral' as Tone, label: status }
  return <Badge tone={spec.tone} label={label ?? spec.label} pulsing={spec.pulsing} />
}
