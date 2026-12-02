import { describe, expect, it } from 'vitest'
import { DASH, plural, pricePerMtok, tokens, usd } from './format'

describe('ausência de dado', () => {
  it('nulo vira travessão, não zero', () => {
    // Num painel de custo "0,00" afirma que foi de graça, e "—" afirma que
    // não sabemos. Confundir os dois é mentir com cara de precisão.
    expect(usd(null)).toBe(DASH)
    expect(pricePerMtok(null)).toBe(DASH)
    expect(tokens(null)).toBe(DASH)
    expect(usd(0)).not.toBe(DASH)
  })

  it('valor não numérico também vira travessão', () => {
    expect(usd('não é número')).toBe(DASH)
  })
})

describe('preço por milhão de tokens', () => {
  it('usa mais casas quando o valor é pequeno', () => {
    // US$ 0,08/Mtok arredondado para duas casas vira 0,08; para 0,0008 vira
    // 0,00 — que lê como gratuito.
    expect(pricePerMtok(0.08)).toContain('0,080')
    expect(pricePerMtok(15)).toContain('15,00')
  })
})

describe('tokens', () => {
  it('abrevia janelas grandes sem perder a ordem de grandeza', () => {
    expect(tokens(200_000)).toBe('200k')
    expect(tokens(1_000_000)).toBe('1M')
    expect(tokens(512)).toBe('512')
  })
})

describe('plural', () => {
  it('concorda em número', () => {
    expect(plural(1, 'modelo')).toBe('1 modelo')
    expect(plural(3, 'modelo')).toBe('3 modelos')
    expect(plural(2, 'base', 'bases')).toBe('2 bases')
  })
})
