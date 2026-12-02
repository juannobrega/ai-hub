import * as Popover from '@radix-ui/react-popover'
import { useMemo, useRef, useState } from 'react'
import styles from './Combobox.module.css'

export interface ComboboxOption {
  value: string
  label: string
  hint?: string
}

/**
 * Busca-e-escolhe sobre uma lista longa.
 *
 * Um `select` com 465 modelos é inutilizável: a escolha depende de digitar
 * parte do nome. A navegação por setas e Enter é obrigatória — esta é a tela
 * em que mais se escolhe item, e tirar a mão do teclado a cada escolha custa.
 */
export function Combobox({
  options,
  onSelect,
  placeholder = 'escolher',
  searchPlaceholder = 'buscar',
  emptyLabel = 'Nada encontrado.',
  loading,
  disabled,
  ...rest
}: {
  options: ComboboxOption[]
  onSelect: (value: string) => void
  placeholder?: string
  searchPlaceholder?: string
  emptyLabel?: string
  loading?: boolean
  disabled?: boolean
  'aria-label': string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const listRef = useRef<HTMLDivElement>(null)

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    const result = q ? options.filter((o) => o.label.toLowerCase().includes(q)) : options
    return result.slice(0, 200)
  }, [options, query])

  function choose(value: string) {
    onSelect(value)
    setOpen(false)
    setQuery('')
    setActive(0)
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((prev) => {
        const next = event.key === 'ArrowDown' ? prev + 1 : prev - 1
        const clamped = Math.max(0, Math.min(filtered.length - 1, next))
        listRef.current?.children[clamped]?.scrollIntoView({ block: 'nearest' })
        return clamped
      })
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const option = filtered[active]
      if (option) choose(option.value)
    }
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className={styles.trigger} disabled={disabled || loading} {...rest}>
        <span>{loading ? 'carregando…' : placeholder}</span>
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className={styles.content} align="start" sideOffset={4} collisionPadding={8}>
          <input
            autoFocus
            className={styles.search}
            placeholder={searchPlaceholder}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setActive(0)
            }}
            onKeyDown={onKeyDown}
          />
          <div className={styles.list} ref={listRef} role="listbox">
            {filtered.length === 0 ? (
              <p className={styles.empty}>{emptyLabel}</p>
            ) : (
              filtered.map((option, index) => (
                <button
                  key={option.value}
                  type="button"
                  role="option"
                  aria-selected={index === active}
                  className={[styles.option, index === active ? styles.active : ''].join(' ')}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => choose(option.value)}
                >
                  <span className={styles.label}>{option.label}</span>
                  {option.hint ? <span className={styles.hint}>{option.hint}</span> : null}
                </button>
              ))
            )}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
