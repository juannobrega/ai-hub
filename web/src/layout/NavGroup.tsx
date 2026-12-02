import { NavLink, useLocation } from 'react-router-dom'
import { isActive, type NavGroupSpec } from './navigation'
import styles from './NavGroup.module.css'

function Caret({ closed }: { closed: boolean }) {
  return (
    <svg
      className={[styles.caret, closed ? styles.caretClosed : ''].join(' ')}
      width="10"
      height="10"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      aria-hidden="true"
    >
      <path d="m6 9 6 6 6-6" />
    </svg>
  )
}

export function NavGroup({
  group,
  closed,
  onToggle,
}: {
  group: NavGroupSpec
  closed: boolean
  onToggle: () => void
}) {
  const { pathname } = useLocation()
  const hasActive = group.items.some((item) => isActive(pathname, item.to))

  return (
    <div className={styles.section}>
      {group.label ? (
        <button type="button" className={styles.sectionLabel} onClick={onToggle} aria-expanded={!closed}>
          <Caret closed={closed} />
          <span>{group.label}</span>
          {closed && hasActive ? (
            <span className={styles.insideDot} aria-label="contém a página atual" />
          ) : null}
        </button>
      ) : null}

      {closed
        ? null
        : group.items.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive: on }) => [styles.link, on ? styles.active : ''].join(' ')}
            >
              <span className={styles.tile}>
                <Icon width={16} height={16} />
              </span>
              {label}
            </NavLink>
          ))}
    </div>
  )
}
