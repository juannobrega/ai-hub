import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import type { Workspace } from '../api/types'
import { Badge } from '../components/StatusBadge'
import { Skeleton } from '../components/Skeleton'
import { usd } from '../components/format'
import { SectionPage } from '../layout/SectionPage'
import styles from './HomePage.module.css'

interface Readiness {
  status: string
  version: string
  checks: Record<string, { ok: boolean; error: string | null }>
}

function Dependencies() {
  const readiness = useQuery({
    queryKey: ['readyz'],
    queryFn: () => api<Readiness>('/readyz'),
    refetchInterval: 20_000,
    retry: false,
  })

  return (
    <section className={styles.card}>
      <div className={styles.cardHead}>
        <div>
          <h2 className={styles.heading}>Dependências</h2>
          <p className={styles.sub}>Verificadas a cada 20 segundos.</p>
        </div>
        {readiness.data ? (
          <Badge
            tone={readiness.data.status === 'ok' ? 'ok' : 'error'}
            label={readiness.data.status === 'ok' ? 'tudo no ar' : 'degradado'}
          />
        ) : null}
      </div>
      {readiness.isPending ? (
        <Skeleton width="100%" height={70} />
      ) : (
        <ul className={styles.deps}>
          {Object.entries(readiness.data?.checks ?? {}).map(([name, check]) => (
            <li className={styles.dep} key={name}>
              <span className={styles.depName}>{name}</span>
              <Badge tone={check.ok ? 'ok' : 'error'} label={check.ok ? 'ok' : 'falhou'} />
              {check.error ? <span className={styles.depError}>{check.error}</span> : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Defaults() {
  const workspace = useQuery({
    queryKey: ['workspace'],
    queryFn: () => api<Workspace>('/v1/workspace'),
  })

  return (
    <section className={styles.card}>
      <div className={styles.cardHead}>
        <div>
          <h2 className={styles.heading}>Tetos padrão</h2>
          <p className={styles.sub}>
            Herdados por todo agente novo. Não existe &ldquo;ilimitado&rdquo;.
          </p>
        </div>
      </div>
      {workspace.isPending || !workspace.data ? (
        <Skeleton width="100%" height={70} />
      ) : (
        <div className={styles.tiles}>
          <div className={styles.tile}>
            <div className={styles.tileLabel}>Iterações</div>
            <div className={styles.tileValue}>{workspace.data.defaults.max_iterations}</div>
          </div>
          <div className={styles.tile}>
            <div className={styles.tileLabel}>Timeout</div>
            <div className={styles.tileValue}>{workspace.data.defaults.timeout_s}s</div>
          </div>
          <div className={styles.tile}>
            <div className={styles.tileLabel}>Custo por execução</div>
            <div className={styles.tileValue}>{usd(workspace.data.defaults.max_cost_usd)}</div>
          </div>
        </div>
      )}
    </section>
  )
}

export function HomePage() {
  return (
    <SectionPage
      title="Início"
      description="Fundação e camada de provedores no ar. O catálogo de agentes é o próximo passo."
    >
      <div className={styles.grid}>
        <Dependencies />
        <Defaults />
      </div>
    </SectionPage>
  )
}
