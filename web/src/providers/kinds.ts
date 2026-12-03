import type { ProviderKind } from '../api/types'

/**
 * Cor de cada tipo, para o tile do ícone e o seletor. São tokens porque duas
 * delas mudam com o tema — marca monocromática segue o texto, e texto escuro
 * sobre fundo escuro desaparece.
 */
export const PROVIDER_TINT: Record<ProviderKind, string> = {
  anthropic: 'var(--brand-anthropic)',
  openrouter: 'var(--brand-openrouter)',
  openai: 'var(--brand-openai)',
  custom: 'var(--brand-custom)',
}

export interface KindSpec {
  kind: ProviderKind
  label: string
  /** O que distingue este tipo, em uma frase. */
  hint: string
  /** Sugestões ao escolher o tipo, para o formulário não começar vazio. */
  suggestedSlug: string
  suggestedName: string
  baseUrlRequired: boolean
  baseUrlHint: string
  keyHint: string
  /** Se o catálogo de modelos pode ser sincronizado, e sob que condição. */
  catalog: 'public' | 'needs-key' | 'manual'
}

export const KINDS: KindSpec[] = [
  {
    kind: 'anthropic',
    label: 'Anthropic',
    hint: 'API nativa. Suporta cache de prompt, que reduz custo em instruções longas.',
    suggestedSlug: 'anthropic',
    suggestedName: 'Anthropic',
    baseUrlRequired: false,
    baseUrlHint: 'Em branco usa o endereço padrão da Anthropic.',
    keyHint: 'Começa com sk-ant-.',
    catalog: 'needs-key',
  },
  {
    kind: 'openrouter',
    label: 'OpenRouter',
    hint: 'Centenas de modelos de terceiros por uma chave só. Catálogo público.',
    suggestedSlug: 'openrouter',
    suggestedName: 'OpenRouter',
    baseUrlRequired: false,
    baseUrlHint: 'Em branco usa o endereço padrão do OpenRouter.',
    keyHint: 'Começa com sk-or-.',
    catalog: 'public',
  },
  {
    kind: 'openai',
    label: 'OpenAI',
    hint: 'API nativa da OpenAI. O catálogo reflete os modelos que a sua conta alcança.',
    suggestedSlug: 'openai',
    suggestedName: 'OpenAI',
    baseUrlRequired: false,
    baseUrlHint: 'Em branco usa https://api.openai.com/v1.',
    keyHint: 'Começa com sk- ou sk-proj-.',
    catalog: 'needs-key',
  },
  {
    kind: 'custom',
    label: 'Custom',
    hint: 'Qualquer endpoint compatível com OpenAI — vLLM, Ollama, gateway interno.',
    suggestedSlug: '',
    suggestedName: '',
    baseUrlRequired: true,
    baseUrlHint: 'Endereço do endpoint, incluindo /v1.',
    keyHint: 'A chave que o seu endpoint espera.',
    catalog: 'manual',
  },
]

export function kindSpec(kind: ProviderKind): KindSpec {
  return KINDS.find((k) => k.kind === kind) ?? KINDS[0]!
}
