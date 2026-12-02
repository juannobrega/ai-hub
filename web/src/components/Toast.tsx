import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { ToastContext, type ToastKind } from './toastContext'
import styles from './Toast.module.css'

interface Item {
  id: number
  message: string
  kind: ToastKind
}

const DURATION: Record<ToastKind, number> = {
  success: 4000,
  info: 5000,
  // Erro fica mais tempo: costuma trazer o que precisa ser lido com atenção,
  // e às vezes copiado.
  error: 9000,
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([])
  const nextId = useRef(1)

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((i) => i.id !== id))
  }, [])

  const show = useCallback(
    (message: string, kind: ToastKind = 'info') => {
      const id = nextId.current++
      setItems((prev) => [...prev, { id, message, kind }])
      window.setTimeout(() => dismiss(id), DURATION[kind])
    },
    [dismiss],
  )

  const api = useMemo(() => ({ show }), [show])

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className={styles.viewport} role="region" aria-live="polite" aria-label="Avisos">
        {items.map((item) => (
          <div key={item.id} className={[styles.toast, styles[item.kind]].join(' ')}>
            <span className={styles.message}>{item.message}</span>
            <button
              className={styles.close}
              onClick={() => dismiss(item.id)}
              aria-label="Fechar aviso"
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
