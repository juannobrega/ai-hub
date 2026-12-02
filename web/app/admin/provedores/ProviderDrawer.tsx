"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, RefreshCw, Star, Wifi, Wrench } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { absoluteTime, compactNumber, pricePerMtok } from "@/lib/format";
import type { Provider } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Chip, Mono } from "@/components/ui/Card";
import { ErrorState } from "@/components/ui/ErrorState";
import { Drawer } from "@/components/ui/Drawer";
import { Field, Input, Switch } from "@/components/ui/Field";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { TableSkeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { ChainTab, PriorityControl } from "./ChainTab";

type Tab = "conexao" | "cadeia" | "modelos";

function ConnectionTab({ provider }: { provider: Provider }) {
  const queryClient = useQueryClient();
  const [newKey, setNewKey] = useState("");
  const [showKey, setShowKey] = useState(false);

  const health = useMutation({
    mutationFn: () => api.providerHealthCheck(provider.slug),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["providers"] }),
  });

  const update = useMutation({
    mutationFn: (payload: Parameters<typeof api.updateProvider>[1]) =>
      api.updateProvider(provider.slug, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      await queryClient.invalidateQueries({ queryKey: ["credentials"] });
      setNewKey("");
    },
  });

  return (
    <div className="space-y-5">
      <dl className="space-y-2.5 text-body">
        <div className="grid grid-cols-[110px_1fr] gap-3">
          <dt className="text-[var(--fg-subtle)]">Tipo</dt>
          <dd>
            <Mono>{provider.kind}</Mono>
          </dd>
        </div>
        <div className="grid grid-cols-[110px_1fr] gap-3">
          <dt className="text-[var(--fg-subtle)]">URL base</dt>
          <dd className="min-w-0">
            {provider.base_url ? (
              <Mono>{provider.base_url}</Mono>
            ) : (
              <span className="text-[var(--fg-subtle)]">padrão do provedor</span>
            )}
          </dd>
        </div>
        <div className="grid grid-cols-[110px_1fr] gap-3">
          <dt className="text-[var(--fg-subtle)]">Capacidades</dt>
          <dd className="flex flex-wrap gap-1.5">
            {Object.entries(provider.capabilities).map(([name, on]) => (
              <Chip key={name} tone={on ? "neutral" : "muted"}>
                {name}
              </Chip>
            ))}
          </dd>
        </div>
        <div className="grid grid-cols-[110px_1fr] items-center gap-3">
          <dt className="text-[var(--fg-subtle)]">Prioridade</dt>
          <dd>
            <PriorityControl provider={provider} />
          </dd>
        </div>
        <div className="grid grid-cols-[110px_1fr] items-center gap-3">
          <dt className="text-[var(--fg-subtle)]">Ativo</dt>
          <dd>
            <Switch
              checked={provider.enabled}
              label={`${provider.enabled ? "Desabilitar" : "Habilitar"} ${provider.slug}`}
              onChange={(enabled) => update.mutate({ enabled })}
            />
          </dd>
        </div>
      </dl>

      <div className="rounded-md border bg-[var(--bg-inset)] p-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-h3 font-semibold">Chave de API</h3>
          {provider.credential_hint ? (
            <Mono className="text-[var(--fg-muted)]">{provider.credential_hint}</Mono>
          ) : (
            <span className="text-caption text-warning-600">não configurada</span>
          )}
        </div>
        <p className="mt-1 text-caption text-[var(--fg-subtle)]">
          {provider.credential_backend === "db"
            ? "Guardada cifrada no banco. O valor não é exibido nem devolvido pela API."
            : provider.credential_backend
              ? `Lida de ${provider.credential_backend}: ${provider.credential_slug}.`
              : "Nenhuma credencial vinculada — o provedor não consegue executar."}
        </p>

        <div className="mt-3 flex gap-1.5">
          <Input
            mono
            type={showKey ? "text" : "password"}
            autoComplete="off"
            aria-label="Nova chave de API"
            placeholder={provider.credential_hint ? "colar nova chave para rotacionar" : "colar chave"}
            value={newKey}
            onChange={(e) => setNewKey(e.target.value)}
          />
          <Button
            type="button"
            variant="secondary"
            onClick={() => setShowKey((v) => !v)}
            aria-label={showKey ? "Ocultar" : "Mostrar"}
            icon={showKey ? <EyeOff size={14} /> : <Eye size={14} />}
          />
          <Button
            variant="primary"
            disabled={!newKey}
            loading={update.isPending}
            onClick={() => update.mutate({ api_key: newKey })}
          >
            {provider.credential_hint ? "Rotacionar" : "Salvar"}
          </Button>
        </div>
      </div>

      <div className="rounded-md border p-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h3 className="text-h3 font-semibold">Conexão</h3>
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
            </div>
            {provider.health_detail ? (
              <p className="mt-1 font-mono text-caption break-words text-[var(--fg-muted)]">
                {provider.health_detail}
              </p>
            ) : null}
            {provider.health_checked_at ? (
              <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">
                {absoluteTime(provider.health_checked_at)}
              </p>
            ) : null}
          </div>
          <Button
            icon={<Wifi size={14} />}
            loading={health.isPending}
            onClick={() => health.mutate()}
          >
            Testar
          </Button>
        </div>
      </div>

      {update.error ? (
        <p role="alert" className="text-body-sm text-danger-600">
          {update.error instanceof ApiError
            ? update.error.problem.detail
            : "Falha ao atualizar o provedor."}
        </p>
      ) : null}
    </div>
  );
}


function ModelsTab({ provider }: { provider: Provider }) {
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [onlyEnabled, setOnlyEnabled] = useState(false);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["models", provider.slug, query, onlyEnabled],
    queryFn: () =>
      api.models({
        provider: provider.slug,
        q: query || undefined,
        enabled: onlyEnabled ? true : undefined,
        limit: 300,
      }),
  });

  const sync = useMutation({
    mutationFn: () => api.providerSyncModels(provider.slug),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["models"] });
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.updateModel(id, { enabled }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["models"] });
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });

  const setDefault = useMutation({
    mutationFn: (id: string) => api.updateModel(id, { is_default: true }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["models"] }),
  });

  const models = data?.data ?? [];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label="Buscar modelos"
          placeholder="Buscar modelo…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="h-8 min-w-[180px] flex-1 rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
        />
        <label className="flex items-center gap-1.5 text-body-sm">
          <input
            type="checkbox"
            checked={onlyEnabled}
            onChange={(e) => setOnlyEnabled(e.target.checked)}
          />
          só habilitados
        </label>
        <Button icon={<RefreshCw size={14} />} loading={sync.isPending} onClick={() => sync.mutate()}>
          Sincronizar
        </Button>
      </div>

      {sync.data ? (
        <p className="rounded-md bg-progress-50 px-2.5 py-2 text-body-sm text-progress-700 dark:bg-progress-500/10 dark:text-progress-500">
          {sync.data.created} novo(s), {sync.data.updated} atualizado(s) de{" "}
          {sync.data.total_in_catalog}. {sync.data.detail}
        </p>
      ) : null}
      {sync.error ? (
        <p role="alert" className="rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500">
          {sync.error instanceof ApiError ? sync.error.problem.detail : "Falha ao sincronizar."}
        </p>
      ) : null}
      {toggle.error ? (
        <p role="alert" className="rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500">
          {toggle.error instanceof ApiError ? toggle.error.problem.detail : "Falha ao alterar."}
        </p>
      ) : null}

      <div className="overflow-hidden rounded-md border">
        {isLoading ? (
          <TableSkeleton rows={5} cols={4} />
        ) : error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : models.length === 0 ? (
          <p className="px-4 py-8 text-center text-body text-[var(--fg-muted)]">
            {query
              ? "Nenhum modelo para esta busca."
              : "Nenhum modelo no catálogo. Use Sincronizar para buscá-los no provedor — eles entram desabilitados, para revisão."}
          </p>
        ) : (
          <table className="w-full text-left">
            <thead className="border-b bg-[var(--bg-subtle)]">
              <tr className="text-caption text-[var(--fg-muted)]">
                <th scope="col" className="px-3 py-2 font-semibold">Modelo</th>
                <th scope="col" className="px-2 py-2 font-semibold">Ctx</th>
                <th scope="col" className="px-2 py-2 font-semibold">Cap.</th>
                <th scope="col" className="px-2 py-2 text-right font-semibold">$ in</th>
                <th scope="col" className="px-2 py-2 text-right font-semibold">$ out</th>
                <th scope="col" className="px-2 py-2 text-center font-semibold">Hab.</th>
                <th scope="col" className="px-2 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {models.map((model) => (
                <tr key={model.id} className="h-[var(--spacing-row-compact)] hover:bg-[var(--bg-hover)]">
                  <td className="max-w-[220px] px-3">
                    <div className="truncate font-mono text-body-sm" title={model.model_ref}>
                      {model.model_ref}
                    </div>
                  </td>
                  <td className="px-2 text-body-sm text-[var(--fg-muted)]">
                    {compactNumber(model.context_window)}
                  </td>
                  <td className="px-2 text-body-sm">
                    <span className="flex gap-1 text-[var(--fg-subtle)]">
                      {model.supports_tools ? (
                        <span title="suporta ferramentas" aria-label="suporta ferramentas">
                          <Wrench size={12} aria-hidden />
                        </span>
                      ) : null}
                      {model.supports_vision ? (
                        <span title="suporta visão" aria-label="suporta visão">
                          <Eye size={12} aria-hidden />
                        </span>
                      ) : null}
                    </span>
                  </td>
                  <td className="px-2 text-right font-mono text-caption">
                    {pricePerMtok(model.price_in_per_mtok)}
                  </td>
                  <td className="px-2 text-right font-mono text-caption">
                    {pricePerMtok(model.price_out_per_mtok)}
                  </td>
                  <td className="px-2 text-center">
                    <input
                      type="checkbox"
                      aria-label={`Habilitar ${model.model_ref}`}
                      checked={model.enabled}
                      onChange={(e) => toggle.mutate({ id: model.id, enabled: e.target.checked })}
                    />
                  </td>
                  <td className="px-2 text-right">
                    {model.enabled ? (
                      <button
                        type="button"
                        aria-label={`Tornar ${model.model_ref} o padrão`}
                        title={model.is_default ? "Padrão do workspace" : "Tornar padrão"}
                        onClick={() => setDefault.mutate(model.id)}
                        className={
                          model.is_default
                            ? "text-warning-600"
                            : "text-[var(--fg-subtle)] hover:text-[var(--fg)]"
                        }
                      >
                        <Star size={14} fill={model.is_default ? "currentColor" : "none"} />
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <p className="text-caption text-[var(--fg-subtle)]">
        Preço em US$ por milhão de tokens. <strong>—</strong> significa preço não
        configurado, não gratuito.
      </p>
    </div>
  );
}

export function ProviderDrawer({
  provider,
  onClose,
}: {
  provider: Provider | null;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>("conexao");

  return (
    <Drawer
      open={provider !== null}
      onClose={onClose}
      title={provider?.display_name ?? ""}
      subtitle={
        provider ? (
          <span className="font-mono">
            {provider.slug} · prioridade {provider.priority} · {provider.chain_length} na
            cadeia · {provider.enabled_model_count}/{provider.model_count} habilitados
          </span>
        ) : null
      }
    >
      {provider ? (
        <div className="space-y-4">
          <Tabs
            value={tab}
            onChange={setTab}
            items={[
              { value: "conexao", label: "Conexão" },
              { value: "cadeia", label: "Cadeia", count: provider.chain_length },
              { value: "modelos", label: "Catálogo", count: provider.model_count },
            ]}
          />
          {tab === "conexao" ? <ConnectionTab provider={provider} /> : null}
          {tab === "cadeia" ? <ChainTab provider={provider} /> : null}
          {tab === "modelos" ? <ModelsTab provider={provider} /> : null}
        </div>
      ) : null}
    </Drawer>
  );
}
