import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { MetricsOverview } from '../api/types'
import { ErrorState } from '../components/ErrorState'
import { Skeleton } from '../components/Skeleton'
import { plural, tokens, usd } from '../components/format'
import { SectionPage } from '../layout/SectionPage'
import { CostChart } from '../metrics/CostChart'
import { Tooltip } from '../ui/Tooltip'
import styles from './MonitoringPage.module.css'

const JANELAS = ['24h', '7d', '30d', '90d'] as const
type Janela = (typeof JANELAS)[number]

function Kpi({
  label,
  value,
  hint,
  tone,
  explain,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  tone?: 'warn' | 'bad'
  explain: string
}) {
  return (
    <Tooltip content={explain}>
      <div
        className={[
          styles.kpi,
          tone === 'warn' ? styles.kpiWarn : '',
          tone === 'bad' ? styles.kpiBad : '',
        ].join(' ')}
      >
        <div className={styles.kpiLabel}>{label}</div>
        <div className={styles.kpiValue}>{value}</div>
        {hint ? <div className={styles.kpiHint}>{hint}</div> : null}
      </div>
    </Tooltip>
  )
}

function ms(valor: number | null): string {
  if (valor === null) return '—'
  return valor >= 10_000 ? `${(valor / 1000).toFixed(1)}s` : `${valor}ms`
}

export function MonitoringPage() {
  const [janela, setJanela] = useState<Janela>('7d')

  const dados = useQuery({
    queryKey: ['metrics', janela],
    queryFn: () => api<MetricsOverview>(`/v1/metrics/overview?window=${janela}`),
  })

  const m = dados.data
  const t = m?.totals
  const maiorAgente = Math.max(...(m?.by_agent ?? []).map((a) => Number(a.cost_usd ?? 0)), 0.0001)
  const maiorModelo = Math.max(...(m?.by_model ?? []).map((a) => Number(a.cost_usd ?? 0)), 0.0001)
  const taxaErro = t && t.runs > 0 ? (t.errors / t.runs) * 100 : 0
  const taxaFallback = t && t.runs > 0 ? (t.fallback_runs / t.runs) * 100 : 0

  return (
    <SectionPage
      title="Monitoramento"
      description="Custo, volume, latência e falha das chamadas. Toda execução entra aqui, venha do chat, da API, do playground ou do pipeline de criação."
      actions={
        <div className={styles.windows} role="group" aria-label="Período">
          {JANELAS.map((j) => (
            <button
              key={j}
              type="button"
              aria-pressed={janela === j}
              onClick={() => setJanela(j)}
              className={[styles.window, janela === j ? styles.windowOn : ''].join(' ')}
            >
              {j}
            </button>
          ))}
        </div>
      }
    >
      {dados.isPending ? (
        <Skeleton width="100%" height={300} />
      ) : dados.isError || !m || !t ? (
        <div className="panel">
          <ErrorState error={dados.error} onRetry={() => void dados.refetch()} />
        </div>
      ) : t.runs === 0 ? (
        <div className="panel">
          <p className={styles.empty}>Nenhuma execução nesta janela.</p>
        </div>
      ) : (
        <>
          {t.runs_without_cost > 0 ? (
            <div className={styles.warning}>
              <b>Custo incompleto.</b>
              <span>
                {plural(t.runs_without_cost, 'execução', 'execuções')} de {t.runs} não
                {t.runs_without_cost === 1 ? ' teve' : ' tiveram'} custo apurado, porque algum
                modelo usado está sem preço configurado. O total abaixo é um piso, não o gasto
                real — cadastre o preço em{' '}
                <Link to="/config/provedores">Configurações → Provedores</Link> para fechar a
                conta.
              </span>
            </div>
          ) : null}

          <div className={styles.kpis}>
            <Kpi
              label="Custo"
              value={usd(t.cost_usd, 4)}
              hint={`em ${plural(t.runs, 'execução', 'execuções')}`}
              explain="Soma do custo das execuções na janela. Só entra o que tem preço de modelo configurado."
            />
            <Kpi
              label="Tokens"
              value={tokens(t.tokens_in + t.tokens_out)}
              hint={`${tokens(t.tokens_in)} entrada · ${tokens(t.tokens_out)} saída`}
              explain="Tokens somados de entrada e saída. Entrada cresce com histórico de conversa e com prompt longo."
            />
            <Kpi
              label="Falhas"
              value={`${taxaErro.toFixed(1)}%`}
              hint={plural(t.errors, 'execução', 'execuções')}
              tone={taxaErro >= 10 ? 'bad' : taxaErro > 0 ? 'warn' : undefined}
              explain="Execuções que terminaram com erro, sobre o total da janela."
            />
            <Kpi
              label="Fallback"
              value={`${taxaFallback.toFixed(1)}%`}
              hint={plural(t.fallback_runs, 'execução', 'execuções')}
              tone={taxaFallback >= 20 ? 'bad' : taxaFallback > 0 ? 'warn' : undefined}
              explain="Execuções em que o modelo primário falhou e outro respondeu. Fallback constante é provedor primário com problema."
            />
            <Kpi
              label="Latência p95"
              value={ms(t.p95_ms)}
              hint={`mediana ${ms(t.p50_ms)}`}
              explain="95% das execuções terminaram em menos que isto. A mediana sozinha esconde a cauda que o usuário sente."
            />
          </div>

          <div className="panel">
            <div className={styles.panelHead}>
              <span className={styles.panelTitle}>Custo por dia</span>
              <span className={styles.panelHint}>últimos {m.days} dias</span>
            </div>
            <CostChart series={m.series} />
          </div>

          <div className={styles.panels}>
            <div className="panel">
              <div className={styles.panelHead}>
                <span className={styles.panelTitle}>Por agente</span>
                <span className={styles.panelHint}>quem gasta</span>
              </div>
              <table className="table">
                <thead>
                  <tr>
                    <th>Agente</th>
                    <th className="right">Runs</th>
                    <th className="right">Custo</th>
                    <th className="right">Média</th>
                  </tr>
                </thead>
                <tbody>
                  {m.by_agent.map((a) => (
                    <tr key={a.agent_id}>
                      <td>
                        <Link to={`/agentes/${a.slug}`}>{a.name}</Link>
                        <span className={styles.share} aria-hidden>
                          <span
                            className={styles.shareFill}
                            style={{
                              width: `${(Number(a.cost_usd ?? 0) / maiorAgente) * 100}%`,
                            }}
                          />
                        </span>
                      </td>
                      <td className="right num">
                        {a.runs}
                        {a.errors > 0 ? (
                          <Tooltip content={`${plural(a.errors, 'falha')} nesta janela`}>
                            <span style={{ color: 'var(--error)' }}> ·{a.errors}</span>
                          </Tooltip>
                        ) : null}
                      </td>
                      <td className="right num">
                        {usd(a.cost_usd, 4)}
                        {a.runs_without_cost > 0 ? (
                          <Tooltip
                            content={`${plural(a.runs_without_cost, 'execução', 'execuções')} sem preço de modelo — fora desta soma`}
                          >
                            <span style={{ color: 'var(--warn)' }}> *</span>
                          </Tooltip>
                        ) : null}
                      </td>
                      <td className="right num muted">{ms(a.avg_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <div className={styles.panelHead}>
                <span className={styles.panelTitle}>Por modelo</span>
                <span className={styles.panelHint}>
                  vem dos spans — um run com fallback passa por dois
                </span>
              </div>
              <table className="table">
                <thead>
                  <tr>
                    <th>Modelo</th>
                    <th className="right">Chamadas</th>
                    <th className="right">Tokens</th>
                    <th className="right">Custo</th>
                  </tr>
                </thead>
                <tbody>
                  {m.by_model.map((mo) => (
                    <tr key={`${mo.provider}/${mo.model_ref}`}>
                      <td>
                        <span className="mono">{mo.model_ref}</span>
                        <div className="muted" style={{ fontSize: 'var(--text-meta)' }}>
                          {mo.provider}
                        </div>
                        <span className={styles.share} aria-hidden>
                          <span
                            className={styles.shareFill}
                            style={{
                              width: `${(Number(mo.cost_usd ?? 0) / maiorModelo) * 100}%`,
                            }}
                          />
                        </span>
                      </td>
                      <td className="right num">{mo.calls}</td>
                      <td className="right num muted">{tokens(mo.tokens_in + mo.tokens_out)}</td>
                      <td className="right num">{usd(mo.cost_usd, 4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="panel" style={{ marginTop: 'var(--space-5)' }}>
            <div className={styles.panelHead}>
              <span className={styles.panelTitle}>Por origem</span>
              <span className={styles.panelHint}>o que dispara as chamadas</span>
            </div>
            <table className="table">
              <thead>
                <tr>
                  <th>Origem</th>
                  <th className="right">Execuções</th>
                  <th className="right">Custo</th>
                  <th className="right">Participação</th>
                </tr>
              </thead>
              <tbody>
                {m.by_trigger.map((g) => {
                  const total = Number(t.cost_usd ?? 0)
                  const parte = total > 0 ? (Number(g.cost_usd ?? 0) / total) * 100 : 0
                  return (
                    <tr key={g.source}>
                      <td className="mono">{g.source}</td>
                      <td className="right num">{g.runs}</td>
                      <td className="right num">{usd(g.cost_usd, 4)}</td>
                      <td className="right num muted">{parte.toFixed(0)}%</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </SectionPage>
  )
}
