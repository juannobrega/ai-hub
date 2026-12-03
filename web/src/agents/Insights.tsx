import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { AgentInsights } from '../api/types'
import { Button } from '../components/Button'
import styles from './Insights.module.css'

const ORDEM: Record<string, string> = { high: 'high', medium: 'medium', low: 'low' }

/**
 * O que a operação do agente revela, com a evidência ao lado.
 *
 * A proposta de evolução fica atrás de um clique e mostra o texto antes de
 * enviar: é um pedido que vai gerar uma versão nova e custar dinheiro, e
 * quem aperta precisa ver o que está pedindo. A plataforma observa e propõe;
 * decidir continua sendo de quem lê.
 */
export function Insights({ data, slug }: { data: AgentInsights; slug: string }) {
  const navigate = useNavigate()
  const [aberto, setAberto] = useState<string | null>(null)

  if (data.runs === 0) {
    return (
      <p className={styles.clean}>
        Nenhuma execução nos últimos {data.days} dias — sem dados para analisar.
      </p>
    )
  }
  if (data.insights.length === 0) {
    return (
      <p className={styles.clean}>
        Nada a apontar em {data.runs} {data.runs === 1 ? 'execução' : 'execuções'}: sem
        falhas, sem respostas cortadas e sem ferramenta chamada errado.
      </p>
    )
  }

  return (
    <div className={styles.list}>
      {data.insights.map((i) => (
        <div key={`${i.kind}-${i.title}`} className={styles.item}>
          <span className={[styles.bar, styles[ORDEM[i.severity] ?? 'low']].join(' ')} aria-hidden />
          <div className={styles.body}>
            <div className={styles.title}>{i.title}</div>
            <p className={styles.detail}>{i.detail}</p>

            {i.evidence.length > 0 ? (
              <div className={styles.evidence}>
                {i.evidence.map((e, n) => (
                  <div key={n}>{e}</div>
                ))}
              </div>
            ) : null}

            {i.suggestion ? (
              aberto === i.kind ? (
                <>
                  <p className={styles.proposal}>{i.suggestion}</p>
                  <div className={styles.actions}>
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() =>
                        navigate(
                          `/agentes/novo?evoluir=${slug}&pedido=${encodeURIComponent(i.suggestion)}`,
                        )
                      }
                    >
                      Evoluir com este pedido
                    </Button>{' '}
                    <Button size="sm" variant="ghost" onClick={() => setAberto(null)}>
                      Fechar
                    </Button>
                  </div>
                </>
              ) : (
                <div className={styles.actions}>
                  <Button size="sm" onClick={() => setAberto(i.kind)}>
                    Ver proposta de correção
                  </Button>
                </div>
              )
            ) : null}
          </div>
        </div>
      ))}
    </div>
  )
}
