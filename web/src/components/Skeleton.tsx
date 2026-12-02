import styles from './Skeleton.module.css'

export function Skeleton({ width, height = 12 }: { width: number | string; height?: number }) {
  return <span className={styles.bar} style={{ display: 'block', width, height }} aria-hidden />
}

/** Mesma altura de linha da tabela real: sem isso o conteúdo salta quando chega. */
export function TableSkeleton({ rows = 5, cols = 4 }: { rows?: number; cols?: number }) {
  return (
    <div aria-busy="true" aria-label="Carregando">
      {Array.from({ length: rows }).map((_, r) => (
        <div className={styles.row} key={r}>
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton key={c} width={c === 0 ? 200 : 90} />
          ))}
        </div>
      ))}
    </div>
  )
}
