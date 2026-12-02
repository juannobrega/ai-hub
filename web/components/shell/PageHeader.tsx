import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  actions,
  meta,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  /** Linha de metadados: contagens, status, caminho. */
  meta?: ReactNode;
}) {
  return (
    <div className="border-b bg-[var(--bg-surface)] px-6 py-4">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-display font-semibold tracking-tight">{title}</h1>
          {description ? (
            <p className="mt-1 max-w-[72ch] text-body text-[var(--fg-muted)]">
              {description}
            </p>
          ) : null}
        </div>
        {actions ? <div className="flex shrink-0 gap-2">{actions}</div> : null}
      </div>
      {meta ? (
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-[var(--fg-subtle)]">
          {meta}
        </div>
      ) : null}
    </div>
  );
}
