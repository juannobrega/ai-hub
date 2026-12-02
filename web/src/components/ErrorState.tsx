import { ApiError } from '../api/client'
import { Button } from './Button'
import styles from './EmptyState.module.css'

/** Mostra `title`, `detail` e `type` do Problem Details — nunca um genérico
 *  "algo deu errado", que não dá a ninguém o que fazer a seguir. */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const problem =
    error instanceof ApiError
      ? error.problem
      : {
          type: 'unknown',
          title: 'Erro inesperado',
          status: 0,
          detail: error instanceof Error ? error.message : String(error),
          errors: undefined,
        }

  return (
    <div className={styles.root}>
      <span className={styles.icon}>
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
          <circle cx="12" cy="12" r="9" />
          <path d="m15 9-6 6M9 9l6 6" />
        </svg>
      </span>
      <h2 className={styles.title}>{problem.title}</h2>
      <p className={styles.description}>{problem.detail}</p>
      {problem.errors?.length ? (
        <ul className={styles.fields}>
          {problem.errors.map((e) => (
            <li key={e.field}>
              <span className="mono">{e.field}</span>: {e.message}
            </li>
          ))}
        </ul>
      ) : null}
      <code className={styles.code}>
        {problem.type}
        {problem.status ? ` · HTTP ${problem.status}` : ''}
      </code>
      {onRetry ? <Button onClick={onRetry}>Tentar novamente</Button> : null}
    </div>
  )
}
