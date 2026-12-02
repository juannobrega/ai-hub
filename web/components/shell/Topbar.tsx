"use client";

import { useRouter } from "next/navigation";
import { LogOut, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { Principal } from "@/lib/types";
import { Button } from "@/components/ui/Button";

export function Topbar({ principal }: { principal: Principal }) {
  const router = useRouter();

  async function handleLogout() {
    await api.logout().catch(() => undefined);
    router.push("/login");
    router.refresh();
  }

  return (
    <header className="flex h-[var(--spacing-topbar)] shrink-0 items-center gap-3 border-b bg-[var(--bg-surface)] px-3">
      <div className="flex items-center gap-2 font-semibold">
        <span
          aria-hidden
          className="grid h-6 w-6 place-items-center rounded-md bg-[var(--brand)] text-[11px] font-bold text-[var(--fg-on-solid)]"
        >
          AI
        </span>
        <span className="text-h2">AI Hub</span>
      </div>

      {/* Busca global — o ⌘K chega com o catálogo, em F1 */}
      <button
        type="button"
        disabled
        title="Busca global — disponível com o catálogo (F1)"
        className="flex h-8 max-w-md flex-1 items-center gap-2 rounded-md border bg-[var(--bg-subtle)] px-2.5 text-body-sm text-[var(--fg-subtle)] disabled:cursor-not-allowed"
      >
        <Search size={14} aria-hidden />
        <span>Buscar agentes, bases, ferramentas…</span>
        <kbd className="ml-auto rounded border bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px]">
          ⌘K
        </kbd>
      </button>

      <div className="ml-auto flex items-center gap-3">
        <div className="hidden text-right sm:block">
          <div className="text-body-sm font-medium">
            {principal.user?.display_name ?? principal.kind}
          </div>
          <div className="text-caption text-[var(--fg-subtle)]">{principal.role}</div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={handleLogout}
          icon={<LogOut size={14} />}
          aria-label="Sair"
        >
          Sair
        </Button>
      </div>
    </header>
  );
}
