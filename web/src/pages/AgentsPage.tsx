import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { Agent, Page } from '../api/types'
import { AgentCard, AgentRow } from '../agents/AgentCard'
import { Kpis } from '../agents/Kpis'
import { loadViewMode, saveViewMode, type ViewMode } from '../agents/viewMode'
import cards from '../agents/AgentCard.module.css'
import { Button } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { TableSkeleton } from '../components/Skeleton'
import { plural, usd } from '../components/format'
import { AgentIcon } from '../layout/icons'
import { SectionPage } from '../layout/SectionPage'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { Select } from '../ui/Select'
import { Tooltip } from '../ui/Tooltip'
import { useToast } from '../components/useToast'
import styles from './AgentsPage.module.css'

type Filtro = 'todos' | 'published' | 'draft'

const FILTROS: { id: Filtro; label: string }[] = [
  { id: 'todos', label: 'Todos' },
  { id: 'published', label: 'Publicados' },
  { id: 'draft', label: 'Rascunhos' },
]

function GridIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <rect x="3" y="3" width="8" height="8" rx="2" />
      <rect x="13" y="3" width="8" height="8" rx="2" />
      <rect x="3" y="13" width="8" height="8" rx="2" />
      <rect x="13" y="13" width="8" height="8" rx="2" />
    </svg>
  )
}

function ListIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <rect x="3" y="5" width="18" height="2.4" rx="1.2" />
      <rect x="3" y="10.8" width="18" height="2.4" rx="1.2" />
      <rect x="3" y="16.6" width="18" height="2.4" rx="1.2" />
    </svg>
  )
}

export function AgentsPage() {
  const navigate = useNavigate()
  const [view, setView] = useState<ViewMode>(loadViewMode)
  const [busca, setBusca] = useState('')
  const [filtro, setFiltro] = useState<Filtro>('todos')
  const [modelo, setModelo] = useState('todos')
  const [removendo, setRemovendo] = useState<Agent | null>(null)
  const qc = useQueryClient()
  const toast = useToast()

  /** Arquiva o agente. Não purga daqui: o caminho `/a/` é contrato
   *  publicado, e apagar libera o endereço para outro agente ocupar sem que
   *  quem integrou perceba. Purgar existe na API, para limpar workspace. */
  const remover = useMutation({
    mutationFn: (agente: Agent) =>
      api<void>(`/v1/agents/${agente.slug}`, { method: 'DELETE' }),
    onSuccess: (_d, agente) => {
      toast.show(`${agente.name} arquivado.`, 'success')
      void qc.invalidateQueries({ queryKey: ['agents'] })
      setRemovendo(null)
    },
    onError: (erro) => toast.show(errorMessage(erro, 'Não foi possível remover.'), 'error'),
  })

  useEffect(() => saveViewMode(view), [view])

  const agentes = useQuery({
    queryKey: ['agents'],
    queryFn: () => api<Page<Agent>>('/v1/agents'),
  })

  const todos = useMemo(() => agentes.data?.data ?? [], [agentes.data])

  // Filtro no cliente: o catálogo cabe numa página, e filtrar local responde
  // a cada tecla sem ida ao servidor.
  const linhas = useMemo(() => {
    const termo = busca.trim().toLowerCase()
    return todos.filter((a) => {
      if (filtro !== 'todos' && a.lifecycle !== filtro) return false
      if (modelo !== 'todos' && a.model_ref !== modelo) return false
      if (!termo) return true
      return (
        a.name.toLowerCase().includes(termo) ||
        a.slug.includes(termo) ||
        a.description.toLowerCase().includes(termo) ||
        (a.model_ref ?? '').toLowerCase().includes(termo)
      )
    })
  }, [todos, busca, filtro, modelo])

  const modelos = useMemo(() => {
    const vistos = [...new Set(todos.map((a) => a.model_ref).filter(Boolean))] as string[]
    return [
      { value: 'todos', label: 'Modelo: todos' },
      ...vistos.sort().map((m) => ({ value: m, label: m.split('/').pop() ?? m })),
    ]
  }, [todos])

  const custoTotal = useMemo(() => {
    const comCusto = linhas.filter((a) => a.cost_7d !== null)
    if (comCusto.length === 0) return null
    return comCusto.reduce((soma, a) => soma + Number(a.cost_7d), 0)
  }, [linhas])

  const execucoes = useMemo(() => linhas.reduce((s, a) => s + a.runs_7d, 0), [linhas])

  return (
    <SectionPage
      title="Agentes"
      description="Cada agente tem um caminho próprio, uma configuração versionada e um modelo com cadeia de fallback."
      actions={
        <Button variant="primary" onClick={() => navigate('/agentes/novo')}>
          Criar agente
        </Button>
      }
      meta={
        todos.length > 0 ? (
          <>
            <span>{plural(linhas.length, 'agente')}</span>
            {execucoes > 0 ? (
              <Tooltip content="Execuções e custo somados dos últimos 7 dias, para os agentes visíveis">
                <span>
                  {plural(execucoes, 'execução', 'execuções')} · {usd(custoTotal, 4)} em 7 dias
                </span>
              </Tooltip>
            ) : null}
          </>
        ) : null
      }
    >
      {agentes.isPending ? (
        <div className="panel">
          <TableSkeleton rows={3} cols={4} />
        </div>
      ) : agentes.isError ? (
        <div className="panel">
          <ErrorState error={agentes.error} onRetry={() => void agentes.refetch()} />
        </div>
      ) : todos.length === 0 ? (
        <div className="panel">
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
        </div>
      ) : (
        <>
          <Kpis agents={todos} />

          <div className={styles.bar}>
            <div className={styles.search}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" strokeLinecap="round" />
              </svg>
              <input
                className={styles.searchInput}
                value={busca}
                onChange={(e) => setBusca(e.target.value)}
                placeholder="Buscar por nome, descrição ou modelo…"
                aria-label="Buscar agentes"
              />
            </div>

            <div className={styles.filters} role="group" aria-label="Filtrar por ciclo de vida">
              {FILTROS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  aria-pressed={filtro === f.id}
                  onClick={() => setFiltro(f.id)}
                  className={[styles.filter, filtro === f.id ? styles.filterOn : ''].join(' ')}
                >
                  {f.label}
                </button>
              ))}
            </div>

            {modelos.length > 1 ? (
              <div className={styles.modelo}>
                <Select
                  aria-label="Filtrar por modelo"
                  value={modelo}
                  onValueChange={setModelo}
                  options={modelos}
                />
              </div>
            ) : null}

            <div className={styles.views} role="group" aria-label="Modo de visualização">
              <Tooltip content="Cards">
                <button
                  type="button"
                  aria-pressed={view === 'cards'}
                  aria-label="Ver em cards"
                  onClick={() => setView('cards')}
                  className={[styles.view, view === 'cards' ? styles.viewOn : ''].join(' ')}
                >
                  <GridIcon />
                </button>
              </Tooltip>
              <Tooltip content="Lista densa">
                <button
                  type="button"
                  aria-pressed={view === 'list'}
                  aria-label="Ver em lista"
                  onClick={() => setView('list')}
                  className={[styles.view, view === 'list' ? styles.viewOn : ''].join(' ')}
                >
                  <ListIcon />
                </button>
              </Tooltip>
            </div>
          </div>

          {linhas.length === 0 ? (
            <div className="panel">
              <p className={styles.nothing}>
                Nenhum agente corresponde a “{busca}”
                {filtro !== 'todos' ? ' com esse filtro' : ''}.
              </p>
            </div>
          ) : view === 'cards' ? (
            <div className={cards.grid}>
              {linhas.map((a) => (
                <AgentCard key={a.id} agent={a} onDelete={setRemovendo} />
              ))}
            </div>
          ) : (
            <div className="panel">
              <table className="table">
                <thead>
                  <tr>
                    <th>Agente</th>
                    <th>Caminho</th>
                    <th>Modelo</th>
                    <th>Versão</th>
                    <th className="right">Runs 7d</th>
                    <th className="right">Custo 7d</th>
                    <th>Status</th>
                    <th className="right">Atualizado</th>
                  </tr>
                </thead>
                <tbody>
                  {linhas.map((a) => (
                    <AgentRow key={a.id} agent={a} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      <ConfirmDialog
        open={removendo !== null}
        onOpenChange={(aberto) => {
          if (!aberto) setRemovendo(null)
        }}
        title={removendo ? `Arquivar ${removendo.name}?` : ''}
        description={
          <>
            O agente sai do catálogo e o chat em{' '}
            <strong>/a/{removendo?.url_path}</strong> para de responder. O caminho fica
            reservado — nenhum outro agente pode ocupá-lo — e o histórico de execuções e
            custo é preservado. Dá para restaurar depois.
          </>
        }
        confirmLabel="Arquivar"
        confirmWord={removendo?.slug ?? ''}
        danger
        loading={remover.isPending}
        onConfirm={() => removendo && remover.mutate(removendo)}
      />
    </SectionPage>
  )
}
