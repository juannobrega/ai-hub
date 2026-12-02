import { describe, expect, it } from 'vitest'
import type { Provider } from '../api/types'
import { blockedReason, byPriority, chainPositions, isReady, moved, prioritiesFor } from './chain'

function provider(over: Partial<Provider> & { slug: string }): Provider {
  return {
    id: over.slug,
    kind: 'anthropic',
    display_name: over.slug,
    base_url: null,
    credential_id: null,
    credential_slug: null,
    credential_hint: 'sk-ant-…1234',
    credential_backend: 'db',
    capabilities: {},
    config: {},
    enabled: true,
    priority: 100,
    health_status: 'ok',
    health_detail: null,
    health_checked_at: null,
    model_count: 5,
    enabled_model_count: 2,
    chain_length: 2,
    ...over,
  }
}

describe('motivo de bloqueio', () => {
  it('sem chave, o provedor não entra na cadeia', () => {
    expect(blockedReason(provider({ slug: 'a', credential_hint: null }))).toMatch(/chave/i)
  })

  it('sem modelo na cadeia, também não', () => {
    // Um provedor ativo e sem modelo seria um passo que nunca responde:
    // a cadeia pareceria maior do que é.
    expect(blockedReason(provider({ slug: 'a', chain_length: 0 }))).toMatch(/modelo/i)
  })

  it('a falta de chave tem precedência — é o que resolver primeiro', () => {
    const sem = provider({ slug: 'a', credential_hint: null, chain_length: 0 })
    expect(blockedReason(sem)).toMatch(/chave/i)
  })

  it('configurado e ativo não tem bloqueio', () => {
    expect(blockedReason(provider({ slug: 'a' }))).toBeUndefined()
    expect(isReady(provider({ slug: 'a' }))).toBe(true)
  })

  it('desativado não está pronto, mesmo sem bloqueio', () => {
    const p = provider({ slug: 'a', enabled: false })
    expect(blockedReason(p)).toBeUndefined()
    expect(isReady(p)).toBe(false)
  })
})

describe('posição na cadeia', () => {
  it('conta só quem entra nela', () => {
    const lista = [
      provider({ slug: 'primeiro', priority: 10 }),
      provider({ slug: 'sem-chave', priority: 20, credential_hint: null }),
      provider({ slug: 'segundo', priority: 30 }),
      provider({ slug: 'desligado', priority: 40, enabled: false }),
    ]
    const posicoes = chainPositions(byPriority(lista))

    expect(posicoes.get('primeiro')).toBe(0)
    expect(posicoes.get('segundo')).toBe(1)
    // Quem não entra não tem posição — e a tabela mostra "—", não um número
    // que sugeriria uma rede de segurança inexistente.
    expect(posicoes.has('sem-chave')).toBe(false)
    expect(posicoes.has('desligado')).toBe(false)
  })
})

describe('ordenação', () => {
  it('prioridade manda, e o slug desempata', () => {
    const ordenado = byPriority([
      provider({ slug: 'c', priority: 20 }),
      provider({ slug: 'a', priority: 10 }),
      provider({ slug: 'b', priority: 10 }),
    ])
    expect(ordenado.map((p) => p.slug)).toEqual(['a', 'b', 'c'])
  })
})

describe('reordenar', () => {
  it('move para cima e para baixo', () => {
    const lista = ['a', 'b', 'c']
    expect(moved(lista, 2, -1)).toEqual(['a', 'c', 'b'])
    expect(moved(lista, 0, 1)).toEqual(['b', 'a', 'c'])
  })

  it('nas bordas não faz nada', () => {
    const lista = ['a', 'b']
    expect(moved(lista, 0, -1)).toEqual(['a', 'b'])
    expect(moved(lista, 1, 1)).toEqual(['a', 'b'])
  })

  it('atribui prioridades espaçadas', () => {
    // Espaço entre elas permite inserir um provedor no meio depois sem
    // renumerar a lista inteira.
    const lista = [provider({ slug: 'a' }), provider({ slug: 'b' }), provider({ slug: 'c' })]
    expect(prioritiesFor(lista)).toEqual([
      { slug: 'a', priority: 10 },
      { slug: 'b', priority: 20 },
      { slug: 'c', priority: 30 },
    ])
  })
})
