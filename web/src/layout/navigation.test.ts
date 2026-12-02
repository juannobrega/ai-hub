import { describe, expect, it } from 'vitest'
import { isActive, visibleGroups } from './navigation'

describe('item ativo', () => {
  it('a raiz só casa exatamente', () => {
    // Sem isso "Início" fica destacado em toda a aplicação, e a navegação
    // deixa de dizer onde a pessoa está.
    expect(isActive('/', '/')).toBe(true)
    expect(isActive('/config/provedores', '/')).toBe(false)
  })

  it('demais rotas casam sub-rotas', () => {
    expect(isActive('/config/provedores', '/config/provedores')).toBe(true)
    expect(isActive('/config/provedores/abc', '/config/provedores')).toBe(true)
    expect(isActive('/config/credenciais', '/config/provedores')).toBe(false)
  })

  it('não casa por prefixo de texto', () => {
    // "/agentes-antigos" não é sub-rota de "/agentes".
    expect(isActive('/agentes-antigos', '/agentes')).toBe(false)
  })
})

describe('grupos por papel', () => {
  it('esconde Configurações de quem não administra', () => {
    const paraViewer = visibleGroups('viewer').map((g) => g.id)
    expect(paraViewer).not.toContain('config')
    expect(paraViewer).toContain('catalogo')
  })

  it('mostra Configurações para platform e admin', () => {
    expect(visibleGroups('platform').map((g) => g.id)).toContain('config')
    expect(visibleGroups('admin').map((g) => g.id)).toContain('config')
  })
})
