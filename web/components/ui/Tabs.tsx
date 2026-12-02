"use client";

import { cn } from "@/lib/cn";

/** Sublinhado de 2px na aba ativa, não pill (design system §8). */
export function Tabs<T extends string>({
  value,
  onChange,
  items,
}: {
  value: T;
  onChange: (next: T) => void;
  items: { value: T; label: string; count?: number }[];
}) {
  return (
    <div role="tablist" className="flex gap-1 border-b">
      {items.map((item) => {
        const active = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.value)}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-body font-medium transition-colors",
              active
                ? "border-[var(--brand)] text-[var(--fg)]"
                : "border-transparent text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="ml-1.5 text-caption text-[var(--fg-subtle)]">
                {item.count.toLocaleString("pt-BR")}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
