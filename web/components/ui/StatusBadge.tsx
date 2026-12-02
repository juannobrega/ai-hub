import {
  Circle,
  CircleAlert,
  CircleCheck,
  CircleSlash,
  CircleX,
  LoaderCircle,
} from "lucide-react";
import { cn } from "@/lib/cn";

/**
 * Seis estados visuais — a fonte única de cor semântica (design system §2.3).
 * Qualquer status novo escolhe uma destas linhas; nenhuma tela cria a sétima.
 * Status nunca é comunicado só por cor: sempre cor + ícone + rótulo.
 */
const STATES = {
  neutral: { icon: Circle, cls: "bg-[var(--bg-subtle)] text-[var(--fg-muted)]" },
  success: {
    icon: CircleCheck,
    cls: "bg-success-50 text-success-700 dark:bg-success-500/10 dark:text-success-500",
  },
  progress: {
    icon: LoaderCircle,
    cls: "bg-progress-50 text-progress-700 dark:bg-progress-500/10 dark:text-progress-500",
  },
  warning: {
    icon: CircleAlert,
    cls: "bg-warning-50 text-warning-700 dark:bg-warning-500/10 dark:text-warning-500",
  },
  danger: {
    icon: CircleX,
    cls: "bg-danger-50 text-danger-700 dark:bg-danger-500/10 dark:text-danger-500",
  },
  inactive: { icon: CircleSlash, cls: "bg-[var(--bg-subtle)] text-[var(--fg-subtle)]" },
} as const;

export type VisualState = keyof typeof STATES;

/** Mapeia o status do sistema para o estado visual. */
const STATUS_MAP: Record<string, VisualState> = {
  draft: "neutral",
  pending: "neutral",
  queued: "neutral",
  empty: "neutral",
  disabled: "neutral",
  succeeded: "success",
  published: "success",
  ready: "success",
  ok: "success",
  approved: "success",
  running: "progress",
  indexing: "progress",
  syncing: "progress",
  awaiting_approval: "warning",
  stale: "warning",
  degraded: "warning",
  warn: "warning",
  failed: "danger",
  error: "danger",
  timeout: "danger",
  deprecated: "danger",
  rejected: "danger",
  cancelled: "inactive",
  archived: "inactive",
  skipped: "inactive",
  expired: "inactive",
};

const LABELS: Record<string, string> = {
  draft: "rascunho",
  queued: "na fila",
  succeeded: "concluído",
  published: "publicado",
  ready: "pronta",
  ok: "ok",
  running: "executando",
  indexing: "indexando",
  awaiting_approval: "aguardando aprovação",
  stale: "desatualizada",
  degraded: "degradado",
  failed: "falhou",
  error: "erro",
  timeout: "timeout",
  deprecated: "descontinuado",
  cancelled: "cancelado",
  archived: "arquivado",
  skipped: "ignorado",
  expired: "expirado",
  empty: "vazia",
};

export function StatusBadge({
  status,
  label,
  className,
}: {
  status: string;
  label?: string;
  className?: string;
}) {
  const state = STATUS_MAP[status] ?? "neutral";
  const { icon: Icon, cls } = STATES[state];
  const text = label ?? LABELS[status] ?? status;

  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1 rounded-full px-2 text-caption font-medium",
        cls,
        className,
      )}
    >
      <Icon
        size={12}
        aria-hidden
        className={state === "progress" ? "animate-spin" : undefined}
      />
      {text}
    </span>
  );
}
