/**
 * Marcas dos tipos de provedor.
 *
 * São glifos próprios, geométricos — não os logotipos oficiais. Reproduzir
 * marca de terceiro exigiria licença e envelheceria junto com o rebranding
 * deles; o que a interface precisa é que todos sejam distinguíveis de
 * relance, e geometria simples faz isso melhor que um logo reduzido a 17px.
 */
import type { ReactElement, SVGProps } from 'react'
import type { ProviderKind } from '../api/types'

type Props = SVGProps<SVGSVGElement>

/** Anthropic: o traço angular em A. */
function AnthropicMark(p: Props) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" {...p}>
      <path d="M8.1 4h3.3l5.6 16h-3.4l-1.15-3.5H6.9L5.75 20H2.4zm.6 9.4h3.1L10.25 8.3z" />
    </svg>
  )
}

/** OpenRouter: o roteamento — uma entrada, várias saídas. */
function OpenRouterMark(p: Props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" aria-hidden="true" {...p}>
      <path d="M2.5 12h4" />
      <path d="M6.5 12c3 0 3-6 6-6h3" />
      <path d="M6.5 12c3 0 3 6 6 6h3" />
      <circle cx="19" cy="6" r="2.2" fill="currentColor" stroke="none" />
      <circle cx="19" cy="18" r="2.2" fill="currentColor" stroke="none" />
    </svg>
  )
}

/** OpenAI: o nó de seis pontas, em traço. */
function OpenAIMark(p: Props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" aria-hidden="true" {...p}>
      <path d="M12 3.2 19.2 7.6v8.8L12 20.8 4.8 16.4V7.6z" />
      <path d="M12 3.2v8.6l7.2 4.6M12 11.8 4.8 16.4" strokeLinecap="round" />
    </svg>
  )
}

/** Custom: o encaixe — algo que você conecta. */
function CustomMark(p: Props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>
      <path d="M9 3v5M15 3v5" />
      <path d="M6.5 8h11v2.8a5.5 5.5 0 0 1-11 0z" />
      <path d="M12 16.3V21" />
    </svg>
  )
}

const MARKS: Record<ProviderKind, (p: Props) => ReactElement> = {
  anthropic: AnthropicMark,
  openrouter: OpenRouterMark,
  openai: OpenAIMark,
  custom: CustomMark,
}

export function ProviderMark({ kind, ...rest }: Props & { kind: ProviderKind }) {
  const Mark = MARKS[kind] ?? CustomMark
  return <Mark width={17} height={17} {...rest} />
}
