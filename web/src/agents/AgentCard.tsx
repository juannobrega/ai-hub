import { Link, useNavigate } from 'react-router-dom'
import type { Agent } from '../api/types'
import { Button } from '../components/Button'
import { Badge } from '../components/StatusBadge'
import { relative, usd } from '../components/format'
import { Menu } from '../ui/Menu'
import { Tooltip } from '../ui/Tooltip'
import { mark } from './mark'
import { Sparkline } from './Sparkline'
import styles from './AgentCard.module.css'

export const CICLO = {
  published: { tone: 'ok' as const, label: 'publicado' },
  draft: { tone: 'neutral' as const, label: 'rascunho' },
  deprecated: { tone: 'error' as const, label: 'descontinuado' },
}

export function lifecycleOf(agent: Agent) {
  return CICLO[agent.lifecycle] ?? CICLO.draft
}

/**
 * Estado que o card mostra.
 *
 * "Falha" ganha de "Publicado" quando a última execução quebrou: saber que o
 * agente está publicado não ajuda ninguém se ele acabou de parar de
 * funcionar, e é esse o estado que exige ação.
 */
export function estado(agent: Agent): { label: string; cls: string; explain: string } {
  if (agent.last_run_status === 'failed') {
    return {
      label: 'Falha',
      cls: styles.pillError!,
      explain: 'A execução mais recente terminou com erro. Veja as execuções do agente.',
    }
  }
  if (agent.lifecycle === 'published') {
    return { label: 'Publicado', cls: styles.pillOk!, explain: 'No ar em /a/' + agent.url_path }
  }
  if (agent.lifecycle === 'deprecated') {
    return { label: 'Arquivado', cls: styles.pillError!, explain: 'Fora do catálogo.' }
  }
  return {
    label: 'Rascunho',
    cls: styles.pillDraft!,
    explain: 'Ainda não publicado — o chat não abre.',
  }
}

/** `ticket_classification` → `Ticket classification`. As tags vêm da
 *  categoria que o pipeline atribui, em snake_case. */
export function humanize(tag: string): string {
  const texto = tag.replace(/[_-]+/g, ' ').trim()
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

function Stats({ agent }: { agent: Agent }) {
  if (agent.runs_7d === 0) {
    return (
      <div className={styles.stats}>
        <span className={styles.idle}>
          {agent.lifecycle === 'published' ? 'Sem uso em 7 dias' : 'Ainda não publicado'}
        </span>
      </div>
    )
  }
  return (
    <div className={styles.stats}>
      <Tooltip content={`Última execução ${relative(agent.last_run_at)}`}>
        <span className={styles.stat}>
          <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
            <path d="M7 4.5v15l12-7.5z" />
          </svg>
          <span className={styles.statNum}>{agent.runs_7d}</span>
          {agent.runs_7d === 1 ? 'execução' : 'execuções'}
        </span>
      </Tooltip>
      <Tooltip
        content={
          agent.cost_7d === null
            ? 'Nenhuma execução teve custo apurado — algum modelo está sem preço.'
            : 'Custo somado dos últimos 7 dias'
        }
      >
        <span className={styles.stat}>
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
            <path d="m12 3 9 5-9 5-9-5 9-5Z" strokeLinejoin="round" />
            <path d="m3 13 9 5 9-5" strokeLinejoin="round" />
          </svg>
          <span className={styles.statNum}>{usd(agent.cost_7d, 4)}</span>
        </span>
      </Tooltip>
      <span className={styles.spark}>
        <Sparkline values={agent.runs_series} errors={agent.errors_series} />
      </span>
    </div>
  )
}

export function AgentCard({
  agent,
  onDelete,
}: {
  agent: Agent
  onDelete?: (agent: Agent) => void
}) {
  const navigate = useNavigate()
  const m = mark(agent.slug, agent.name)
  const st = estado(agent)
  const publicado = agent.lifecycle === 'published'

  return (
    <article className={styles.card}>
      <div className={styles.head}>
        <span className={styles.mark} style={{ background: m.bg, color: m.fg }} aria-hidden>
          {m.initials}
        </span>
        <div className={styles.title}>
          <div className={styles.nameRow}>
            <div className={styles.name}>{agent.name}</div>
            <Tooltip content={st.explain}>
              <span className={[styles.pill, st.cls].join(' ')}>{st.label}</span>
            </Tooltip>
          </div>
          <div className={styles.sub}>
            {agent.current_version !== null ? `v${agent.current_version}` : 'sem versão'}
            {agent.model_ref ? ` · ${agent.model_ref.split('/').pop()}` : ''}
            {agent.draft_version !== null ? (
              <Tooltip content="Há uma versão em rascunho, ainda não publicada.">
                <span className={styles.draft}> · rascunho v{agent.draft_version}</span>
              </Tooltip>
            ) : null}
          </div>
        </div>
      </div>

      <p className={styles.body}>{agent.description}</p>

      {agent.tags.length > 0 ? (
        <div className={styles.tags}>
          {agent.tags.slice(0, 3).map((t) => (
            <span key={t} className={styles.tag}>
              {humanize(t)}
            </span>
          ))}
        </div>
      ) : null}

      <Stats agent={agent} />

      <div className={styles.foot}>
        <Menu
          label={`Ações de ${agent.name}`}
          actions={[
            { label: 'Linha do tempo', onSelect: () => navigate(`/agentes/${agent.slug}`) },
            { label: 'Ver execuções', onSelect: () => navigate(`/execucoes?agente=${agent.slug}`) },
            {
              label: 'Evoluir capacidades',
              onSelect: () => navigate(`/agentes/novo?evoluir=${agent.slug}`),
            },
            ...(onDelete
              ? [
                  {
                    label: 'Remover agente',
                    onSelect: () => onDelete(agent),
                    danger: true,
                    separatorBefore: true,
                  },
                ]
              : []),
          ]}
        />
        <Tooltip content="Copiar o endereço público">
          <button
            type="button"
            className={styles.iconBtn}
            aria-label={`Copiar caminho de ${agent.name}`}
            onClick={() => {
              void navigator.clipboard?.writeText(`${window.location.origin}/a/${agent.url_path}`)
            }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden>
              <rect x="9" y="9" width="11" height="11" rx="2.5" />
              <path d="M5 15V6a2 2 0 0 1 2-2h9" strokeLinecap="round" />
            </svg>
          </button>
        </Tooltip>
        <Tooltip content="Linha do tempo e versões">
          <button
            type="button"
            className={styles.iconBtn}
            aria-label={`Abrir ${agent.name}`}
            onClick={() => navigate(`/agentes/${agent.slug}`)}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden>
              <path d="M4 20h4L19 9l-4-4L4 16v4Z" strokeLinejoin="round" />
            </svg>
          </button>
        </Tooltip>
        <span className={styles.spacer} />
        {publicado ? (
          <Button size="sm" variant="primary" onClick={() => navigate(`/a/${agent.url_path}`)}>
            Abrir →
          </Button>
        ) : (
          <Tooltip content="O chat só abre depois de publicado.">
            <span>
              <Button size="sm" variant="primary" disabled>
                Abrir →
              </Button>
            </span>
          </Tooltip>
        )}
      </div>
    </article>
  )
}

export function AgentRow({ agent }: { agent: Agent }) {
  const m = mark(agent.slug, agent.name)
  const ciclo = lifecycleOf(agent)
  return (
    <tr>
      <td>
        <div className={styles.rowName}>
          <span className={styles.rowMark} style={{ background: m.bg, color: m.fg }} aria-hidden>
            {m.initials}
          </span>
          <div style={{ minWidth: 0 }}>
            <Link to={`/agentes/${agent.slug}`} style={{ fontWeight: 500 }}>
              {agent.name}
            </Link>
            <div className="muted" style={{ fontSize: 'var(--text-sm)' }}>
              {agent.description.slice(0, 90)}
              {agent.description.length > 90 ? '…' : ''}
            </div>
          </div>
        </div>
      </td>
      <td>
        {agent.lifecycle === 'published' ? (
          <Link to={`/a/${agent.url_path}`} className="mono">
            /a/{agent.url_path}
          </Link>
        ) : (
          <Tooltip content="O chat só abre depois de publicado.">
            <span className="mono muted">/a/{agent.url_path}</span>
          </Tooltip>
        )}
      </td>
      <td className="mono muted">{agent.model_ref ?? '—'}</td>
      <td className="muted">
        {agent.current_version !== null ? `v${agent.current_version}` : '—'}
      </td>
      <td className="right num">{agent.runs_7d || '—'}</td>
      <td className="right num">{agent.runs_7d ? usd(agent.cost_7d, 4) : '—'}</td>
      <td>
        <Badge tone={ciclo.tone} label={ciclo.label} />
      </td>
      <td className="right muted">{relative(agent.updated_at)}</td>
    </tr>
  )
}
