import { useCallback, useEffect, useState } from 'react'

export type Theme = 'light' | 'dark' | 'system'

const KEY = 'ai-hub:theme'

function read(): Theme {
  try {
    const stored = localStorage.getItem(KEY)
    if (stored === 'light' || stored === 'dark') return stored
  } catch {
    /* navegador sem storage: segue o sistema */
  }
  return 'system'
}

/**
 * O tema é aplicado em `data-theme` no elemento raiz. O `index.html` faz a
 * primeira aplicação antes da pintura; este hook cuida das trocas depois.
 */
export function useTheme(): [Theme, (next: Theme) => void] {
  const [theme, setTheme] = useState<Theme>('system')

  useEffect(() => setTheme(read()), [])

  const change = useCallback((next: Theme) => {
    setTheme(next)
    const root = document.documentElement
    if (next === 'system') root.removeAttribute('data-theme')
    else root.setAttribute('data-theme', next)
    try {
      if (next === 'system') localStorage.removeItem(KEY)
      else localStorage.setItem(KEY, next)
    } catch {
      /* preferência não persistida; não é erro de uso */
    }
  }, [])

  return [theme, change]
}
