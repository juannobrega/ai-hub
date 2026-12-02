import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import styles from './SectionPage.module.css'

export interface Back {
  to: string
  label: string
}

/** Cabeçalho padronizado de página. Igual em todas as seções, para que quem
 *  aprendeu uma saiba se orientar na próxima.
 *
 *  `icon` e `back` servem às páginas de entidade: uma entidade precisa de
 *  marca própria para ser reconhecida, e de volta para a lista de onde veio.
 */
export function SectionPage({
  title,
  description,
  actions,
  meta,
  icon,
  back,
  children,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  meta?: ReactNode
  icon?: ReactNode
  back?: Back
  children: ReactNode
}) {
  return (
    <>
      <header className={styles.header}>
        {back ? (
          <Link to={back.to} className={styles.back}>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d="M15 19l-7-7 7-7" />
            </svg>
            {back.label}
          </Link>
        ) : null}
        <div className={styles.top}>
          <div className={styles.identity}>
            {icon ? <div className={styles.icon}>{icon}</div> : null}
            <div style={{ minWidth: 0 }}>
              <h1 className={styles.title}>{title}</h1>
              {description ? <p className={styles.description}>{description}</p> : null}
            </div>
          </div>
          {actions ? <div className={styles.actions}>{actions}</div> : null}
        </div>
        {meta ? <div className={styles.meta}>{meta}</div> : null}
      </header>
      <div className={styles.content}>{children}</div>
    </>
  )
}
