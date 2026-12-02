"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, Plus, Trash2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { entityIcons } from "@/lib/entities";
import { relativeTime } from "@/lib/format";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Field, Input, Select } from "@/components/ui/Field";
import { Mono } from "@/components/ui/Card";
import { TableSkeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";

const BACKENDS = [
  { value: "db", label: "Digitar aqui (cifrado no banco)" },
  { value: "env", label: "Variável de ambiente" },
  { value: "vault", label: "HashiCorp Vault" },
  { value: "aws_sm", label: "AWS Secrets Manager" },
];

function NewCredentialForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [backend, setBackend] = useState("db");
  const [secret, setSecret] = useState("");
  const [ref, setRef] = useState("");
  const [showSecret, setShowSecret] = useState(false);

  const noBanco = backend === "db";

  const mutation = useMutation({
    mutationFn: () =>
      api.createCredential({
        slug,
        name: name || slug,
        backend,
        secret: noBanco ? secret : undefined,
        ref: noBanco ? undefined : ref,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["credentials"] });
      onDone();
    },
  });

  const problem = mutation.error instanceof ApiError ? mutation.error.problem : null;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
      className="rounded-lg border bg-[var(--bg-surface)]"
    >
      <header className="border-b px-4 py-2.5">
        <h2 className="text-h2 font-semibold">Nova credencial</h2>
        <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">
          O valor é cifrado antes de ser gravado e nunca mais exibido — a tela passa a
          mostrar só os últimos caracteres.
        </p>
      </header>

      <div className="grid gap-4 p-4 sm:grid-cols-2">
        <Field label="Identificador" htmlFor="cred-slug" required>
          <Input
            id="cred-slug"
            mono
            required
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            placeholder="anthropic-prod"
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
          />
        </Field>

        <Field label="Nome" htmlFor="cred-name">
          <Input
            id="cred-name"
            placeholder="Anthropic (produção)"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>

        <Field
          label="Onde o valor fica"
          htmlFor="cred-backend"
          hint={
            noBanco
              ? "Cifrado com AES-GCM por chave derivada de APP_SECRET_KEY, que não vive no banco."
              : "O Hub lê o valor desta origem em tempo de execução."
          }
        >
          <Select
            id="cred-backend"
            value={backend}
            onChange={(e) => setBackend(e.target.value)}
          >
            {BACKENDS.map((b) => (
              <option key={b.value} value={b.value}>
                {b.label}
              </option>
            ))}
          </Select>
        </Field>

        {noBanco ? (
          <Field label="Valor" htmlFor="cred-secret" required>
            <div className="flex gap-1.5">
              <Input
                id="cred-secret"
                mono
                required
                type={showSecret ? "text" : "password"}
                autoComplete="off"
                placeholder="cole o segredo"
                value={secret}
                onChange={(e) => setSecret(e.target.value)}
              />
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowSecret((v) => !v)}
                aria-label={showSecret ? "Ocultar" : "Mostrar"}
                icon={showSecret ? <EyeOff size={14} /> : <Eye size={14} />}
              />
            </div>
          </Field>
        ) : (
          <Field
            label="Referência"
            htmlFor="cred-ref"
            required
            hint="Nome da variável ou caminho no cofre."
          >
            <Input
              id="cred-ref"
              mono
              required
              placeholder="ANTHROPIC_API_KEY"
              value={ref}
              onChange={(e) => setRef(e.target.value)}
            />
          </Field>
        )}
      </div>

      {problem ? (
        <p
          role="alert"
          className="mx-4 mb-3 rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
        >
          {problem.errors?.[0]?.message ?? problem.detail}
        </p>
      ) : null}

      <footer className="flex gap-2 border-t px-4 py-3">
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          Registrar
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancelar
        </Button>
      </footer>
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
        description="Segredos usados pelo Hub. Podem ser digitados aqui e guardados cifrados, ou apenas referenciados num cofre externo. Nenhuma tela exibe o valor, e a API nunca o retorna."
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
                  <th scope="col" className="px-4 py-2 font-semibold">Origem</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Valor</th>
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
                    <td className="px-4 text-body-sm text-[var(--fg-muted)]">
                      {credential.backend === "db" ? (
                        <span>cifrado no banco</span>
                      ) : (
                        <Mono>
                          <span className="text-[var(--fg-subtle)]">
                            {credential.backend}:
                          </span>{" "}
                          {credential.ref}
                        </Mono>
                      )}
                    </td>
                    <td className="px-4">
                      <Mono className="text-[var(--fg-muted)]">
                        {credential.hint ?? "—"}
                      </Mono>
                    </td>
                    <td className="px-4">
                      <span title={credential.resolve_error ?? undefined}>
                        <StatusBadge
                          status={credential.resolvable ? "ok" : "failed"}
                          label={credential.resolvable ? "resolve" : "não resolve"}
                        />
                      </span>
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
