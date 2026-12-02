"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronDown, House, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { entityIcons } from "@/lib/entities";
import { cn } from "@/lib/cn";
import type { Role } from "@/lib/types";

interface Item {
  href: string;
  label: string;
  icon: typeof House;
}

interface Group {
  id: string;
  label: string | null;
  items: Item[];
  roles?: Role[];
}

const GROUPS: Group[] = [
  { id: "home", label: null, items: [{ href: "/", label: "Início", icon: House }] },
  {
    id: "catalogo",
    label: "Catálogo",
    items: [
      { href: "/catalogo/agentes", label: "Agentes", icon: entityIcons.agent },
      { href: "/catalogo/bases", label: "Bases", icon: entityIcons.knowledgeBase },
      { href: "/catalogo/ferramentas", label: "Ferramentas", icon: entityIcons.tool },
      { href: "/catalogo/workflows", label: "Workflows", icon: entityIcons.workflow },
      { href: "/catalogo/rotinas", label: "Rotinas", icon: entityIcons.routine },
    ],
  },
  {
    id: "operacao",
    label: "Operação",
    items: [{ href: "/execucoes", label: "Execuções", icon: entityIcons.run }],
  },
  {
    id: "admin",
    label: "Configurações",
    roles: ["platform", "admin"],
    items: [
      { href: "/admin/provedores", label: "Provedores", icon: entityIcons.provider },
      { href: "/admin/credenciais", label: "Credenciais", icon: entityIcons.credential },
      { href: "/admin/times", label: "Times", icon: entityIcons.team },
    ],
  },
];

const COLLAPSED_GROUPS_KEY = "ai-hub:nav-collapsed-groups";

export function Sidebar({
  role,
  collapsed,
  onToggle,
}: {
  role: Role;
  collapsed: boolean;
  onToggle: () => void;
}) {
  const pathname = usePathname();
  const [closed, setClosed] = useState<Set<string>>(new Set());

  useEffect(() => {
    try {
      const raw = localStorage.getItem(COLLAPSED_GROUPS_KEY);
      if (raw) setClosed(new Set(JSON.parse(raw) as string[]));
    } catch {
      /* navegador sem storage: tudo aberto */
    }
  }, []);

  function toggleGroup(id: string) {
    setClosed((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      try {
        localStorage.setItem(COLLAPSED_GROUPS_KEY, JSON.stringify([...next]));
      } catch {
        /* preferência não persistida */
      }
      return next;
    });
  }

  const visible = GROUPS.filter((g) => !g.roles || g.roles.includes(role));

  return (
    <nav
      aria-label="Navegação principal"
      className={cn(
        "flex shrink-0 flex-col border-r bg-[var(--chrome)]",
        "transition-[width] duration-[180ms] ease-[var(--ease-out-soft)]",
        collapsed ? "w-[52px]" : "w-[var(--spacing-sidebar)]",
      )}
    >
      <div className="flex-1 overflow-y-auto py-1.5">
        {visible.map((group) => {
          // Recolhida, a lateral vira só ícones: cabeçalho de grupo não cabe,
          // e esconder os itens deixaria a navegação inutilizável.
          const isClosed = !collapsed && closed.has(group.id);
          const hasActive = group.items.some(
            (i) => pathname === i.href || pathname.startsWith(`${i.href}/`),
          );

          return (
            <div key={group.id} className="mb-0.5">
              {group.label && !collapsed ? (
                <button
                  type="button"
                  onClick={() => toggleGroup(group.id)}
                  aria-expanded={!isClosed}
                  className={cn(
                    "group mx-1 mt-2 flex h-6 w-[calc(100%-8px)] items-center gap-1 rounded-sm px-1.5",
                    "text-caption font-semibold tracking-wide uppercase",
                    "text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg-muted)]",
                  )}
                >
                  <ChevronDown
                    size={12}
                    aria-hidden
                    className={cn(
                      "transition-transform duration-[120ms]",
                      isClosed && "-rotate-90",
                    )}
                  />
                  <span className="truncate">{group.label}</span>
                  {isClosed && hasActive ? (
                    <span
                      aria-label="contém a página atual"
                      className="ml-auto h-1.5 w-1.5 rounded-full bg-[var(--brand)]"
                    />
                  ) : null}
                </button>
              ) : null}

              {isClosed ? null : (
                <ul className="mt-0.5">
                  {group.items.map(({ href, label, icon: Icon }) => {
                    const active = pathname === href || pathname.startsWith(`${href}/`);
                    return (
                      <li key={href}>
                        <Link
                          href={href}
                          aria-current={active ? "page" : undefined}
                          title={collapsed ? label : undefined}
                          className={cn(
                            "relative mx-1 flex h-8 items-center gap-2.5 rounded-md px-2 text-body",
                            "transition-colors duration-[120ms]",
                            collapsed && "justify-center px-0",
                            active
                              ? "bg-[var(--bg-selected)] font-medium text-[var(--brand)]"
                              : "text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]",
                          )}
                        >
                          {active ? (
                            <span
                              aria-hidden
                              className="absolute top-1.5 bottom-1.5 -left-1 w-0.5 rounded-r bg-[var(--brand)]"
                            />
                          ) : null}
                          <Icon size={16} aria-hidden className="shrink-0" />
                          {!collapsed && <span className="truncate">{label}</span>}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          );
        })}
      </div>

      <button
        type="button"
        onClick={onToggle}
        aria-label={collapsed ? "Expandir navegação" : "Recolher navegação"}
        className={cn(
          "flex h-9 items-center gap-2.5 border-t px-3 text-caption",
          "text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]",
          collapsed && "justify-center px-0",
        )}
      >
        {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        {!collapsed && <span>Recolher</span>}
      </button>
    </nav>
  );
}
