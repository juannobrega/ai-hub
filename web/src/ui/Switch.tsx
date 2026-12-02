import * as S from '@radix-ui/react-switch'
import styles from './Switch.module.css'

/** Estado binário que vale mais que uma caixa de seleção: ligado/desligado
 *  com efeito imediato, sem botão de confirmar. */
export function Switch({
  checked,
  onCheckedChange,
  disabled,
  ...rest
}: {
  checked: boolean
  onCheckedChange: (next: boolean) => void
  disabled?: boolean
  'aria-label': string
}) {
  return (
    <S.Root
      className={styles.root}
      checked={checked}
      onCheckedChange={onCheckedChange}
      disabled={disabled}
      {...rest}
    >
      <S.Thumb className={styles.thumb} />
    </S.Root>
  )
}
