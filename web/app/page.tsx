"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Skeleton } from "@/components/ui/Skeleton";

function DependencyHealth() {
  const { data, isLoading } = useQuery({
    queryKey: ["readyz"],
    queryFn: api.readiness,
    refetchInterval: 15_000,
    retry: false,
  });

  if (isLoading) return <Skeleton className="h-24 w-full" />;

  const checks = data?.checks ?? {};
  return (
    <section className="rounded-lg border bg-[var(--bg-surface)]">
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <h2 className="text-h2 font-semibold">Dependências</h2>
        <StatusBadge status={data?.status === "ok" ? "ok" : "degraded"} />
      </div>
      <ul className="divide-y">
        {Object.entries(checks).map(([name, check]) => (
          <li
            key={name}
            className="flex h-[var(--spacing-row)] items-center gap-3 px-4 text-body-sm"
          >
            <span className="w-24 font-medium">{name}</span>
            <StatusBadge status={check.ok ? "ok" : "failed"} />
            {check.error ? (
              <span className="truncate font-mono text-caption text-[var(--fg-subtle)]">
                {check.error}
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function WorkspaceDefaults() {
  const { data, isLoading } = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });

  if (isLoading) return <Skeleton className="h-24 w-full" />;
  if (!data) return null;

  const tiles = [
    { label: "Iterações máx.", value: data.defaults.max_iterations },
    { label: "Timeout", value: `${data.defaults.timeout_s}s` },
    {
      label: "Custo máx. por execução",
      value: data.defaults.max_cost_usd.toLocaleString("pt-BR", {
        style: "currency",
        currency: "USD",
      }),
    },
  ];

  return (
    <section className="rounded-lg border bg-[var(--bg-surface)]">
      <div className="border-b px-4 py-2.5">
        <h2 className="text-h2 font-semibold">Tetos padrão do workspace</h2>
        <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">
          Herdados por todo agente novo. Não existe &ldquo;ilimitado&rdquo;.
        </p>
      </div>
      <dl className="grid grid-cols-1 divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {tiles.map((t) => (
          <div key={t.label} className="px-4 py-3">
            <dt className="text-caption text-[var(--fg-subtle)]">{t.label}</dt>
            <dd className="mt-0.5 text-display font-semibold">{t.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function HomePage() {
  return (
    <AppShell>
      <PageHeader
        title="Início"
        description="Fundação (F0) em pé: API, worker, scheduler e as três dependências de estado. O catálogo de agentes chega em F1."
      />
      <div className="grid gap-4 p-6 lg:grid-cols-2">
        <DependencyHealth />
        <WorkspaceDefaults />
      </div>
    </AppShell>
  );
}
