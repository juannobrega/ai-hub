import type { Provider } from '../api/types'

/**
 * Por que um provedor não pode entrar na cadeia de fallback.
 *
 * Mora aqui, fora do componente, porque é regra — e regra precisa de teste.
 * A mensagem vai para o tooltip do interruptor desativado: controle inerte
 * sem motivo explicado é o que mais gera chamado.
 */
export function blockedReason(provider: Provider): string | undefined {
  if (!provider.credential_hint) return 'Falta a chave de API.'
  if (provider.chain_length === 0) return 'Nenhum modelo na cadeia de chamada.'
  return undefined
}

/** Está pronto para receber chamada? */
export function isReady(provider: Provider): boolean {
  return provider.enabled && blockedReason(provider) === undefined
}

/**
 * Posição de cada provedor na cadeia, contando **só os que entram nela**.
 *
 * A distinção importa: a lista mostra todos os provedores em ordem de
 * prioridade, mas "2º da cadeia" tem de significar que ele é o segundo a
 * receber chamada — não o segundo da tabela.
 */
export function chainPositions(orderedByPriority: Provider[]): Map<string, number> {
  const positions = new Map<string, number>()
  orderedByPriority.filter(isReady).forEach((provider, index) => {
    positions.set(provider.id, index)
  })
  return positions
}

/** Ordena como a execução ordena: prioridade, e o slug desempata. */
export function byPriority(providers: Provider[]): Provider[] {
  return [...providers].sort((a, b) => a.priority - b.priority || a.slug.localeCompare(b.slug))
}

/**
 * Prioridades a aplicar depois de reordenar.
 *
 * Múltiplos de 10 deixam espaço entre eles: inserir um provedor no meio
 * depois não obriga a renumerar a lista inteira.
 */
export function prioritiesFor(ordered: Provider[]): { slug: string; priority: number }[] {
  return ordered.map((p, index) => ({ slug: p.slug, priority: (index + 1) * 10 }))
}

/** Move um item mantendo o resto da ordem. */
export function moved<T>(items: T[], from: number, direction: -1 | 1): T[] {
  const to = from + direction
  if (to < 0 || to >= items.length) return items
  const next = [...items]
  const [item] = next.splice(from, 1)
  if (item) next.splice(to, 0, item)
  return next
}
