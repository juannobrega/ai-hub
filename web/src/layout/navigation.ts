import type { Role } from '../api/types'
import {
  AgentIcon,
  CredentialIcon,
  HomeIcon,
  KnowledgeIcon,
  MetricsIcon,
  ProviderIcon,
  RoutineIcon,
  RunIcon,
  TeamIcon,
  ToolIcon,
  WorkflowIcon,
} from './icons'

export interface NavItem {
  to: string
  label: string
  Icon: typeof HomeIcon
}

export interface NavGroupSpec {
  id: string
  label: string | null
  items: NavItem[]
  /** Quem vê o grupo. Ausente: todos. */
  roles?: Role[]
}

export const NAVIGATION: NavGroupSpec[] = [
  { id: 'inicio', label: null, items: [{ to: '/', label: 'Início', Icon: HomeIcon }] },
  {
    id: 'catalogo',
    label: 'Catálogo',
    items: [
      { to: '/agentes', label: 'Agentes', Icon: AgentIcon },
      { to: '/bases', label: 'Bases', Icon: KnowledgeIcon },
      { to: '/ferramentas', label: 'Ferramentas', Icon: ToolIcon },
      { to: '/workflows', label: 'Workflows', Icon: WorkflowIcon },
      { to: '/rotinas', label: 'Rotinas', Icon: RoutineIcon },
    ],
  },
  {
    id: 'operacao',
    label: 'Operação',
    items: [
      { to: '/monitoramento', label: 'Monitoramento', Icon: MetricsIcon },
      { to: '/execucoes', label: 'Execuções', Icon: RunIcon },
    ],
  },
  {
    id: 'config',
    label: 'Configurações',
    roles: ['platform', 'admin'],
    items: [
      { to: '/config/provedores', label: 'Provedores', Icon: ProviderIcon },
      { to: '/config/credenciais', label: 'Credenciais', Icon: CredentialIcon },
      { to: '/config/times', label: 'Times', Icon: TeamIcon },
    ],
  },
]

export function visibleGroups(role: Role): NavGroupSpec[] {
  return NAVIGATION.filter((group) => !group.roles || group.roles.includes(role))
}

/** Casa a rota atual com o item, aceitando sub-rotas — exceto na raiz, que só
 *  casa exatamente, senão ficaria ativa em toda a aplicação. */
export function isActive(pathname: string, to: string): boolean {
  if (to === '/') return pathname === '/'
  return pathname === to || pathname.startsWith(`${to}/`)
}
