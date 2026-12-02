import { Link, useNavigate } from 'react-router-dom'
import type { Agent } from '../api/types'
import { Button } from '../components/Button'
import { Badge } from '../components/StatusBadge'
import { plural, relative, usd } from '../components/format'
import { Menu } from '../ui/Menu'
import { Tooltip } from '../ui/Tooltip'
import { mark } from './mark'
import styles from './AgentCard.module.css'

export const CICLO = {
  published: { tone: 'ok' as const, label: 'publicado' },
  draft: { tone: 'neutral' as const, label: 'rascunho' },
  deprecated: { tone: 'error' as const, label: 'descontinuado' },
}

export function lifecycleOf(agent: Agent) {
  return CICLO[agent.lifecycle] ?? CICLO.draft
}

/** Uso dos últimos 7 dias. Em zero, diz "sem uso" em vez de "0 execuções":
 *  um card cheio de zeros parece quebrado, não ocioso. */
function Stats({ agent }: { agent: Agent }) {
  if (agent.runs_7d === 0) {
    return (
      <div className={styles.stats}>
        <span className={styles.idle}>
          {agent.lifecycle === 'published' ? 'Sem uso nos últimos 7 dias' : 'Ainda não publicado'}
        </span>
      </div>
    )
  }
  return (
    <div className={styles.stats}>
      <Tooltip content="Execuções nos últimos 7 dias">
        <span className={styles.stat}>
          <span className={styles.statNum}>{agent.runs_7d}</span>
          {agent.runs_7d === 1 ? 'execução' : 'execuções'}
        </span>
      </Tooltip>
      <Tooltip
        content={
          agent.cost_7d === null
            ? 'Nenhuma execução teve custo apurado — algum modelo está sem preço configurado.'
            : 'Custo somado dos últimos 7 dias'
        }
      >
        <span className={styles.stat}>
          <span className={styles.statNum}>{usd(agent.cost_7d, 4)}</span>
        </span>
      </Tooltip>
      {agent.errors_7d > 0 ? (
        <Tooltip content="Execuções que falharam nos últimos 7 dias">
          <span className={[styles.stat, styles.statErr].join(' ')}>
            {plural(agent.errors_7d, 'falha')}
          </span>
        </Tooltip>
      ) : null}
      <span className={styles.spacer} />
      <span>{relative(agent.last_run_at)}</span>
    </div>
  )
}

export function AgentCard({ agent }: { agent: Agent }) {
  const navigate = useNavigate()
  const m = mark(agent.slug, agent.name)
  const ciclo = lifecycleOf(agent)
  const publicado = agent.lifecycle === 'published'

  return (
    <article className={styles.card}>
      <div className={styles.head}>
        <span className={styles.mark} style={{ background: m.bg, color: m.fg }} aria-hidden>
          {m.initials}
        </span>
        <div className={styles.title}>
          <div className={styles.name}>{agent.name}</div>
          <div className={styles.sub}>
            <span>{agent.current_version !== null ? `v${agent.current_version}` : 'sem versão'}</span>
            {agent.draft_version !== null ? (
              <Tooltip content="Há uma versão em rascunho, ainda não publicada.">
                <span className={[styles.dot, styles.draft].join(' ')}>
                  rascunho v{agent.draft_version}
                </span>
              </Tooltip>
            ) : null}
            {agent.model_ref ? (
              <Tooltip content="Modelo primário desta versão">
                <span className={styles.dot}>{agent.model_ref.split('/').pop()}</span>
              </Tooltip>
            ) : null}
          </div>
        </div>
        <Badge tone={ciclo.tone} label={ciclo.label} />
      </div>

      <p className={styles.body}>{agent.description}</p>

      <Stats agent={agent} />

      <div className={styles.foot}>
        <Button size="sm" variant="ghost" onClick={() => navigate(`/agentes/${agent.slug}`)}>
          Linha do tempo
        </Button>
        <span className={styles.spacer} />
        <Menu
          label={`Ações de ${agent.name}`}
          actions={[
            {
              label: 'Copiar caminho público',
              onSelect: () => {
                void navigator.clipboard?.writeText(`${window.location.origin}/a/${agent.url_path}`)
              },
            },
            { label: 'Ver execuções', onSelect: () => navigate(`/execucoes?agente=${agent.slug}`) },
            {
              label: 'Evoluir capacidades',
              onSelect: () => navigate(`/agentes/novo?evoluir=${agent.slug}`),
            },
          ]}
        />
        {publicado ? (
          <Button size="sm" variant="primary" onClick={() => navigate(`/a/${agent.url_path}`)}>
            Abrir →
          </Button>
        ) : (
          <Tooltip content="O chat só abre depois de publicado.">
            {/* `span` porque botão desabilitado não dispara os eventos de
                ponteiro que o tooltip escuta. */}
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
        {agent.draft_version !== null ? (
          <Tooltip content="Há uma versão em rascunho, ainda não publicada.">
            <span className="muted"> · rascunho v{agent.draft_version}</span>
          </Tooltip>
        ) : null}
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
