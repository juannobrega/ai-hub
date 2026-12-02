import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'
import { api, session } from '../api/client'
import type { Principal } from '../api/types'
import { Button } from '../components/Button'
import { ErrorState } from '../components/ErrorState'
import { Skeleton } from '../components/Skeleton'
import { Tooltip } from '../ui/Tooltip'
import { LogoutIcon, MoonIcon, SunIcon, SystemIcon } from './icons'
import { NavGroup } from './NavGroup'
import { visibleGroups } from './navigation'
import { useTheme, type Theme } from './useTheme'
import styles from './AppLayout.module.css'

const CLOSED_GROUPS_KEY = 'ai-hub:nav-closed-groups'

const THEMES: { value: Theme; label: string; Icon: typeof SunIcon }[] = [
  { value: 'light', label: 'Tema claro', Icon: SunIcon },
  { value: 'system', label: 'Seguir o sistema', Icon: SystemIcon },
  { value: 'dark', label: 'Tema escuro', Icon: MoonIcon },
]

function ThemeSwitch() {
  const [theme, setTheme] = useTheme()
  return (
    <div className={styles.themes} role="radiogroup" aria-label="Tema">
      {THEMES.map(({ value, label, Icon }) => (
        <Tooltip key={value} content={label} side="top">
          <button
            type="button"
            role="radio"
            aria-checked={theme === value}
            aria-label={label}
            onClick={() => setTheme(value)}
            className={[styles.themeBtn, theme === value ? styles.themeOn : ''].join(' ')}
          >
            <Icon width={13} height={13} />
          </button>
        </Tooltip>
      ))}
    </div>
  )
}

export function AppLayout() {
  const navigate = useNavigate()
  const [closed, setClosed] = useState<string[]>([])

  useEffect(() => {
    try {
      const raw = localStorage.getItem(CLOSED_GROUPS_KEY)
      if (raw) setClosed(JSON.parse(raw) as string[])
    } catch {
      /* navegador sem storage: tudo aberto */
    }
  }, [])

  useEffect(() => {
    session.onLost(() => navigate('/entrar', { replace: true }))
    return () => session.onLost(null)
  }, [navigate])

  function toggleGroup(id: string) {
    setClosed((prev) => {
      const next = prev.includes(id) ? prev.filter((g) => g !== id) : [...prev, id]
      try {
        localStorage.setItem(CLOSED_GROUPS_KEY, JSON.stringify(next))
      } catch {
        /* preferência não persistida */
      }
      return next
    })
  }

  const me = useQuery({
    queryKey: ['me'],
    queryFn: () => api<Principal>('/v1/auth/me'),
    retry: false,
  })

  useEffect(() => {
    if (me.isError) navigate('/entrar', { replace: true })
  }, [me.isError, navigate])

  async function logout() {
    await api('/v1/auth/logout', { method: 'POST' }).catch(() => undefined)
    navigate('/entrar', { replace: true })
  }

  if (me.isPending) {
    return (
      <div className={styles.shell}>
        <aside className={styles.sidebar}>
          <Skeleton width={120} height={20} />
          <Skeleton width="100%" height={120} />
        </aside>
        <main className={styles.main}>
          <Skeleton width={260} height={26} />
        </main>
      </div>
    )
  }
  if (!me.data) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />

  const principal = me.data
  const initials = (principal.user?.display_name ?? '?')
    .split(' ')
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <Link to="/" className={styles.brand}>
          <span className={styles.signal} aria-hidden>
            <i />
            <i />
            <i />
          </span>
          AI Hub
        </Link>

        <nav className={styles.nav} aria-label="Navegação principal">
          {visibleGroups(principal.role).map((group) => (
            <NavGroup
              key={group.id}
              group={group}
              closed={closed.includes(group.id)}
              onToggle={() => toggleGroup(group.id)}
            />
          ))}
        </nav>

        <div className={styles.footer}>
          <div className={styles.user}>
            <span className={styles.avatar} aria-hidden>
              {initials}
            </span>
            <span className={styles.identity}>
              <div className={styles.userName}>{principal.user?.display_name ?? principal.kind}</div>
              <div className={styles.userRole}>{principal.role}</div>
            </span>
          </div>
          <div className={styles.footerRow}>
            <ThemeSwitch />
            <Tooltip content="Sair">
              <Button variant="ghost" size="sm" iconOnly aria-label="Sair" onClick={logout}>
                <LogoutIcon width={14} height={14} />
              </Button>
            </Tooltip>
          </div>
        </div>
      </aside>

      <main className={styles.main}>
        <Outlet context={principal} />
      </main>
    </div>
  )
}
