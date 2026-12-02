"use client";

import { LoaderCircle } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

/** Uma única ação primária por tela (design system §8). */
const VARIANTS = {
  primary:
    "bg-[var(--brand)] text-[var(--fg-on-solid)] hover:bg-[var(--brand-hover)] shadow-xs",
  secondary:
    "bg-[var(--bg-surface)] text-[var(--fg)] border border-[var(--border-strong)] hover:bg-[var(--bg-hover)]",
  ghost: "text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]",
  destructive: "bg-danger-600 text-white hover:bg-danger-700 shadow-xs",
  link: "text-[var(--brand)] hover:underline underline-offset-4",
} as const;

const SIZES = {
  sm: "h-7 px-2.5 text-caption gap-1.5",
  md: "h-8 px-3 text-body gap-2",
  lg: "h-9 px-4 text-body gap-2",
} as const;

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof VARIANTS;
  size?: keyof typeof SIZES;
  loading?: boolean;
  icon?: ReactNode;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  className,
  children,
  disabled,
  ...rest
}: Props) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        "inline-flex items-center justify-center rounded-md font-medium whitespace-nowrap",
        "transition-colors duration-[120ms] ease-[var(--ease-out-soft)]",
        "disabled:pointer-events-none disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
    >
      {/* Largura preservada no loading: o layout não desloca */}
      {loading ? <LoaderCircle size={14} className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}
