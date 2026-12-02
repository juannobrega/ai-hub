import { useState } from 'react'
import type { OpenQuestion } from '../api/types'
import { Button } from '../components/Button'
import { Field } from '../components/Field'
import styles from './PipelineQuestions.module.css'

/**
 * As perguntas que o pipeline não deve decidir sozinho.
 *
 * Só aparecem as críticas — aquelas cuja resposta muda comportamento ou
 * segurança. Tudo mais já virou pressuposto explícito, visível no blueprint.
 * E são perguntadas **uma vez**: o que não for respondido também vira
 * pressuposto, em vez de travar a criação.
 */
export function PipelineQuestions({
  questions,
  pending,
  onAnswer,
}: {
  questions: OpenQuestion[]
  pending: boolean
  onAnswer: (answers: Record<string, string>) => void
}) {
  const [respostas, setRespostas] = useState<Record<string, string>>({})

  const completo = questions.every((q) => (respostas[q.id] ?? '').trim().length > 0)

  return (
    <div className={styles.panel}>
      <h2 className={styles.heading}>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
          <circle cx="12" cy="12" r="9" />
          <path d="M9.5 9a2.5 2.5 0 1 1 3.2 2.4c-.6.2-1 .8-1 1.4v.4M12 17h.01" />
        </svg>
        {questions.length === 1 ? 'Uma pergunta antes de seguir' : `${questions.length} perguntas antes de seguir`}
      </h2>
      <p className={styles.sub}>
        São as decisões que mudariam o comportamento do agente de forma
        relevante. O resto o pipeline decidiu sozinho, e você pode conferir
        cada escolha no projeto ao final.
      </p>

      {questions.map((q) => (
        <div className={styles.question} key={q.id}>
          <div className={styles.prompt}>{q.question}</div>
          <div className={styles.why}>{q.why}</div>

          {q.options.length > 0 ? (
            <div className={styles.options}>
              {q.options.map((opcao) => (
                <button
                  key={opcao}
                  type="button"
                  onClick={() => setRespostas((r) => ({ ...r, [q.id]: opcao }))}
                  className={[
                    styles.option,
                    respostas[q.id] === opcao ? styles.chosen : '',
                  ].join(' ')}
                >
                  {opcao}
                </button>
              ))}
            </div>
          ) : null}

          <div className={styles.free}>
            <Field
              label={q.options.length > 0 ? 'Ou responda com suas palavras' : 'Sua resposta'}
              value={respostas[q.id] ?? ''}
              onChange={(e) => setRespostas((r) => ({ ...r, [q.id]: e.target.value }))}
              placeholder="…"
            />
          </div>
        </div>
      ))}

      <div className={styles.actions}>
        <Button
          variant="primary"
          disabled={!completo}
          loading={pending}
          onClick={() => onAnswer(respostas)}
        >
          Responder e continuar
        </Button>
      </div>
    </div>
  )
}
