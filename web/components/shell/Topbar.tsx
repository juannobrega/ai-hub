"use client";

import { useRouter } from "next/navigation";
import { LogOut, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { Principal } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { ThemeToggle } from "@/components/ui/ThemeToggle";

export function Topbar({ principal }: { principal: Principal }) {
  const router = useRouter();

  async function handleLogout() {
    await api.logout().catch(() => undefined);
    router.push("/login");
    router.refresh();
  }

  const initials = (principal.user?.display_name ?? "?")
    .split(" ")
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  return (
    <header className="flex h-[var(--spacing-topbar)] shrink-0 items-center gap-3 border-b bg-[var(--chrome)] px-3">
      <div className="flex w-[228px] items-center gap-2">
        <span
          aria-hidden
          className="grid h-6 w-6 place-items-center rounded-md bg-[var(--brand)] font-mono text-[10px] font-bold text-[var(--fg-on-solid)]"
        >
          AI
        </span>
        <span className="text-h2 font-semibold tracking-tight">AI Hub</span>
      </div>

      {/* Busca global — o ⌘K chega com o catálogo de agentes */}
      <button
        type="button"
        disabled
        title="Busca global — disponível com o catálogo de agentes"
        className="flex h-7 max-w-sm flex-1 items-center gap-2 rounded-md border border-[var(--border-strong)] bg-[var(--bg-inset)] px-2.5 text-body-sm text-[var(--fg-subtle)] disabled:cursor-not-allowed"
      >
        <Search size={13} aria-hidden />
        <span className="truncate">Buscar…</span>
        <kbd className="ml-auto rounded-sm border px-1 font-mono text-[10px]">⌘K</kbd>
      </button>

      <div className="ml-auto flex items-center gap-3">
        <ThemeToggle />
        <div className="flex items-center gap-2 border-l pl-3">
          <span
            aria-hidden
            className="grid h-6 w-6 place-items-center rounded-full bg-[var(--bg-subtle)] text-[10px] font-semibold text-[var(--fg-muted)]"
          >
            {initials}
          </span>
          <div className="hidden leading-tight sm:block">
            <div className="text-caption font-medium">
              {principal.user?.display_name ?? principal.kind}
            </div>
            <div className="font-mono text-[10px] text-[var(--fg-subtle)]">
              {principal.role}
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={handleLogout} aria-label="Sair">
            <LogOut size={14} />
          </Button>
        </div>
      </div>
    </header>
  );
}
