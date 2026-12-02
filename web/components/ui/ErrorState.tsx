"use client";

import { CircleX, RotateCw } from "lucide-react";
import { ApiError } from "@/lib/api";
import { Button } from "./Button";

/** Mostra type e detail do Problem Details — não um "algo deu errado". */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const problem =
    error instanceof ApiError
      ? error.problem
      : {
          type: "unknown",
          title: "Erro inesperado",
          status: 0,
          detail: error instanceof Error ? error.message : String(error),
        };

  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      <CircleX size={32} className="text-danger-600" aria-hidden strokeWidth={1.5} />
      <h2 className="text-h2 font-semibold">{problem.title}</h2>
      <p className="max-w-[52ch] text-body text-[var(--fg-muted)]">{problem.detail}</p>
      <code className="text-caption text-[var(--fg-subtle)] font-mono">
        {problem.type}
        {problem.status ? ` · HTTP ${problem.status}` : ""}
      </code>
      {problem.errors?.length ? (
        <ul className="mt-1 text-caption text-[var(--fg-muted)]">
          {problem.errors.map((e) => (
            <li key={e.field}>
              <span className="font-mono">{e.field}</span>: {e.message}
            </li>
          ))}
        </ul>
      ) : null}
      {onRetry ? (
        <Button onClick={onRetry} icon={<RotateCw size={14} />} className="mt-2">
          Tentar novamente
        </Button>
      ) : null}
    </div>
  );
}
