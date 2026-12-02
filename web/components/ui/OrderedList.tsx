"use client";

import { ChevronDown, ChevronUp, X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * Lista ordenável por teclado e por botão.
 *
 * Arrastar é conveniência, não requisito: a ordem da cadeia de fallback é
 * configuração de produção e precisa ser ajustável sem mouse
 * (design system §9, item 2).
 */
export function OrderedList<T extends { id: string }>({
  items,
  onReorder,
  onRemove,
  renderItem,
  emptyLabel,
}: {
  items: T[];
  onReorder: (next: T[]) => void;
  onRemove?: (item: T) => void;
  renderItem: (item: T, index: number) => ReactNode;
  emptyLabel: ReactNode;
}) {
  function move(from: number, to: number) {
    if (to < 0 || to >= items.length) return;
    const next = [...items];
    const [moved] = next.splice(from, 1);
    if (moved) next.splice(to, 0, moved);
    onReorder(next);
  }

  if (items.length === 0) {
    return (
      <div className="rounded-md border border-dashed px-4 py-6 text-center text-body-sm text-[var(--fg-subtle)]">
        {emptyLabel}
      </div>
    );
  }

  return (
    <ol className="space-y-1.5">
      {items.map((item, index) => (
        <li
          key={item.id}
          className="flex items-center gap-2 rounded-md border bg-[var(--bg-surface)] py-1.5 pr-1.5 pl-2"
        >
          <span
            aria-hidden
            className={cn(
              "grid h-5 w-5 shrink-0 place-items-center rounded-sm font-mono text-[11px] font-semibold",
              index === 0
                ? "bg-[var(--brand)] text-[var(--fg-on-solid)]"
                : "bg-[var(--bg-subtle)] text-[var(--fg-muted)]",
            )}
          >
            {index + 1}
          </span>

          <div className="min-w-0 flex-1">{renderItem(item, index)}</div>

          <div className="flex shrink-0 items-center">
            <button
              type="button"
              aria-label={`Mover para a posição ${index}`}
              disabled={index === 0}
              onClick={() => move(index, index - 1)}
              className="grid h-6 w-6 place-items-center rounded-sm text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)] disabled:pointer-events-none disabled:opacity-30"
            >
              <ChevronUp size={14} />
            </button>
            <button
              type="button"
              aria-label={`Mover para a posição ${index + 2}`}
              disabled={index === items.length - 1}
              onClick={() => move(index, index + 1)}
              className="grid h-6 w-6 place-items-center rounded-sm text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)] disabled:pointer-events-none disabled:opacity-30"
            >
              <ChevronDown size={14} />
            </button>
            {onRemove ? (
              <button
                type="button"
                aria-label="Remover da cadeia"
                onClick={() => onRemove(item)}
                className="ml-0.5 grid h-6 w-6 place-items-center rounded-sm text-[var(--fg-subtle)] hover:bg-danger-50 hover:text-danger-600 dark:hover:bg-danger-500/10"
              >
                <X size={14} />
              </button>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}
