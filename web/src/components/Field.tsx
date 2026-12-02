import { useId, type InputHTMLAttributes, type ReactNode } from 'react'
import styles from './Field.module.css'

type Props = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  help?: ReactNode
  error?: string
  mono?: boolean
  /** Controle à direita do campo — o botão de revelar senha, por exemplo. */
  trailing?: ReactNode
}

/** Rótulo acima, nunca placeholder como rótulo: o placeholder some ao digitar
 *  e quem volta ao formulário perde a referência do que é cada campo. */
export function Field({ label, help, error, id, mono, trailing, required, className, ...rest }: Props) {
  const autoId = useId()
  const inputId = id ?? autoId
  const describedBy = error ? `${inputId}-error` : help ? `${inputId}-help` : undefined

  const input = (
    <input
      className={[styles.input, mono ? styles.mono : '', className ?? ''].filter(Boolean).join(' ')}
      id={inputId}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      required={required}
      {...rest}
    />
  )

  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={inputId}>
        {label}
        {required ? <span className={styles.required} aria-hidden> *</span> : null}
      </label>
      {trailing ? (
        <div className={styles.row}>
          {input}
          {trailing}
        </div>
      ) : (
        input
      )}
      {error ? (
        <span className={styles.error} id={`${inputId}-error`} role="alert">
          {error}
        </span>
      ) : help ? (
        <span className={styles.help} id={`${inputId}-help`}>
          {help}
        </span>
      ) : null}
    </div>
  )
}

/** Envoltório para quando o controle não é um `input` — Select, Switch. */
export function Labeled({
  label,
  htmlFor,
  help,
  required,
  children,
}: {
  label: string
  htmlFor?: string
  help?: ReactNode
  required?: boolean
  children: ReactNode
}) {
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={htmlFor}>
        {label}
        {required ? <span className={styles.required} aria-hidden> *</span> : null}
      </label>
      {children}
      {help ? <span className={styles.help}>{help}</span> : null}
    </div>
  )
}
