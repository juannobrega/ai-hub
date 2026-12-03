import type { ReactNode } from 'react'
import type { Agent } from '../api/types'
import { usd } from '../components/format'
import { Tooltip } from '../ui/Tooltip'
import styles from './Kpis.module.css'

/** Variação entre duas janelas de 7 dias.
 *
 *  `null` quando não há base de comparação: um "+100%" sobre período sem
 *  nenhuma execução não informa nada, e uma seta verde sem lastro é pior que
 *  nenhuma seta. */
export function delta(atual: number, anterior: number): number | null {
  if (anterior <= 0) return null
  return ((atual - anterior) / anterior) * 100
}

function Delta({ valor }: { valor: number | null }) {
  // Sem base de comparação não há seta e não há traço: um "—" solto ao lado
  // do número parece defeito, e a explicação já está no tooltip do rótulo.
  if (valor === null) return null
  const sobe = valor >= 0
  return (
    <span className={[styles.delta, sobe ? styles.up : styles.down].join(' ')}>
      {sobe ? '↑' : '↓'} {sobe ? '+' : ''}
      {valor.toFixed(0)}%
    </span>
  )
}

function Kpi({
  icon,
  label,
  value,
  delta: variacao,
  explain,
}: {
  icon: ReactNode
  label: string
  value: string
  delta?: number | null
  explain: string
}) {
  return (
    <div className={styles.card}>
      <span className={styles.icon} aria-hidden>
        {icon}
      </span>
      <div className={styles.body}>
        <Tooltip
          content={
            variacao === null
              ? `${explain} Sem período anterior com execuções para comparar.`
              : explain
          }
        >
          <div className={styles.label}>{label}</div>
        </Tooltip>
        <div className={styles.valueRow}>
          <span className={styles.value}>{value}</span>
          {variacao !== undefined && variacao !== null ? <Delta valor={variacao} /> : null}
        </div>
      </div>
    </div>
  )
}

const I = { width: 19, height: 19, fill: 'none', stroke: 'currentColor', strokeWidth: 1.8 }

export function Kpis({ agents }: { agents: Agent[] }) {
  const execucoes = agents.reduce((s, a) => s + a.runs_7d, 0)
  const anteriores = agents.reduce((s, a) => s + a.runs_prev_7d, 0)
  const erros = agents.reduce((s, a) => s + a.errors_7d, 0)

  // Custo soma só o apurado, e `null` quando nada foi apurado — zero diria
  // que rodou de graça.
  const comCusto = agents.filter((a) => a.cost_7d !== null)
  const custo = comCusto.length ? comCusto.reduce((s, a) => s + Number(a.cost_7d), 0) : null
  const custoAnterior = agents
    .filter((a) => a.cost_prev_7d !== null)
    .reduce((s, a) => s + Number(a.cost_prev_7d), 0)

  const publicados = agents.filter((a) => a.lifecycle === 'published').length
  const sucesso = execucoes > 0 ? ((execucoes - erros) / execucoes) * 100 : null

  return (
    <div className={styles.row}>
      <Kpi
        icon={
          <svg {...I} viewBox="0 0 24 24">
            <rect x="3" y="8" width="18" height="12" rx="2.5" />
            <path d="M12 8V4M8 14h.01M16 14h.01" strokeLinecap="round" />
          </svg>
        }
        label="Total de agentes"
        value={String(agents.length)}
        explain={`${publicados} publicado(s), ${agents.length - publicados} em rascunho.`}
      />
      <Kpi
        icon={
          <svg {...I} viewBox="0 0 24 24">
            <path d="M7 4.5v15l12-7.5z" strokeLinejoin="round" />
          </svg>
        }
        label="Execuções (7 dias)"
        value={String(execucoes)}
        delta={delta(execucoes, anteriores)}
        explain="Execuções nos últimos 7 dias, contra os 7 anteriores."
      />
      <Kpi
        icon={
          <svg {...I} viewBox="0 0 24 24">
            <path d="m12 3 9 5-9 5-9-5 9-5Z" strokeLinejoin="round" />
            <path d="m3 13 9 5 9-5" strokeLinejoin="round" />
          </svg>
        }
        label="Custo (7 dias)"
        value={usd(custo, 4)}
        delta={custo !== null ? delta(custo, custoAnterior) : null}
        explain="Soma do custo apurado. Execuções com modelo sem preço ficam de fora."
      />
      <Kpi
        icon={
          <svg {...I} viewBox="0 0 24 24">
            <circle cx="12" cy="12" r="9" />
            <path d="m8.5 12.5 2.5 2.5 4.5-5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        }
        label="Taxa de sucesso"
        value={sucesso === null ? '—' : `${sucesso.toFixed(1)}%`}
        explain={
          sucesso === null
            ? 'Nenhuma execução no período.'
            : `${execucoes - erros} de ${execucoes} execuções terminaram sem erro.`
        }
      />
    </div>
  )
}
