"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** Rótulo acima, nunca placeholder como rótulo (design system §8). */
export function Field({
  label,
  htmlFor,
  hint,
  error,
  required,
  children,
  className,
}: {
  label: string;
  htmlFor?: string;
  hint?: ReactNode;
  error?: string | null;
  required?: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0", className)}>
      <label htmlFor={htmlFor} className="mb-1 flex items-center gap-1 text-h3 font-medium">
        {label}
        {required ? (
          <span aria-hidden className="text-danger-600">
            *
          </span>
        ) : null}
      </label>
      {children}
      {error ? (
        <p className="mt-1 text-caption text-danger-600">{error}</p>
      ) : hint ? (
        <p className="mt-1 text-caption text-[var(--fg-subtle)]">{hint}</p>
      ) : null}
    </div>
  );
}

const CONTROL =
  "h-8 w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-body " +
  "transition-colors placeholder:text-[var(--fg-subtle)] " +
  "hover:border-[var(--fg-subtle)] disabled:cursor-not-allowed disabled:opacity-60";

export function Input({
  className,
  mono,
  invalid,
  ...rest
}: React.InputHTMLAttributes<HTMLInputElement> & { mono?: boolean; invalid?: boolean }) {
  return (
    <input
      {...rest}
      aria-invalid={invalid || undefined}
      className={cn(
        CONTROL,
        mono && "font-mono",
        invalid && "border-danger-500",
        className,
      )}
    />
  );
}

export function Select({
  className,
  children,
  ...rest
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...rest} className={cn(CONTROL, "cursor-pointer pr-7", className)}>
      {children}
    </select>
  );
}

export function Textarea({
  className,
  mono,
  ...rest
}: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { mono?: boolean }) {
  return (
    <textarea
      {...rest}
      className={cn(
        CONTROL,
        "h-auto min-h-20 resize-y py-1.5 leading-relaxed",
        mono && "font-mono",
        className,
      )}
    />
  );
}

/** Interruptor: estado binário que vale mais que uma caixa de seleção. */
export function Switch({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors duration-[120ms]",
        "disabled:cursor-not-allowed disabled:opacity-50",
        checked ? "bg-[var(--brand)]" : "bg-[var(--border-strong)]",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "inline-block h-3.5 w-3.5 rounded-full bg-white shadow-xs transition-transform duration-[120ms]",
          checked ? "translate-x-[18px]" : "translate-x-[3px]",
        )}
      />
    </button>
  );
}

/** Escolha entre poucas opções mutuamente exclusivas, visíveis de uma vez. */
export function SegmentedControl<T extends string>({
  value,
  onChange,
  options,
  ariaLabel,
}: {
  value: T;
  onChange: (next: T) => void;
  options: { value: T; label: ReactNode; title?: string }[];
  ariaLabel: string;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={ariaLabel}
      className="inline-flex rounded-md border border-[var(--border-strong)] bg-[var(--bg-subtle)] p-0.5"
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            title={option.title}
            onClick={() => onChange(option.value)}
            className={cn(
              "flex h-6 items-center gap-1 rounded-sm px-2 text-caption font-medium transition-colors",
              active
                ? "bg-[var(--bg-surface)] text-[var(--fg)] shadow-xs"
                : "text-[var(--fg-muted)] hover:text-[var(--fg)]",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
