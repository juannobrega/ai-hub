import type { ReactNode } from 'react'
import styles from './SectionPage.module.css'

/** Cabeçalho padronizado de página. Igual em todas as seções, para que quem
 *  aprendeu uma saiba se orientar na próxima. */
export function SectionPage({
  title,
  description,
  actions,
  meta,
  children,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  meta?: ReactNode
  children: ReactNode
}) {
  return (
    <>
      <header className={styles.header}>
        <div className={styles.top}>
          <div>
            <h1 className={styles.title}>{title}</h1>
            {description ? <p className={styles.description}>{description}</p> : null}
          </div>
          {actions ? <div className={styles.actions}>{actions}</div> : null}
        </div>
        {meta ? <div className={styles.meta}>{meta}</div> : null}
      </header>
      <div className={styles.content}>{children}</div>
    </>
  )
}
