import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Agent, AgentInsights, AgentTimeline } from '../api/types'
import { lifecycleOf } from '../agents/AgentCard'
import { mark } from '../agents/mark'
import { Insights } from '../agents/Insights'
import { Timeline } from '../agents/Timeline'
import { Button } from '../components/Button'
import { Badge } from '../components/StatusBadge'
import { ErrorState } from '../components/ErrorState'
import { Skeleton } from '../components/Skeleton'
import { relative, usd } from '../components/format'
import { SectionPage } from '../layout/SectionPage'
import { Tooltip } from '../ui/Tooltip'
import styles from './AgentDetailPage.module.css'

export function AgentDetailPage() {
  const { slug } = useParams<{ slug: string }>()
  const navigate = useNavigate()

  const agente = useQuery({
    queryKey: ['agent', slug],
    queryFn: () => api<Agent>(`/v1/agents/${slug}`),
    enabled: Boolean(slug),
  })
  const achados = useQuery({
    queryKey: ['agent-insights', slug],
    queryFn: () => api<AgentInsights>(`/v1/agents/${slug}/insights`),
    enabled: Boolean(slug),
  })
  const linha = useQuery({
    queryKey: ['agent-timeline', slug],
    queryFn: () => api<AgentTimeline>(`/v1/agents/${slug}/timeline`),
    enabled: Boolean(slug),
  })

  if (agente.isPending) {
    return (
      <SectionPage title="Agente">
        <Skeleton width={320} height={28} />
      </SectionPage>
    )
  }
  if (agente.isError || !agente.data) {
    return (
      <SectionPage title="Agente">
        <div className="panel">
          <ErrorState error={agente.error} onRetry={() => void agente.refetch()} />
        </div>
      </SectionPage>
    )
  }

  const a = agente.data
  const m = mark(a.slug, a.name)
  const ciclo = lifecycleOf(a)
  const entradas = linha.data?.entries ?? []
  const atual = entradas.find((e) => e.is_current) ?? entradas[0]
  // Só conta versão que mudou alguma coisa: as vazias inflariam a conta e
  // fariam o agente parecer mais trabalhado do que foi.
  const evolucoes = entradas.filter(
    (e) => e.summary !== 'Nenhuma mudança em relação à versão anterior.',
  ).length
  const custoTotal = entradas.reduce((s, e) => s + Number(e.cost_usd ?? 0), 0)
  const runsTotal = entradas.reduce((s, e) => s + e.runs, 0)

  return (
    <SectionPage
      back={{ to: '/agentes', label: 'Agentes' }}
      icon={
        <span className={styles.mark} style={{ background: m.bg, color: m.fg }} aria-hidden>
          {m.initials}
        </span>
      }
      title={a.name}
      description={
        <>
          {a.description}
          <span className={styles.path}>
            {a.lifecycle === 'published' ? (
              <Link to={`/a/${a.url_path}`}>/a/{a.url_path}</Link>
            ) : (
              <Tooltip content="O chat só abre depois de publicado.">
                <span className="muted">/a/{a.url_path}</span>
              </Tooltip>
            )}
            {a.model_ref ? <span className="muted">· {a.model_ref}</span> : null}
          </span>
        </>
      }
      meta={<Badge tone={ciclo.tone} label={ciclo.label} />}
      actions={
        <>
          <Button onClick={() => navigate(`/agentes/novo?evoluir=${a.slug}`)}>
            Evoluir capacidades
          </Button>
          {a.lifecycle === 'published' ? (
            <Button variant="primary" onClick={() => navigate(`/a/${a.url_path}`)}>
              Abrir chat →
            </Button>
          ) : null}
        </>
      }
    >
      <div className={styles.cols}>
        <div style={{ display: 'grid', gap: 'var(--space-5)' }}>
          <div className="panel">
            <div className={styles.panelHead}>
              <span className={styles.panelTitle}>O que a operação mostra</span>
              <span className={styles.panelHint}>
                últimos {achados.data?.days ?? 7} dias, com a evidência
              </span>
            </div>
            {achados.isPending ? (
              <div style={{ padding: 'var(--space-5)' }}>
                <Skeleton width="100%" height={60} />
              </div>
            ) : achados.isError || !achados.data ? (
              <ErrorState error={achados.error} onRetry={() => void achados.refetch()} />
            ) : (
              <Insights data={achados.data} slug={a.slug} />
            )}
          </div>

          <div className="panel">
          <div className={styles.panelHead}>
            <span className={styles.panelTitle}>Linha do tempo</span>
            <span className={styles.panelHint}>
              o que cada versão ganhou, calculado a partir da configuração
            </span>
          </div>
          {linha.isPending ? (
            <div style={{ padding: 'var(--space-5)' }}>
              <Skeleton width="100%" height={80} />
            </div>
          ) : linha.isError ? (
            <ErrorState error={linha.error} onRetry={() => void linha.refetch()} />
          ) : (
            <Timeline entries={entradas} />
          )}
          </div>
        </div>

        <div style={{ display: 'grid', gap: 'var(--space-5)' }}>
          <div className="panel">
            <div className={styles.panelHead}>
              <span className={styles.panelTitle}>Resumo</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Versões</span>
              <span className={styles.statValue}>{entradas.length}</span>
            </div>
            <div className={styles.stat}>
              <Tooltip content="Versões que de fato mudaram alguma coisa em relação à anterior.">
                <span className={styles.statLabel}>Evoluções</span>
              </Tooltip>
              <span className={styles.statValue}>{evolucoes}</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Execuções</span>
              <span className={styles.statValue}>{runsTotal}</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Custo acumulado</span>
              <span className={styles.statValue}>{usd(custoTotal, 4)}</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Atualizado</span>
              <span className={styles.statValue}>{relative(a.updated_at)}</span>
            </div>
          </div>

          {atual && atual.capabilities.length > 0 ? (
            <div className="panel">
              <div className={styles.panelHead}>
                <span className={styles.panelTitle}>Capacidades</span>
                <span className={styles.panelHint}>v{atual.version}</span>
              </div>
              <div className={styles.caps}>
                {atual.capabilities.map((c) => (
                  <div key={c} className={styles.cap}>
                    <span className={styles.capDot} aria-hidden />
                    <span>{c}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </SectionPage>
  )
}
