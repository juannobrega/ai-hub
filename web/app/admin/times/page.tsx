"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { entityIcons } from "@/lib/entities";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { TableSkeleton } from "@/components/ui/Skeleton";

function slugify(value: string) {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function NewTeamForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const mutation = useMutation({
    mutationFn: () => api.createTeam({ slug: slugify(name), name, description }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["teams"] });
      onDone();
    },
  });

  const slug = slugify(name);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
      className="rounded-lg border bg-[var(--bg-surface)] p-4"
    >
      <h2 className="text-h2 font-semibold">Novo time</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="team-name" className="mb-1 block text-h3 font-medium">
            Nome
          </label>
          <input
            id="team-name"
            required
            minLength={2}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
          />
          <p className="mt-1 text-caption text-[var(--fg-subtle)]">
            Identificador:{" "}
            <code className="font-mono">{slug || "—"}</code>
          </p>
        </div>
        <div>
          <label htmlFor="team-desc" className="mb-1 block text-h3 font-medium">
            Descrição
          </label>
          <input
            id="team-desc"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
          />
        </div>
      </div>

      {mutation.error ? (
        <p
          role="alert"
          className="mt-3 rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
        >
          {mutation.error instanceof ApiError
            ? mutation.error.problem.detail
            : "Falha ao criar o time."}
        </p>
      ) : null}

      <div className="mt-4 flex gap-2">
        <Button
          type="submit"
          variant="primary"
          loading={mutation.isPending}
          disabled={slug.length < 2}
        >
          Criar time
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

export default function TeamsPage() {
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["teams", query],
    queryFn: () => api.teams(query || undefined),
  });

  const teams = data?.data ?? [];

  return (
    <AppShell>
      <PageHeader
        title="Times"
        description="Toda entidade do catálogo pertence a um time. É daqui que sai a propriedade de agentes, bases e rotinas."
        actions={
          <Button
            variant="primary"
            icon={<Plus size={14} />}
            onClick={() => setCreating((v) => !v)}
          >
            Novo time
          </Button>
        }
      />

      <div className="space-y-4 p-6">
        {creating ? <NewTeamForm onDone={() => setCreating(false)} /> : null}

        <div className="flex items-center gap-2">
          <div className="relative max-w-xs flex-1">
            <Search
              size={14}
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-[var(--fg-subtle)]"
            />
            <input
              aria-label="Buscar times"
              placeholder="Buscar…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-8 w-full rounded-md border bg-[var(--bg-surface)] pr-2.5 pl-8 text-body"
            />
          </div>
          {data?.total != null ? (
            <span className="text-caption text-[var(--fg-subtle)]">
              {data.total} {data.total === 1 ? "time" : "times"}
            </span>
          ) : null}
        </div>

        <div className="overflow-hidden rounded-lg border bg-[var(--bg-surface)]">
          {isLoading ? (
            <TableSkeleton rows={4} cols={3} />
          ) : error ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : teams.length === 0 ? (
            <EmptyState
              icon={entityIcons.team}
              title={query ? "Nenhum time para este filtro" : "Nenhum time ainda"}
              description={
                query
                  ? "Nenhum time corresponde à busca. Limpe o filtro para ver todos."
                  : "Times definem quem é dono de cada agente, base e rotina. Crie o primeiro para começar a atribuir propriedade."
              }
              action={
                query ? (
                  <Button onClick={() => setQuery("")}>Limpar filtro</Button>
                ) : (
                  <Button variant="primary" onClick={() => setCreating(true)}>
                    Criar time
                  </Button>
                )
              }
            />
          ) : (
            <table className="w-full text-left">
              <thead className="border-b bg-[var(--bg-subtle)]">
                <tr className="text-h3 text-[var(--fg-muted)]">
                  <th scope="col" className="px-4 py-2 font-semibold">
                    Nome
                  </th>
                  <th scope="col" className="px-4 py-2 font-semibold">
                    Identificador
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-semibold">
                    Membros
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {teams.map((team) => (
                  <tr
                    key={team.id}
                    className="h-[var(--spacing-row)] transition-colors hover:bg-[var(--bg-hover)]"
                  >
                    <td className="px-4">
                      <div className="font-medium">{team.name}</div>
                      {team.description ? (
                        <div className="truncate text-caption text-[var(--fg-subtle)]">
                          {team.description}
                        </div>
                      ) : null}
                    </td>
                    <td className="px-4 font-mono text-body-sm text-[var(--fg-muted)]">
                      {team.slug}
                    </td>
                    <td className="px-4 text-right text-body-sm">{team.member_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  );
}
