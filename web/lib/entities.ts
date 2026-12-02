import {
  Activity,
  Blocks,
  BookMarked,
  BrainCircuit,
  ChartNoAxesCombined,
  Cpu,
  FlaskConical,
  KeyRound,
  ListTree,
  PlugZap,
  ScrollText,
  ShieldCheck,
  Timer,
  Users,
  Waypoints,
  Wrench,
  type LucideIcon,
} from "lucide-react";

/**
 * Ícone canônico por entidade (design system §7). Usado em TODA menção à
 * entidade — navegação, tabela, header, grafo, busca. Consistência de ícone é
 * o que faz um portal com quinze tipos de entidade ficar navegável.
 */
export const entityIcons = {
  agent: Blocks,
  knowledgeBase: BookMarked,
  memory: BrainCircuit,
  tool: Wrench,
  workflow: Waypoints,
  routine: Timer,
  provider: PlugZap,
  model: Cpu,
  run: Activity,
  span: ListTree,
  approval: ShieldCheck,
  credential: KeyRound,
  team: Users,
  eval: FlaskConical,
  metrics: ChartNoAxesCombined,
  audit: ScrollText,
} as const satisfies Record<string, LucideIcon>;

export type EntityKind = keyof typeof entityIcons;
