import {
  Activity,
  Bot,
  ChartLine,
  Clock,
  Cpu,
  FlaskConical,
  KeyRound,
  Library,
  ListTree,
  Plug,
  ScrollText,
  ShieldCheck,
  Users,
  Workflow,
  Wrench,
  type LucideIcon,
} from "lucide-react";

/**
 * Ícone canônico por entidade (design system §7). Usado em TODA menção à
 * entidade — navegação, tabela, header, grafo, busca. Consistência de ícone é
 * o que faz um portal com 15 tipos de entidade ficar navegável.
 */
export const entityIcons = {
  agent: Bot,
  knowledgeBase: Library,
  tool: Wrench,
  workflow: Workflow,
  routine: Clock,
  provider: Plug,
  model: Cpu,
  run: Activity,
  span: ListTree,
  approval: ShieldCheck,
  credential: KeyRound,
  team: Users,
  eval: FlaskConical,
  metrics: ChartLine,
  audit: ScrollText,
} as const satisfies Record<string, LucideIcon>;

export type EntityKind = keyof typeof entityIcons;
