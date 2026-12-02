"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, Plus, TriangleAlert } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { entityIcons } from "@/lib/entities";
import { relativeTime } from "@/lib/format";
import type { Provider, ProviderKind } from "@/lib/types";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { TableSkeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderDrawer } from "./ProviderDrawer";

const KINDS: { value: ProviderKind; label: string; hint: string }[] = [
  { value: "anthropic", label: "Anthropic", hint: "API nativa; suporta cache de prompt" },
  { value: "openrouter", label: "OpenRouter", hint: "Centenas de modelos de terceiros" },
  {
    value: "openai_compatible",
    label: "Compatível com OpenAI",
    hint: "Qualquer endpoint compatível — exige URL base",
  },
];

function NewProviderForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<ProviderKind>("anthropic");
  const [slug, setSlug] = useState("anthropic");
  const [displayName, setDisplayName] = useState("Anthropic");
  const [baseUrl, setBaseUrl] = useState("");
  const [credentialId, setCredentialId] = useState("");

  const { data: credentials } = useQuery({ queryKey: ["credentials"], queryFn: api.credentials });

  const mutation = useMutation({
    mutationFn: () =>
      api.createProvider({
        slug,
        kind,
        display_name: displayName,
        base_url: baseUrl || null,
        credential_id: credentialId || null,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      onDone();
    },
  });

  function pickKind(next: ProviderKind) {
    setKind(next);
    const preset = KINDS.find((k) => k.value === next);
    if (next !== "openai_compatible") {
      setSlug(next);
      setDisplayName(preset?.label ?? next);
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
      className="rounded-lg border bg-[var(--bg-surface)] p-4"
    >
      <h2 className="text-h2 font-semibold">Novo provedor</h2>
      <p className="mt-1 flex items-start gap-1.5 text-body-sm text-[var(--fg-muted)]">
        <Info size={14} className="mt-0.5 shrink-0" aria-hidden />
        <span>
          Fica disponível para <strong>todos</strong> os agentes, ferramentas e bases do
          workspace. Criar um agente não envolve credencial — envolve escolher um modelo
          já habilitado.
        </span>
      </p>

      <fieldset className="mt-4">
        <legend className="mb-1.5 text-h3 font-medium">Tipo</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {KINDS.map((option) => (
            <label
              key={option.value}
              className={
                "cursor-pointer rounded-md border p-2.5 text-body-sm transition-colors " +
                (kind === option.value
                  ? "border-[var(--brand)] bg-[var(--bg-selected)]"
                  : "hover:bg-[var(--bg-hover)]")
              }
            >
              <input
                type="radio"
                name="kind"
                value={option.value}
                checked={kind === option.value}
                onChange={() => pickKind(option.value)}
                className="sr-only"
              />
              <span className="block font-medium">{option.label}</span>
              <span className="mt-0.5 block text-caption text-[var(--fg-subtle)]">
                {option.hint}
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="prov-slug" className="mb-1 block text-h3 font-medium">
            Identificador
          </label>
          <input
            id="prov-slug"
            required
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 font-mono text-body"
          />
        </div>
        <div>
          <label htmlFor="prov-name" className="mb-1 block text-h3 font-medium">
            Nome
          </label>
          <input
            id="prov-name"
            required
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
          />
        </div>
        <div>
          <label htmlFor="prov-url" className="mb-1 block text-h3 font-medium">
            URL base {kind === "openai_compatible" ? "" : "(opcional)"}
          </label>
          <input
            id="prov-url"
            required={kind === "openai_compatible"}
            placeholder={kind === "openai_compatible" ? "https://…/v1" : "padrão do SDK"}
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 font-mono text-body"
          />
        </div>
        <div>
          <label htmlFor="prov-cred" className="mb-1 block text-h3 font-medium">
            Credencial
          </label>
          <select
            id="prov-cred"
            value={credentialId}
            onChange={(e) => setCredentialId(e.target.value)}
            className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2 text-body"
          >
            <option value="">— configurar depois —</option>
            {(credentials?.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.slug} {c.resolvable ? "" : "· não resolve"}
              </option>
            ))}
          </select>
        </div>
      </div>

      {mutation.error ? (
        <p
          role="alert"
          className="mt-3 rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
        >
          {mutation.error instanceof ApiError
            ? mutation.error.problem.detail
            : "Falha ao registrar o provedor."}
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

function DisableDialog({
  provider,
  onCancel,
  onConfirm,
  pending,
}: {
  provider: Provider;
  onCancel: () => void;
  onConfirm: () => void;
  pending: boolean;
}) {
  const [typed, setTyped] = useState("");
  const { data: impact } = useQuery({
    queryKey: ["provider-impact", provider.slug],
    queryFn: () => api.providerImpact(provider.slug),
  });

  return (
    <div className="fixed inset-0 z-40 grid place-items-center p-4">
      <button type="button" aria-label="Cancelar" onClick={onCancel} className="absolute inset-0 bg-neutral-950/40" />
      <div role="dialog" aria-modal="true" className="relative z-10 w-full max-w-[480px] rounded-lg border bg-[var(--bg-surface)] p-5 shadow-lg">
        <h2 className="flex items-center gap-2 text-h2 font-semibold">
          <TriangleAlert size={18} className="text-warning-600" aria-hidden />
          Desabilitar “{provider.display_name}”?
        </h2>

        <div className="mt-3 space-y-1.5 rounded-md bg-[var(--bg-subtle)] p-3 text-body-sm">
          <p>
            <strong>{impact?.enabled_models ?? provider.enabled_model_count}</strong> modelo(s)
            habilitado(s) deixam de poder ser usados.
          </p>
          <p className="text-[var(--fg-muted)]">
            {impact?.agents_affected
              ? `${impact.agents_affected} agente(s) afetado(s), ${impact.agents_without_fallback} sem fallback.`
              : "Nenhum agente depende dele ainda — agentes chegam na fase F1."}
          </p>
        </div>

        <label htmlFor="confirm-slug" className="mt-4 mb-1 block text-h3 font-medium">
          Digite <code className="font-mono">{provider.slug}</code> para confirmar
        </label>
        <input
          id="confirm-slug"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 font-mono text-body"
        />

        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
          <Button
            variant="destructive"
            disabled={typed !== provider.slug}
            loading={pending}
            onClick={onConfirm}
          >
            Desabilitar
          </Button>
        </div>
      </div>
    </div>
  );
}

export default function ProvidersPage() {
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<Provider | null>(null);
  const [disabling, setDisabling] = useState<Provider | null>(null);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["providers"],
    queryFn: api.providers,
  });

  const toggle = useMutation({
    mutationFn: ({ slug, enabled }: { slug: string; enabled: boolean }) =>
      api.updateProvider(slug, { enabled }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      setDisabling(null);
    },
  });

  const providers = data?.data ?? [];
  // Mantém o drawer sincronizado com os dados recarregados.
  const current = selected ? (providers.find((p) => p.id === selected.id) ?? selected) : null;

  return (
    <AppShell>
      <PageHeader
        title="Provedores"
        description="Configurados uma vez aqui, ficam disponíveis para todos os agentes, ferramentas e bases do workspace."
        actions={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setCreating((v) => !v)}>
            Novo provedor
          </Button>
        }
      />

      <div className="space-y-4 p-6">
        {creating ? <NewProviderForm onDone={() => setCreating(false)} /> : null}

        <div className="overflow-hidden rounded-lg border bg-[var(--bg-surface)]">
          {isLoading ? (
            <TableSkeleton rows={3} cols={5} />
          ) : error ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : providers.length === 0 ? (
            <EmptyState
              icon={entityIcons.provider}
              title="Nenhum provedor configurado"
              description="Um provedor é a porta de entrada para os modelos de IA. Registre um aqui e todos os agentes do workspace passam a poder escolher entre seus modelos — sem nunca lidar com credencial."
              action={
                <Button variant="primary" onClick={() => setCreating(true)}>
                  Registrar provedor
                </Button>
              }
            />
          ) : (
            <table className="w-full text-left">
              <thead className="border-b bg-[var(--bg-subtle)]">
                <tr className="text-h3 text-[var(--fg-muted)]">
                  <th scope="col" className="px-4 py-2 font-semibold">Provedor</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Tipo</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Conexão</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Modelos</th>
                  <th scope="col" className="px-4 py-2 font-semibold">Credencial</th>
                  <th scope="col" className="px-4 py-2 text-center font-semibold">Ativo</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {providers.map((provider) => (
                  <tr
                    key={provider.id}
                    onClick={() => setSelected(provider)}
                    className="h-[var(--spacing-row)] cursor-pointer hover:bg-[var(--bg-hover)]"
                  >
                    <td className="px-4">
                      <div className="font-medium">{provider.display_name}</div>
                      <div className="font-mono text-caption text-[var(--fg-subtle)]">
                        {provider.slug}
                      </div>
                    </td>
                    <td className="px-4 font-mono text-body-sm text-[var(--fg-muted)]">
                      {provider.kind}
                    </td>
                    <td className="px-4">
                      <StatusBadge
                        status={
                          provider.health_status === "ok"
                            ? "ok"
                            : provider.health_status === null
                              ? "pending"
                              : "failed"
                        }
                        label={provider.health_status === null ? "nunca testada" : undefined}
                      />
                      {provider.health_checked_at ? (
                        <span className="ml-1.5 text-caption text-[var(--fg-subtle)]">
                          {relativeTime(provider.health_checked_at)}
                        </span>
                      ) : null}
                    </td>
                    <td className="px-4 text-body-sm">
                      <span className="font-medium">{provider.enabled_model_count}</span>
                      <span className="text-[var(--fg-subtle)]"> de {provider.model_count}</span>
                    </td>
                    <td className="px-4 font-mono text-body-sm text-[var(--fg-muted)]">
                      {provider.credential_slug ?? (
                        <span className="font-sans text-warning-600">não configurada</span>
                      )}
                    </td>
                    <td className="px-4 text-center" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        aria-label={`${provider.enabled ? "Desabilitar" : "Habilitar"} ${provider.slug}`}
                        checked={provider.enabled}
                        onChange={(e) => {
                          if (e.target.checked) {
                            toggle.mutate({ slug: provider.slug, enabled: true });
                          } else {
                            // Desabilitar é ação de alto impacto: confirma mostrando quem quebra.
                            setDisabling(provider);
                          }
                        }}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <ProviderDrawer provider={current} onClose={() => setSelected(null)} />
      {disabling ? (
        <DisableDialog
          provider={disabling}
          pending={toggle.isPending}
          onCancel={() => setDisabling(null)}
          onConfirm={() => toggle.mutate({ slug: disabling.slug, enabled: false })}
        />
      ) : null}
    </AppShell>
  );
}
