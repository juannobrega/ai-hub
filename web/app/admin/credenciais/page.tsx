"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, Plus, Trash2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { entityIcons } from "@/lib/entities";
import { relativeTime } from "@/lib/format";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { TableSkeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";

const BACKENDS = [
  { value: "env", label: "Variável de ambiente" },
  { value: "vault", label: "HashiCorp Vault" },
  { value: "aws_sm", label: "AWS Secrets Manager" },
  { value: "gcp_sm", label: "GCP Secret Manager" },
];

function NewCredentialForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [backend, setBackend] = useState("env");
  const [ref, setRef] = useState("");

  const mutation = useMutation({
    mutationFn: () => api.createCredential({ slug, name: name || slug, backend, ref }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["credentials"] });
      onDone();
    },
  });

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
      className="rounded-lg border bg-[var(--bg-surface)] p-4"
    >
      <h2 className="text-h2 font-semibold">Nova credencial</h2>
      <p className="mt-1 flex items-start gap-1.5 text-body-sm text-[var(--fg-muted)]">
        <Info size={14} className="mt-0.5 shrink-0" aria-hidden />
        <span>
          Informe <strong>onde</strong> o valor está, não qual é. O Hub o lê em tempo de
          execução; o banco guarda apenas a referência.
        </span>
      </p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="cred-slug" className="mb-1 block text-h3 font-medium">
            Identificador
          </label>
          <input
            id="cred-slug"
            required
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            placeholder="anthropic-prod"
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 font-mono text-body"
          />
        </div>
        <div>
          <label htmlFor="cred-name" className="mb-1 block text-h3 font-medium">
            Nome
          </label>
          <input
            id="cred-name"
            placeholder="Anthropic (produção)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
          />
        </div>
        <div>
          <label htmlFor="cred-backend" className="mb-1 block text-h3 font-medium">
            Onde o valor está
          </label>
          <select
            id="cred-backend"
            value={backend}
            onChange={(e) => setBackend(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2 text-body"
          >
            {BACKENDS.map((b) => (
              <option key={b.value} value={b.value}>
                {b.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="cred-ref" className="mb-1 block text-h3 font-medium">
            Referência
          </label>
          <input
            id="cred-ref"
            required
            placeholder="ANTHROPIC_API_KEY"
            value={ref}
            onChange={(e) => setRef(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 font-mono text-body"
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
            : "Falha ao criar a credencial."}
        </p>
      ) : null}

      <div className="mt-4 flex gap-2">
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          Registrar
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

export default function CredentialsPage() {
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["credentials"],
    queryFn: api.credentials,
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.deleteCredential(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["credentials"] }),
  });

  const credentials = data?.data ?? [];

  return (
    <AppShell>
      <PageHeader
        title="Credenciais"
        description="Referências a segredos. Nenhuma tela do Hub é capaz de exibir o valor de uma credencial, e a API nunca o retorna."
        actions={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setCreating((v) => !v)}>
            Nova credencial
          </Button>
        }
      />

      <div className="space-y-4 p-6">
        {creating ? <NewCredentialForm onDone={() => setCreating(false)} /> : null}

        {remove.error ? (
          <p
            role="alert"
            className="rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
          >
            {remove.error instanceof ApiError ? remove.error.problem.detail : "Falha ao remover."}
          </p>
        ) : null}

        <div className="overflow-hidden rounded-lg border bg-[var(--bg-surface)]">
          {isLoading ? (
            <TableSkeleton rows={3} cols={4} />
          ) : error ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : credentials.length === 0 ? (
            <EmptyState
              icon={entityIcons.credential}
              title="Nenhuma credencial registrada"
              description="Uma credencial aponta para onde um segredo vive — uma variável de ambiente ou um caminho no cofre. Provedores de IA e ferramentas a consomem sem nunca expor o valor."
              action={
                <Button variant="primary" onClick={() => setCreating(true)}>
                  Registrar credencial
                </Button>
              }
            />
          ) : (
            <table className="w-full text-left">
              <thead className="border-b bg-[var(--bg-subtle)]">
                <tr className="text-h3 text-[var(--fg-muted)]">
                  <th scope="col" className="px-4 py-2 font-semibold">Identificador</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Referência</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Resolve?</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Em uso</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Último uso</th>
                  <th scope="col" className="px-4 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {credentials.map((credential) => (
                  <tr key={credential.id} className="h-[var(--spacing-row)] hover:bg-[var(--bg-hover)]">
                    <td className="px-4">
                      <div className="font-medium">{credential.slug}</div>
                      <div className="text-caption text-[var(--fg-subtle)]">{credential.name}</div>
                    </td>
                    <td className="px-4 font-mono text-body-sm text-[var(--fg-muted)]">
                      <span className="text-[var(--fg-subtle)]">{credential.backend}:</span>{" "}
                      {credential.ref}
                    </td>
                    <td className="px-4">
                      <StatusBadge
                        status={credential.resolvable ? "ok" : "failed"}
                        label={credential.resolvable ? "resolve" : "não resolve"}
                      />
                    </td>
                    <td className="px-4 text-body-sm">
                      {credential.used_by_providers > 0
                        ? `${credential.used_by_providers} provedor(es)`
                        : "—"}
                    </td>
                    <td className="px-4 text-body-sm text-[var(--fg-muted)]">
                      {relativeTime(credential.last_used_at)}
                    </td>
                    <td className="px-4 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Remover ${credential.slug}`}
                        loading={remove.isPending && remove.variables === credential.id}
                        onClick={() => remove.mutate(credential.id)}
                      >
                        <Trash2 size={14} />
                      </Button>
                    </td>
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
