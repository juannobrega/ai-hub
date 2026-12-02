import * as T from '@radix-ui/react-tooltip'
import type { ReactNode } from 'react'
import styles from './Tooltip.module.css'

/**
 * Dica curta. Usada sobretudo para explicar *por que* um controle está
 * desabilitado — botão inerte sem motivo é o que mais gera chamado.
 */
export function Tooltip({
  content,
  children,
  side = 'top',
}: {
  content: ReactNode
  children: ReactNode
  side?: 'top' | 'right' | 'bottom' | 'left'
}) {
  if (!content) return <>{children}</>
  return (
    <T.Root>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content className={styles.content} side={side} sideOffset={6} collisionPadding={8}>
          {content}
          <T.Arrow className={styles.arrow} width={10} height={5} />
        </T.Content>
      </T.Portal>
    </T.Root>
  )
}

export const TooltipProvider = T.Provider
