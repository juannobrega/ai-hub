import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { User } from '../api/types'
import { Button } from '../components/Button'
import { Field } from '../components/Field'
import styles from './LoginPage.module.css'

export function LoginPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  const login = useMutation({
    mutationFn: () => api<User>('/v1/auth/login', { method: 'POST', json: { email, password } }),
    onSuccess: () => navigate('/', { replace: true }),
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    login.mutate()
  }

  return (
    <div className={styles.screen}>
      <div className={styles.box}>
        <div className={styles.brand}>
          <span className={styles.mark}>AI</span>
          AI Hub
        </div>

        <form className={styles.card} onSubmit={onSubmit} noValidate>
          <h1 className={styles.title}>Entrar</h1>
          <p className={styles.sub}>
            Login local. A autenticação corporativa entra quando o provedor de identidade
            for definido.
          </p>

          {login.isError ? (
            <p className={styles.error} role="alert">
              {errorMessage(login.error, 'Não foi possível entrar.')}
            </p>
          ) : null}

          <Field
            label="E-mail"
            type="email"
            autoComplete="username"
            required
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Field
            label="Senha"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          <Button type="submit" variant="primary" loading={login.isPending} style={{ width: '100%' }}>
            Entrar
          </Button>
        </form>

        <p className={styles.hint}>
          Primeiro acesso? Rode <code className="mono">docker compose exec api ai-hub seed</code>
        </p>
      </div>
    </div>
  )
}
