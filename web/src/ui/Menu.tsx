import * as M from '@radix-ui/react-dropdown-menu'
import { Tooltip } from './Tooltip'
import styles from './Menu.module.css'

export interface MenuAction {
  label: string
  onSelect: () => void
  disabled?: boolean
  /** Motivo do desabilitado, em tooltip. Item inerte sem explicação é ruído. */
  hint?: string
  danger?: boolean
  separatorBefore?: boolean
}

/** Menu de ações da linha. Tira do caminho o que é ocasional, sem esconder:
 *  cinco botões por linha transformam a tabela num painel de controle remoto. */
export function Menu({ label, actions }: { label: string; actions: MenuAction[] }) {
  return (
    <M.Root>
      <M.Trigger className={styles.trigger} aria-label={label}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12" cy="5" r="1.8" />
          <circle cx="12" cy="12" r="1.8" />
          <circle cx="12" cy="19" r="1.8" />
        </svg>
      </M.Trigger>
      <M.Portal>
        <M.Content className={styles.content} align="end" sideOffset={4} collisionPadding={8}>
          {actions.map((action) => {
            const item = (
              <M.Item
                key={action.label}
                className={[styles.item, action.danger ? styles.danger : ''].join(' ')}
                disabled={action.disabled}
                onSelect={action.onSelect}
              >
                {action.label}
              </M.Item>
            )
            return (
              <div key={action.label}>
                {action.separatorBefore ? <M.Separator className={styles.separator} /> : null}
                {action.disabled && action.hint ? (
                  <Tooltip content={action.hint} side="left">
                    <span>{item}</span>
                  </Tooltip>
                ) : (
                  item
                )}
              </div>
            )
          })}
        </M.Content>
      </M.Portal>
    </M.Root>
  )
}
