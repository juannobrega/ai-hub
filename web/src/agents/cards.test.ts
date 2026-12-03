import { describe, expect, it } from 'vitest'
import type { Agent } from '../api/types'
import { estado, humanize } from './AgentCard'
import { delta } from './Kpis'

const BASE: Agent = {
  id: '1',
  slug: 'teste',
  url_path: 'teste',
  name: 'Teste',
  description: 'x',
  owner_team_id: null,
  owner_team_slug: null,
  lifecycle: 'published',
  tags: [],
  visibility: 'workspace',
  current_version: 1,
  draft_version: null,
  model_ref: 'anthropic/claude-haiku-5-5',
  tool_count: 0,
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
  runs_7d: 0,
  cost_7d: null,
  errors_7d: 0,
  last_run_at: null,
  last_run_status: null,
  runs_prev_7d: 0,
  cost_prev_7d: null,
  runs_series: [],
  errors_series: [],
}

describe('estado mostrado no card', () => {
  it('falha ganha de publicado', () => {
    // Saber que o agente está publicado não ajuda se ele acabou de quebrar —
    // e é esse o estado que exige ação.
    const a = { ...BASE, lifecycle: 'published' as const, last_run_status: 'failed' }
    expect(estado(a).label).toBe('Falha')
  })

  it('publicado quando a última execução deu certo', () => {
    expect(estado({ ...BASE, last_run_status: 'succeeded' }).label).toBe('Publicado')
  })

  it('publicado quando ainda não houve execução', () => {
    expect(estado(BASE).label).toBe('Publicado')
  })

  it('rascunho explica que o chat não abre', () => {
    const st = estado({ ...BASE, lifecycle: 'draft' })
    expect(st.label).toBe('Rascunho')
    expect(st.explain).toContain('chat não abre')
  })
})

describe('variação entre períodos', () => {
  it('calcula a variação percentual', () => {
    expect(delta(12, 10)).toBeCloseTo(20)
    expect(delta(8, 10)).toBeCloseTo(-20)
  })

  it('devolve nulo sem base de comparação', () => {
    // "+100%" sobre um período sem nenhuma execução não informa nada, e uma
    // seta verde sem lastro é pior que nenhuma seta.
    expect(delta(5, 0)).toBeNull()
    expect(delta(0, 0)).toBeNull()
  })

  it('zera corretamente quando nada mudou', () => {
    expect(delta(10, 10)).toBe(0)
  })
})

describe('tags', () => {
  it('humaniza o snake_case que o pipeline gera', () => {
    expect(humanize('ticket_classification')).toBe('Ticket classification')
    expect(humanize('travel-planning')).toBe('Travel planning')
  })

  it('não quebra com tag vazia', () => {
    expect(humanize('')).toBe('')
  })
})
