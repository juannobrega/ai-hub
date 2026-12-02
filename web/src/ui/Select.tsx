import * as S from '@radix-ui/react-select'
import type { ReactNode } from 'react'
import styles from './Select.module.css'

export interface SelectOption {
  value: string
  label: ReactNode
  hint?: string
  disabled?: boolean
}

/**
 * Seleção de uma opção entre poucas. Aceita rótulo em JSX porque o seletor de
 * provedor mostra o ícone da marca junto do nome — e reconhecer a marca é mais
 * rápido que ler.
 */
export function Select({
  value,
  onValueChange,
  options,
  placeholder,
  disabled,
  id,
  ...rest
}: {
  value: string
  onValueChange: (next: string) => void
  options: SelectOption[]
  placeholder?: string
  disabled?: boolean
  id?: string
  'aria-label': string
}) {
  return (
    <S.Root value={value} onValueChange={onValueChange} disabled={disabled}>
      <S.Trigger className={styles.trigger} id={id} {...rest}>
        <S.Value placeholder={placeholder} />
        <S.Icon className={styles.chevron}>
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
            <path d="m6 9 6 6 6-6" />
          </svg>
        </S.Icon>
      </S.Trigger>
      <S.Portal>
        <S.Content className={styles.content} position="popper" sideOffset={4}>
          <S.Viewport className={styles.viewport}>
            {options.map((option) => (
              <S.Item
                key={option.value}
                value={option.value}
                disabled={option.disabled}
                className={styles.item}
              >
                <S.ItemText>{option.label}</S.ItemText>
                {option.hint ? <span className={styles.hint}>{option.hint}</span> : null}
              </S.Item>
            ))}
          </S.Viewport>
        </S.Content>
      </S.Portal>
    </S.Root>
  )
}
