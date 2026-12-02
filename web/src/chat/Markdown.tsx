import { memo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import styles from './Markdown.module.css'

/**
 * Renderiza a resposta do agente como Markdown.
 *
 * `react-markdown` não interpreta HTML bruto — e isso é intencional aqui: o
 * texto vem de um modelo, e um modelo pode ser induzido a escrever qualquer
 * coisa. Markdown rende estrutura sem abrir essa porta.
 *
 * `memo` porque durante o streaming o componente recebe a cada delta um texto
 * só um pouco maior, e reparsear a árvore inteira a cada token trava a página
 * em respostas longas — com memo, só reparseia quando o texto muda de fato.
 */
export const Markdown = memo(function Markdown({ children }: { children: string }) {
  return (
    <div className={styles.md}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // Links do modelo abrem fora e sem passar referrer.
          a: ({ node: _node, ...props }) => (
            <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
          ),
          table: ({ node: _node, ...props }) => (
            <div className={styles.tableWrap}>
              <table {...props} />
            </div>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
})
