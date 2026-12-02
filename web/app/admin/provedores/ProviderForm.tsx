"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, Info } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import type { ProviderKind } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";

interface KindSpec {
  value: ProviderKind;
  label: string;
  hint: string;
  slug: string;
  name: string;
  baseUrl: string | null;
  baseUrlRequired: boolean;
  keyHint: string;
}

/** As três opções que a interface oferece. "custom" é qualquer endpoint
 *  compatível com OpenAI — é onde se configura tudo à mão. */
const KINDS: KindSpec[] = [
  {
    value: "anthropic",
    label: "Anthropic",
    hint: "API nativa. Suporta cache de prompt, que reduz custo em instruções longas.",
    slug: "anthropic",
    name: "Anthropic",
    baseUrl: null,
    baseUrlRequired: false,
    keyHint: "Começa com sk-ant-",
  },
  {
    value: "openrouter",
    label: "OpenRouter",
    hint: "Centenas de modelos de terceiros por uma única chave. Catálogo público.",
    slug: "openrouter",
    name: "OpenRouter",
    baseUrl: null,
    baseUrlRequired: false,
    keyHint: "Começa com sk-or-",
  },
  {
    value: "custom",
    label: "Custom",
    hint: "Qualquer endpoint compatível com OpenAI — vLLM, Ollama, gateway interno.",
    slug: "",
    name: "",
    baseUrl: "",
    baseUrlRequired: true,
    keyHint: "A chave que o seu endpoint espera",
  },
];

export function ProviderForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<ProviderKind>("anthropic");
  const [slug, setSlug] = useState("anthropic");
  const [displayName, setDisplayName] = useState("Anthropic");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [priority, setPriority] = useState(100);

  const spec = KINDS.find((k) => k.value === kind) ?? KINDS[0]!;

  const mutation = useMutation({
    mutationFn: () =>
      api.createProvider({
        slug,
        kind,
        display_name: displayName,
        base_url: baseUrl || null,
        api_key: apiKey || null,
        priority,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["providers"] });
      await queryClient.invalidateQueries({ queryKey: ["credentials"] });
      onDone();
    },
  });

  function pickKind(next: ProviderKind) {
    const preset = KINDS.find((k) => k.value === next);
    setKind(next);
    if (preset && preset.slug) {
      setSlug(preset.slug);
      setDisplayName(preset.name);
      setBaseUrl(preset.baseUrl ?? "");
    } else {
      setSlug("");
      setDisplayName("");
      setBaseUrl("");
    }
  }

  const problem = mutation.error instanceof ApiError ? mutation.error.problem : null;
  const fieldError = (field: string) =>
    problem?.errors?.find((e) => e.field === field)?.message ?? null;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
      className="rounded-lg border bg-[var(--bg-surface)]"
    >
      <header className="border-b px-4 py-2.5">
        <h2 className="text-h2 font-semibold">Novo provedor</h2>
        <p className="mt-0.5 text-caption text-[var(--fg-subtle)]">
          Fica disponível para todos os agentes do workspace. Tudo é configurado aqui —
          nenhuma variável de ambiente é necessária.
        </p>
      </header>

      <div className="space-y-4 p-4">
        <Field label="Provedor" htmlFor="prov-kind" required hint={spec.hint}>
          <Select
            id="prov-kind"
            value={kind}
            onChange={(e) => pickKind(e.target.value as ProviderKind)}
          >
            {KINDS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Identificador"
            htmlFor="prov-slug"
            required
            error={fieldError("slug")}
            hint="Usado em URLs e na API. Minúsculas e hífens."
          >
            <Input
              id="prov-slug"
              mono
              required
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              placeholder="meu-gateway"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              invalid={Boolean(fieldError("slug"))}
            />
          </Field>

          <Field label="Nome" htmlFor="prov-name" required>
            <Input
              id="prov-name"
              required
              placeholder="Gateway interno"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </Field>
        </div>

        <Field
          label="URL base"
          htmlFor="prov-url"
          required={spec.baseUrlRequired}
          error={fieldError("base_url")}
          hint={
            spec.baseUrlRequired
              ? "Endpoint compatível com OpenAI, incluindo /v1."
              : "Deixe vazio para usar o endereço padrão do provedor."
          }
        >
          <Input
            id="prov-url"
            mono
            required={spec.baseUrlRequired}
            placeholder={spec.baseUrlRequired ? "https://llm.interno/v1" : "padrão do provedor"}
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
        </Field>

        <Field
          label="Chave de API"
          htmlFor="prov-key"
          hint={
            <span className="flex items-start gap-1">
              <Info size={12} className="mt-0.5 shrink-0" aria-hidden />
              <span>
                {spec.keyHint}. É cifrada antes de ser gravada e nunca mais exibida —
                a tela passa a mostrar só os últimos caracteres.
              </span>
            </span>
          }
        >
          <div className="flex gap-1.5">
            <Input
              id="prov-key"
              mono
              type={showKey ? "text" : "password"}
              autoComplete="off"
              placeholder="cole a chave aqui"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
            <Button
              type="button"
              variant="secondary"
              onClick={() => setShowKey((v) => !v)}
              aria-label={showKey ? "Ocultar chave" : "Mostrar chave"}
              icon={showKey ? <EyeOff size={14} /> : <Eye size={14} />}
            />
          </div>
        </Field>

        <Field
          label="Prioridade"
          htmlFor="prov-priority"
          hint="Ordem de tentativa entre provedores: menor número é tentado primeiro."
        >
          <Input
            id="prov-priority"
            type="number"
            min={1}
            max={9999}
            className="max-w-28"
            value={priority}
            onChange={(e) => setPriority(Number(e.target.value))}
          />
        </Field>

        {problem && !problem.errors?.length ? (
          <p
            role="alert"
            className="rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
          >
            {problem.detail}
          </p>
        ) : null}
      </div>

      <footer className="flex gap-2 border-t px-4 py-3">
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          Registrar provedor
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancelar
        </Button>
      </footer>
    </form>
  );
}
