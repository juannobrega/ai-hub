import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { Agent, Page } from '../api/types'
import { Badge } from '../components/StatusBadge'
import { Button } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { TableSkeleton } from '../components/Skeleton'
import { plural, relative } from '../components/format'
import { AgentIcon } from '../layout/icons'
import { SectionPage } from '../layout/SectionPage'
import { Tooltip } from '../ui/Tooltip'

const CICLO = {
  published: { tone: 'ok' as const, label: 'publicado' },
  draft: { tone: 'neutral' as const, label: 'rascunho' },
  deprecated: { tone: 'error' as const, label: 'descontinuado' },
}

export function AgentsPage() {
  const navigate = useNavigate()
  const agentes = useQuery({
    queryKey: ['agents'],
    queryFn: () => api<Page<Agent>>('/v1/agents'),
  })

  const linhas = agentes.data?.data ?? []

  return (
    <SectionPage
      title="Agentes"
      description="Cada agente tem um caminho próprio, uma configuração versionada e um modelo com cadeia de fallback."
      actions={
        <Button variant="primary" onClick={() => navigate('/agentes/novo')}>
          Criar agente
        </Button>
      }
      meta={linhas.length > 0 ? <span>{plural(linhas.length, 'agente')}</span> : null}
    >
      <div className="panel">
        {agentes.isPending ? (
          <TableSkeleton rows={3} cols={4} />
        ) : agentes.isError ? (
          <ErrorState error={agentes.error} onRetry={() => void agentes.refetch()} />
        ) : linhas.length === 0 ? (
          <EmptyState
            icon={<AgentIcon width={28} height={28} />}
            title="Nenhum agente ainda"
            description="Um agente é uma configuração executável: instruções, modelo com fallback, ferramentas e tetos de execução. Descreva o que você precisa e a plataforma projeta, testa e publica."
            action={
              <Button variant="primary" onClick={() => navigate('/agentes/novo')}>
                Criar o primeiro
              </Button>
            }
          />
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Agente</th>
                <th>Caminho</th>
                <th>Modelo</th>
                <th>Versão</th>
                <th>Status</th>
                <th className="right">Atualizado</th>
              </tr>
            </thead>
            <tbody>
              {linhas.map((a) => {
                const ciclo = CICLO[a.lifecycle] ?? CICLO.draft
                return (
                  <tr key={a.id}>
                    <td>
                      <div style={{ fontWeight: 500 }}>{a.name}</div>
                      <div className="muted" style={{ fontSize: 'var(--text-sm)' }}>
                        {a.description.slice(0, 90)}
                        {a.description.length > 90 ? '…' : ''}
                      </div>
                    </td>
                    <td>
                      {a.lifecycle === 'published' ? (
                        <Link to={`/a/${a.url_path}`} className="mono">
                          /a/{a.url_path}
                        </Link>
                      ) : (
                        <Tooltip content="O chat só abre depois de publicado.">
                          <span className="mono muted">/a/{a.url_path}</span>
                        </Tooltip>
                      )}
                    </td>
                    <td className="mono muted">{a.model_ref ?? '—'}</td>
                    <td className="muted">
                      {a.current_version !== null ? `v${a.current_version}` : '—'}
                      {a.draft_version !== null ? (
                        <Tooltip content="Há uma versão em rascunho, ainda não publicada.">
                          <span className="muted"> · rascunho v{a.draft_version}</span>
                        </Tooltip>
                      ) : null}
                    </td>
                    <td>
                      <Badge tone={ciclo.tone} label={ciclo.label} />
                    </td>
                    <td className="right muted">{relative(a.updated_at)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>
    </SectionPage>
  )
}
