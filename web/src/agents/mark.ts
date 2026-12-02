/**
 * Marca visual do agente no catálogo.
 *
 * Sem avatar enviado pelo usuário, o card precisa de algo que distinga um
 * agente do outro na varredura visual. Gerar a cor a partir do slug dá duas
 * propriedades que importam: é estável (o mesmo agente tem sempre a mesma
 * cor, então a memória visual funciona) e não exige cadastro.
 *
 * A paleta é fixa e escolhida contra o fundo dos dois temas — cor aleatória
 * em HSL produz combinações ilegíveis com frequência.
 */
const PALETA = [
  { bg: 'rgba(32, 96, 230, 0.16)', fg: '#4d8bff' },
  { bg: 'rgba(16, 163, 127, 0.16)', fg: '#19c49b' },
  { bg: 'rgba(168, 85, 247, 0.16)', fg: '#c084fc' },
  { bg: 'rgba(236, 72, 153, 0.15)', fg: '#f472b6' },
  { bg: 'rgba(245, 158, 11, 0.16)', fg: '#f0a92c' },
  { bg: 'rgba(6, 182, 212, 0.16)', fg: '#22d3ee' },
  { bg: 'rgba(99, 102, 241, 0.17)', fg: '#818cf8' },
  { bg: 'rgba(239, 68, 68, 0.15)', fg: '#f87171' },
] as const

export interface Mark {
  initials: string
  bg: string
  fg: string
}

/** Hash determinístico e estável entre sessões — `String.hashCode` do Java,
 *  pequeno o bastante para não justificar dependência. */
function hash(texto: string): number {
  let h = 0
  for (let i = 0; i < texto.length; i += 1) {
    h = (h * 31 + texto.charCodeAt(i)) | 0
  }
  return Math.abs(h)
}

/** Iniciais a partir do nome: duas letras de palavras diferentes quando há
 *  mais de uma palavra, senão as duas primeiras letras. */
export function initials(name: string): string {
  const palavras = name
    .split(/[\s\-_]+/)
    .filter((p) => /[\p{L}\p{N}]/u.test(p))
    .slice(0, 2)
  if (palavras.length === 0) return '??'
  if (palavras.length === 1) return palavras[0]!.slice(0, 2).toUpperCase()
  return palavras.map((p) => p[0]!).join('').toUpperCase()
}

export function mark(slug: string, name: string): Mark {
  const cor = PALETA[hash(slug) % PALETA.length]!
  return { initials: initials(name), bg: cor.bg, fg: cor.fg }
}
