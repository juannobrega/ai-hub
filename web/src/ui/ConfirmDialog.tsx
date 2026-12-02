import * as Dialog from '@radix-ui/react-dialog'
import { useEffect, useState } from 'react'
import { Button } from '../components/Button'
import styles from './Dialog.module.css'

/**
 * Confirmação de ação irreversível.
 *
 * Quando `confirmWord` é dado, o botão só libera depois que a pessoa digita a
 * palavra. Reservado para o que afeta terceiros — desligar um provedor que
 * outros agentes usam, por exemplo. Pedir isso em tudo treina a digitar sem ler.
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = 'Confirmar',
  confirmWord,
  danger,
  loading,
  onConfirm,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: React.ReactNode
  confirmLabel?: string
  confirmWord?: string
  danger?: boolean
  loading?: boolean
  onConfirm: () => void
}) {
  const [typed, setTyped] = useState('')
  useEffect(() => {
    if (open) setTyped('')
  }, [open])

  const locked = confirmWord !== undefined && typed !== confirmWord

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content className={styles.content} style={{ maxWidth: 460 }}>
          <Dialog.Title className={styles.title}>{title}</Dialog.Title>
          <Dialog.Description asChild>
            <div className={styles.description}>{description}</div>
          </Dialog.Description>

          {confirmWord !== undefined ? (
            <label style={{ display: 'block', fontSize: 'var(--text-sm)' }}>
              Digite <code className="mono">{confirmWord}</code> para confirmar
              <input
                autoFocus
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                className="mono"
                style={{
                  display: 'block',
                  width: '100%',
                  height: 'var(--control-h)',
                  marginTop: 'var(--space-2)',
                  padding: '0 var(--space-3)',
                  border: '1px solid var(--control-border)',
                  borderRadius: 'var(--radius-control)',
                  background: 'var(--well-bg)',
                }}
              />
            </label>
          ) : null}

          <div className={styles.actions}>
            <Dialog.Close asChild>
              <Button type="button">Cancelar</Button>
            </Dialog.Close>
            <Button
              variant={danger ? 'danger' : 'primary'}
              loading={loading}
              disabled={locked}
              onClick={onConfirm}
            >
              {confirmLabel}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
