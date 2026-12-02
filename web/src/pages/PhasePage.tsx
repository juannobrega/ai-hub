import type { ReactNode } from 'react'
import { EmptyState } from '../components/EmptyState'
import { SectionPage } from '../layout/SectionPage'

/**
 * Página de uma entidade que ainda não existe. Diz o que a entidade **é** e em
 * que fase chega — em vez de uma tela vazia que não ensina nada.
 */
export function PhasePage({
  title,
  icon,
  phase,
  concept,
}: {
  title: string
  icon: ReactNode
  phase: string
  concept: string
}) {
  return (
    <SectionPage title={title}>
      <div className="panel">
        <EmptyState icon={icon} title={`${title} chegam na fase ${phase}`} description={concept} />
      </div>
    </SectionPage>
  )
}
