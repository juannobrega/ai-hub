import { useId } from 'react'

/**
 * Atividade dos últimos dias, em traço.
 *
 * Sem eixo, sem rótulo, sem interação: num card, a sparkline responde "esse
 * agente está vivo?" e nada mais. Quem precisa do número abre a linha do
 * tempo ou o monitoramento.
 *
 * Fica vermelha quando houve falha no período — a forma da curva não
 * distingue execução que deu certo de execução que quebrou, e é a segunda
 * que a pessoa precisa ver sem procurar.
 */
export function Sparkline({
  values,
  errors = [],
  width = 72,
  height = 22,
}: {
  values: number[]
  errors?: number[]
  width?: number
  height?: number
}) {
  const id = useId()
  if (values.length < 2) return null

  const maximo = Math.max(...values, 1)
  const passo = width / (values.length - 1)
  const pontos = values.map((v, i) => {
    const x = i * passo
    // 1.5px de respiro em cima e embaixo: sem isso, o pico encosta na borda
    // e o traço parece cortado.
    const y = height - 1.5 - (v / maximo) * (height - 3)
    return [x, y] as const
  })

  const linha = pontos.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  const area = `${linha} L${width} ${height} L0 ${height} Z`
  const comFalha = errors.some((e) => e > 0)
  const cor = comFalha ? 'var(--error)' : 'var(--ok)'
  const total = values.reduce((s, v) => s + v, 0)

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={
        comFalha
          ? `${total} execuções em 7 dias, com falhas`
          : `${total} execuções em 7 dias, sem falhas`
      }
    >
      <defs>
        <linearGradient id={`${id}-g`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={cor} stopOpacity="0.22" />
          <stop offset="100%" stopColor={cor} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${id}-g)`} />
      <path
        d={linha}
        fill="none"
        stroke={cor}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
