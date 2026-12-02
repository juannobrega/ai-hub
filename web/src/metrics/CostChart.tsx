import { useId } from 'react'
import type { CostPoint } from '../api/types'
import { usd } from '../components/format'
import { Tooltip } from '../ui/Tooltip'
import styles from './CostChart.module.css'

const ALTURA = 160
const EIXO = 16

/**
 * Custo por dia, em barras.
 *
 * SVG à mão em vez de biblioteca de gráficos: são barras com um eixo. Uma
 * dependência de gráfico aqui custaria mais em bytes e em superfície do que
 * o gráfico inteiro.
 *
 * Dias sem execução aparecem como traço cinza na base, e não como ausência:
 * um gráfico que pula o dia vazio comprime o eixo e inventa uma tendência.
 */
export function CostChart({ series }: { series: CostPoint[] }) {
  const id = useId()
  const valores = series.map((p) => Number(p.cost_usd ?? 0))
  const maximo = Math.max(...valores, 0.0001)
  const largura = Math.max(series.length, 1)
  // viewBox em unidades de "um dia" de largura; o SVG escala sozinho.
  const passo = 100 / largura
  const barra = Math.max(passo * 0.62, 0.6)
  const util = ALTURA - EIXO

  const picos = [maximo, maximo / 2]

  return (
    <div className={styles.wrap}>
      <svg
        className={styles.chart}
        viewBox={`0 0 100 ${ALTURA}`}
        preserveAspectRatio="none"
        role="img"
        aria-labelledby={`${id}-t`}
      >
        <title id={`${id}-t`}>
          Custo diário em dólares, dos últimos {series.length} dias. Máximo {usd(maximo, 4)}.
        </title>
        {picos.map((v, i) => (
          <line
            key={i}
            className={styles.grid}
            x1="0"
            x2="100"
            y1={util - (v / maximo) * util}
            y2={util - (v / maximo) * util}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        <line
          className={styles.grid}
          x1="0"
          x2="100"
          y1={util}
          y2={util}
          vectorEffect="non-scaling-stroke"
        />
        {series.map((p, i) => {
          const valor = Number(p.cost_usd ?? 0)
          const h = valor > 0 ? Math.max((valor / maximo) * util, 2) : 2
          const x = i * passo + (passo - barra) / 2
          return (
            <Tooltip
              key={p.day}
              content={
                p.runs === 0
                  ? `${p.day} · sem execuções`
                  : `${p.day} · ${p.runs} ${p.runs === 1 ? 'execução' : 'execuções'} · ${usd(p.cost_usd, 4)}${p.errors > 0 ? ` · ${p.errors} com falha` : ''}`
              }
            >
              <rect
                className={[
                  styles.bar,
                  p.runs === 0 ? styles.barEmpty : '',
                  p.errors > 0 ? styles.barErr : '',
                ].join(' ')}
                x={x}
                y={util - h}
                width={barra}
                height={h}
                rx={barra * 0.18}
              />
            </Tooltip>
          )
        })}
      </svg>
      <div className={styles.legend}>
        <span>
          <span className={styles.swatch} style={{ background: 'var(--accent)' }} aria-hidden />
          custo do dia
        </span>
        <span>
          <span className={styles.swatch} style={{ background: 'var(--error)' }} aria-hidden />
          dia com falha
        </span>
        <span style={{ marginLeft: 'auto' }}>pico {usd(maximo, 4)}</span>
      </div>
    </div>
  )
}
