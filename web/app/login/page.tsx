"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, api } from "@/lib/api";
import { Button } from "@/components/ui/Button";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.login(email, password);
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.problem.detail : "Não foi possível entrar.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <span
            aria-hidden
            className="grid h-8 w-8 place-items-center rounded-md bg-[var(--brand)] text-xs font-bold text-[var(--fg-on-solid)]"
          >
            AI
          </span>
          <h1 className="text-h1 font-semibold">AI Hub</h1>
        </div>

        <form
          onSubmit={handleSubmit}
          className="rounded-lg border bg-[var(--bg-surface)] p-5 shadow-sm"
          noValidate
        >
          <h2 className="text-h2 font-semibold">Entrar</h2>
          <p className="mt-1 text-body-sm text-[var(--fg-muted)]">
            Login local. A autenticação corporativa (OIDC) entra quando o provedor de
            identidade for definido.
          </p>

          <div className="mt-5 space-y-3">
            <div>
              <label htmlFor="email" className="mb-1 block text-h3 font-medium">
                E-mail
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-h3 font-medium">
                Senha
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-8 w-full rounded-md border bg-[var(--bg-surface)] px-2.5 text-body"
              />
            </div>
          </div>

          {error ? (
            <p
              role="alert"
              className="mt-3 rounded-md bg-danger-50 px-2.5 py-2 text-body-sm text-danger-700 dark:bg-danger-500/10 dark:text-danger-500"
            >
              {error}
            </p>
          ) : null}

          <Button type="submit" variant="primary" size="lg" loading={loading} className="mt-5 w-full">
            Entrar
          </Button>
        </form>

        <p className="mt-4 text-center text-caption text-[var(--fg-subtle)]">
          Primeiro acesso? Rode{" "}
          <code className="font-mono">docker compose exec api ai-hub seed</code>
        </p>
      </div>
    </div>
  );
}
