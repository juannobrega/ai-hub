import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/**
 * Todo estado vazio explica o CONCEITO e oferece o próximo passo —
 * nunca "nenhum item encontrado" (design system §8).
 */
export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      <Icon size={32} className="text-[var(--fg-subtle)]" aria-hidden strokeWidth={1.5} />
      <h2 className="text-h2 font-semibold">{title}</h2>
      <p className="max-w-[52ch] text-body text-[var(--fg-muted)]">{description}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
