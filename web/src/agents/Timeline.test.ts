import { describe, expect, it } from 'vitest'
import type { VersionDiff } from '../api/types'
import { changesOf } from './Timeline'

const VAZIO: VersionDiff = {
  capabilities_added: [],
  capabilities_removed: [],
  capabilities_reworded: [],
  tools_added: [],
  tools_removed: [],
  model_from: null,
  model_to: null,
  fallbacks_changed: false,
  limits_changed: [],
  params_changed: [],
  prompt_delta_chars: 0,
  prompt_changed: false,
}

describe('linhas da linha do tempo', () => {
  it('não inventa mudança quando não houve', () => {
    expect(changesOf(VAZIO)).toEqual([])
  })

  it('põe o que ganhou antes do que perdeu', () => {
    const linhas = changesOf({
      ...VAZIO,
      capabilities_added: ['Gerar COBOL'],
      capabilities_removed: ['Traduzir textos'],
    })
    expect(linhas.map((l) => l.kind)).toEqual(['added', 'removed'])
  })

  it('põe capacidade antes de configuração', () => {
    // Trocar de modelo é meio; ganhar capacidade é fim.
    const linhas = changesOf({
      ...VAZIO,
      capabilities_added: ['Revisar código'],
      model_from: 'a/haiku',
      model_to: 'a/sonnet',
    })
    expect(linhas[0]!.kind).toBe('added')
    expect(linhas[1]!.kind).toBe('config')
  })

  it('não anuncia troca de modelo quando o modelo é o mesmo', () => {
    // A primeira versão vem com model_from nulo e model_to preenchido; isso
    // não é uma troca.
    expect(changesOf({ ...VAZIO, model_from: null, model_to: 'a/sonnet' })).toEqual([])
    expect(changesOf({ ...VAZIO, model_from: 'a/s', model_to: 'a/s' })).toEqual([])
  })

  it('distingue reescrita de ganho', () => {
    const linhas = changesOf({ ...VAZIO, capabilities_reworded: ['Esclarecer dúvidas'] })
    expect(linhas[0]!.kind).toBe('reworded')
    expect(linhas[0]!.sign).toBe('~')
  })
})
