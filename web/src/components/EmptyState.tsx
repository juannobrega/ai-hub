import type { ReactNode } from 'react'
import styles from './EmptyState.module.css'

/**
 * Todo estado vazio explica o **conceito** e oferece o próximo passo. "Nenhum
 * item encontrado" não ensina nada a quem abriu a tela pela primeira vez.
 */
export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode
  title: string
  description: ReactNode
  action?: ReactNode
}) {
  return (
    <div className={styles.root}>
      {icon ? <span className={styles.icon}>{icon}</span> : null}
      <h2 className={styles.title}>{title}</h2>
      <p className={styles.description}>{description}</p>
      {action}
    </div>
  )
}
