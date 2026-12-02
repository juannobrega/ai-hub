const CHAVE = 'ai-hub:agents-view'

export type ViewMode = 'cards' | 'list'

/** A preferência de visualização persiste porque é um hábito, não uma escolha
 *  por sessão: quem trabalha em lista não quer reescolher a cada visita. */
export function loadViewMode(): ViewMode {
  try {
    return localStorage.getItem(CHAVE) === 'list' ? 'list' : 'cards'
  } catch {
    return 'cards'
  }
}

export function saveViewMode(mode: ViewMode): void {
  try {
    localStorage.setItem(CHAVE, mode)
  } catch {
    /* navegador sem storage: a escolha vale só nesta sessão */
  }
}
