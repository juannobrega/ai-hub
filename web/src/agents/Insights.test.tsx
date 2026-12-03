import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { AgentInsights } from '../api/types'
import { Insights } from './Insights'

// Achados reais do agente viagem-corporativa, como a API os devolve.
const DADOS: AgentInsights = {
  agent_slug: 'viagem-corporativa',
  days: 7,
  runs: 12,
  insights: [
    {
      kind: 'iteration_ceiling',
      severity: 'high',
      title: 'O agente esbarra no teto de iterações',
      detail: '1 de 12 execução parou por atingir o limite de idas e voltas.',
      evidence: ['Teto de 3 iterações atingido.'],
      suggestion: 'O agente está ficando preso em ciclos de ferramenta.',
      affected_runs: 1,
    },
    {
      kind: 'fallback',
      severity: 'low',
      title: 'O modelo primário está falhando',
      detail: '2 de 12 execuções foram atendidas por fallback.',
      evidence: [],
      suggestion: '',
      affected_runs: 2,
    },
  ],
}

function montar(data: AgentInsights) {
  return render(
    <MemoryRouter>
      <Insights data={data} slug="viagem-corporativa" />
    </MemoryRouter>,
  )
}

describe('achados da operação', () => {
  it('mostra o achado com a evidência que o sustenta', () => {
    montar(DADOS)
    expect(screen.getByText(/esbarra no teto de iterações/)).toBeInTheDocument()
    expect(screen.getByText(/Teto de 3 iterações atingido/)).toBeInTheDocument()
  })

  it('esconde a proposta até alguém pedir para ver', async () => {
    // Evoluir gera uma versão nova e custa dinheiro: o texto do pedido
    // aparece antes de qualquer botão que o envie.
    montar(DADOS)
    expect(screen.queryByText(/preso em ciclos de ferramenta/)).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /ver proposta/i }))
    expect(screen.getByText(/preso em ciclos de ferramenta/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /evoluir com este pedido/i })).toBeInTheDocument()
  })

  it('não oferece evoluir para problema que não é do agente', () => {
    // Fallback é provedor fora do ar; mudar o prompt não resolve.
    montar({ ...DADOS, insights: [DADOS.insights[1]!] })
    expect(screen.queryByRole('button', { name: /ver proposta/i })).not.toBeInTheDocument()
  })

  it('distingue "sem dados" de "nada a apontar"', () => {
    const { unmount } = montar({ ...DADOS, runs: 0, insights: [] })
    expect(screen.getByText(/sem dados para analisar/i)).toBeInTheDocument()
    unmount()

    montar({ ...DADOS, insights: [] })
    expect(screen.getByText(/Nada a apontar em 12 execuções/)).toBeInTheDocument()
  })
})
