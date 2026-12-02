import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown } from './Markdown'

// Trecho real de uma resposta do agente planejador — é esse formato que a
// tela precisa aguentar, não um Markdown de exemplo.
const RESPOSTA = `# Relatório de Viagem

> **Atenção**: valores **estimados**.

| Item | Valor |
|---|---|
| Passagem | R$ 1.200,00 |
| Hospedagem | R$ 320,00 |

- Faltam **10 dias**
- Limite: R$ 600/dia

Veja em [política](https://exemplo.com/politica).
`

describe('Markdown da resposta', () => {
  it('rende a estrutura que o modelo escreve', () => {
    render(<Markdown>{RESPOSTA}</Markdown>)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Relatório de Viagem')
    // Tabela só sai com remark-gfm: sem o plugin, viraria texto com pipes.
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Valor' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'R$ 1.200,00' })).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByRole('blockquote')).toHaveTextContent('valores estimados')
  })

  it('abre link externo sem vazar referrer', () => {
    render(<Markdown>{RESPOSTA}</Markdown>)
    const link = screen.getByRole('link', { name: 'política' })
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
  })

  it('não executa HTML bruto vindo do modelo', () => {
    render(<Markdown>{'<img src=x onerror="window.__x=1">texto'}</Markdown>)
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByText(/texto/)).toBeInTheDocument()
  })
})
