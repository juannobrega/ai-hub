"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Plus, Save, Wrench } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { compactNumber, pricePerMtok } from "@/lib/format";
import type { Model, Provider } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Mono } from "@/components/ui/Card";
import { Input, Select } from "@/components/ui/Field";
import { OrderedList } from "@/components/ui/OrderedList";
import { TableSkeleton } from "@/components/ui/Skeleton";

/**
 * Editor da cadeia de fallback do provedor.
 *
 * A ordem da lista É a ordem de tentativa: o primeiro é chamado, e cada
 * seguinte só entra se o anterior falhar. Esgotados os modelos daqui, a
 * execução passa ao próximo provedor por prioridade.
 */
export function ChainTab({ provider }: { provider: Provider }) {
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [chain, setChain] = useState<Model[]>([]);
  const [dirty, setDirty] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["models", provider.slug, "todos"],
    queryFn: () => api.models({ provider: provider.slug, limit: 500 }),
  });

  const all = useMemo(() => data?.data ?? [], [data]);

  useEffect(() => {
    const atual = all
      .filter((m) => m.fallback_order !== null)
      .sort((a, b) => (a.fallback_order ?? 0) - (b.fallback_order ?? 0));
    setChain(atual);
    setDirty(false);
  }, [all]);

  const save = useMutation({
    mutationFn: () => api.setFallbackChain(provider.slug, chain.map((m) => m.id)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["models"] });
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      await queryClient.invalidateQueries({ queryKey: ["chain"] });
      setDirty(false);
    },
  });

  const naCadeia = new Set(chain.map((m) => m.id));
  const disponiveis = all
    .filter((m) => !naCadeia.has(m.id))
    .filter((m) => !query || m.model_ref.toLowerCase().includes(query.toLowerCase()))
    .slice(0, 40);

  function add(model: Model) {
    setChain((prev) => [...prev, model]);
    setDirty(true);
  }

  if (isLoading) return <TableSkeleton rows={4} cols={3} />;

  return (
    <div className="space-y-5">
      <div>
        <div className="mb-2 flex items-center justify-between gap-3">
          <div>
            <h3 className="text-h3 font-semibold">Ordem de chamada</h3>
            <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">
              O primeiro é chamado; cada seguinte só entra se o anterior falhar.
              Esgotada a lista, a execução passa ao próximo provedor por prioridade.
            </p>
          </div>
          <Button
            variant={dirty ? "primary" : "secondary"}
            size="sm"
            icon={<Save size={14} />}
            disabled={!dirty}
            loading={save.isPending}
            onClick={() => save.mutate()}
          >
            {dirty ? "Salvar cadeia" : "Salva"}
          </Button>
        </div>

        <OrderedList
          items={chain}
          onReorder={(next) => {
            setChain(next);
            setDirty(true);
          }}
          onRemove={(item) => {
            setChain((prev) => prev.filter((m) => m.id !== item.id));
            setDirty(true);
          }}
          emptyLabel={
            <>
              Nenhum modelo na cadeia. Adicione pelo menos um abaixo — sem cadeia, este
              provedor não participa do fallback automático.
            </>
          }
          renderItem={(model, index) => (
            <div className="flex min-w-0 items-center gap-2">
              <div className="min-w-0 flex-1">
                <Mono className="block truncate">{model.model_ref}</Mono>
                <div className="flex items-center gap-2 text-caption text-[var(--fg-subtle)]">
                  <span>{compactNumber(model.context_window)} ctx</span>
                  <span>·</span>
                  <span>
                    {pricePerMtok(model.price_in_per_mtok)} /{" "}
                    {pricePerMtok(model.price_out_per_mtok)} por Mtok
                  </span>
                  {model.supports_tools ? (
                    <Wrench size={11} aria-label="suporta ferramentas" />
                  ) : null}
                  {model.supports_vision ? (
                    <Eye size={11} aria-label="suporta visão" />
                  ) : null}
                </div>
              </div>
              {index === 0 ? (
                <span className="shrink-0 rounded-sm bg-brand-50 px-1.5 py-0.5 text-caption font-medium text-brand-700 dark:bg-brand-500/10 dark:text-brand-300">
                  primeiro
                </span>
              ) : null}
            </div>
          )}
        />

        {save.error ? (
          <p
            role="alert"
            className="mt-2 rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
          >
            {save.error instanceof ApiError ? save.error.problem.detail : "Falha ao salvar."}
          </p>
        ) : null}
      </div>

      <div>
        <h3 className="mb-2 text-h3 font-semibold">Adicionar modelo</h3>
        {all.length === 0 ? (
          <p className="rounded-md border border-dashed px-4 py-6 text-center text-body-sm text-[var(--fg-subtle)]">
            Nenhum modelo no catálogo. Sincronize na aba Modelos primeiro.
          </p>
        ) : (
          <>
            <Input
              aria-label="Buscar modelo para adicionar"
              placeholder="Buscar modelo…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="mb-2"
            />
            <div className="max-h-64 overflow-y-auto rounded-md border">
              {disponiveis.length === 0 ? (
                <p className="px-3 py-4 text-center text-body-sm text-[var(--fg-subtle)]">
                  Nenhum modelo disponível para esta busca.
                </p>
              ) : (
                <ul className="divide-y">
                  {disponiveis.map((model) => (
                    <li key={model.id}>
                      <button
                        type="button"
                        onClick={() => add(model)}
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-[var(--bg-hover)]"
                      >
                        <Plus size={13} className="shrink-0 text-[var(--fg-subtle)]" aria-hidden />
                        <Mono className="min-w-0 flex-1 truncate">{model.model_ref}</Mono>
                        <span className="shrink-0 font-mono text-caption text-[var(--fg-subtle)]">
                          {pricePerMtok(model.price_in_per_mtok)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/** Prioridade do provedor: posição dele na ordem entre provedores. */
export function PriorityControl({ provider }: { provider: Provider }) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: (priority: number) => api.updateProvider(provider.slug, { priority }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      await queryClient.invalidateQueries({ queryKey: ["chain"] });
    },
  });

  return (
    <Select
      aria-label="Prioridade do provedor"
      value={String(provider.priority)}
      onChange={(e) => mutation.mutate(Number(e.target.value))}
      className="max-w-44"
    >
      {[10, 20, 30, 50, 100, 200].map((value) => (
        <option key={value} value={value}>
          {value}
          {value === 10 ? " — tentado primeiro" : value === 200 ? " — por último" : ""}
        </option>
      ))}
    </Select>
  );
}
