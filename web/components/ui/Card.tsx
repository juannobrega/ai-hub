import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export function Card({
  title,
  description,
  actions,
  children,
  className,
  flush,
}: {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Conteúdo encosta nas bordas — para tabelas. */
  flush?: boolean;
}) {
  return (
    <section
      className={cn(
        "overflow-hidden rounded-lg border bg-[var(--bg-surface)]",
        className,
      )}
    >
      {title ? (
        <header className="flex items-start justify-between gap-3 border-b px-4 py-2.5">
          <div className="min-w-0">
            <h2 className="text-h2 font-semibold">{title}</h2>
            {description ? (
              <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">{description}</p>
            ) : null}
          </div>
          {actions ? <div className="flex shrink-0 gap-2">{actions}</div> : null}
        </header>
      ) : null}
      <div className={flush ? undefined : "p-4"}>{children}</div>
    </section>
  );
}

/** Rótulo monoespaçado para identificadores — slug, model_ref, UUID. */
export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <code className={cn("font-mono text-body-sm break-all", className)}>{children}</code>
  );
}

/** Etiqueta neutra para metadado curto. */
export function Chip({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "brand" | "muted";
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 items-center rounded-sm px-1.5 text-caption font-medium",
        tone === "brand" && "bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300",
        tone === "neutral" && "bg-[var(--bg-subtle)] text-[var(--fg-muted)]",
        tone === "muted" && "text-[var(--fg-subtle)] line-through",
      )}
    >
      {children}
    </span>
  );
}
