import { describe, expect, it } from 'vitest'
import { booleano, lista, numero, objeto, texto } from './sse'

describe('leitura de campos de evento SSE', () => {
  it('lê string só quando é string', () => {
    expect(texto({ a: 'x' }, 'a')).toBe('x')
    expect(texto({ a: 3 }, 'a')).toBeNull()
    expect(texto({}, 'a')).toBeNull()
  })

  it('aceita número vindo como string — Decimal do backend serializa assim', () => {
    expect(numero({ c: '0.0042' }, 'c')).toBe(0.0042)
    expect(numero({ c: 7 }, 'c')).toBe(7)
  })

  it('rejeita número impossível em vez de propagar NaN', () => {
    expect(numero({ c: 'abc' }, 'c')).toBeNull()
    expect(numero({ c: '' }, 'c')).toBeNull()
    expect(numero({ c: Number.NaN }, 'c')).toBeNull()
    expect(numero({ c: null }, 'c')).toBeNull()
  })

  it('só considera verdadeiro o booleano verdadeiro', () => {
    expect(booleano({ f: true }, 'f')).toBe(true)
    // 'false' e 1 vindos de um payload torto não viram true.
    expect(booleano({ f: 'true' }, 'f')).toBe(false)
    expect(booleano({ f: 1 }, 'f')).toBe(false)
    expect(booleano({}, 'f')).toBe(false)
  })

  it('distingue objeto de array e de null', () => {
    expect(objeto({ o: { k: 1 } }, 'o')).toEqual({ k: 1 })
    expect(objeto({ o: [1, 2] }, 'o')).toBeNull()
    expect(objeto({ o: null }, 'o')).toBeNull()
  })

  it('devolve lista vazia quando o campo não é array', () => {
    expect(lista({ l: [1] }, 'l')).toEqual([1])
    expect(lista({ l: 'nao' }, 'l')).toEqual([])
    expect(lista({}, 'l')).toEqual([])
  })
})
