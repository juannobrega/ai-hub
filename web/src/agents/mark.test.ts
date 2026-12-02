import { describe, expect, it } from 'vitest'
import { initials, mark } from './mark'

describe('marca do agente', () => {
  it('tira uma letra de cada palavra', () => {
    expect(initials('Consultor COBOL Mainframe')).toBe('CC')
    expect(initials('gerador-cobol-mainframe')).toBe('GC')
  })

  it('usa duas letras quando o nome é uma palavra só', () => {
    expect(initials('DataLens')).toBe('DA')
  })

  it('não quebra com nome só de símbolos', () => {
    expect(initials('--')).toBe('??')
    expect(initials('')).toBe('??')
  })

  it('mantém a cor estável para o mesmo slug', () => {
    // A memória visual do catálogo depende disso: o agente não pode trocar
    // de cor entre um carregamento e outro.
    expect(mark('consultor-cobol', 'X').bg).toBe(mark('consultor-cobol', 'Y').bg)
  })

  it('separa agentes de nomes parecidos', () => {
    const a = mark('gerador-cobol-mainframe', 'Gerador COBOL')
    const b = mark('consultor-cobol-mainframe', 'Consultor COBOL')
    expect(a.bg).not.toBe(b.bg)
  })
})
