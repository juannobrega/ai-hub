"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { House, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { entityIcons } from "@/lib/entities";
import { cn } from "@/lib/cn";
import type { Role } from "@/lib/types";

interface Item {
  href: string;
  label: string;
  icon: typeof House;
  /** Papéis que veem o item; ausente = todos. */
  roles?: Role[];
}

interface Group {
  label: string | null;
  items: Item[];
}

const GROUPS: Group[] = [
  { label: null, items: [{ href: "/", label: "Início", icon: House }] },
  {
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
    label: "Operação",
    items: [{ href: "/execucoes", label: "Execuções", icon: entityIcons.run }],
  },
  {
    // A seção Admin só aparece para platform/admin (design system / doc 10).
    label: "Admin",
    items: [
      { href: "/admin/provedores", label: "Provedores", icon: entityIcons.provider },
      { href: "/admin/credenciais", label: "Credenciais", icon: entityIcons.credential },
      { href: "/admin/times", label: "Times", icon: entityIcons.team },
    ],
  },
];

const ADMIN_ROLES: Role[] = ["platform", "admin"];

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

  return (
    <nav
      aria-label="Navegação principal"
      className={cn(
        "flex shrink-0 flex-col border-r bg-[var(--bg-surface)]",
        "transition-[width] duration-[180ms] ease-[var(--ease-out-soft)]",
        collapsed ? "w-14" : "w-[var(--spacing-sidebar)]",
      )}
    >
      <div className="flex-1 overflow-y-auto py-2">
        {GROUPS.map((group) => {
          if (group.label === "Admin" && !ADMIN_ROLES.includes(role)) return null;
          return (
            <div key={group.label ?? "root"} className="mb-1">
              {group.label && !collapsed ? (
                <div className="px-3 pt-3 pb-1 text-caption font-semibold tracking-wide text-[var(--fg-subtle)] uppercase">
                  {group.label}
                </div>
              ) : null}
              <ul>
                {group.items.map(({ href, label, icon: Icon }) => {
                  const active = pathname === href || pathname.startsWith(`${href}/`);
                  return (
                    <li key={href}>
                      <Link
                        href={href}
                        aria-current={active ? "page" : undefined}
                        title={collapsed ? label : undefined}
                        className={cn(
                          "mx-1 flex h-8 items-center gap-2.5 rounded-md px-2 text-body",
                          "transition-colors duration-[120ms]",
                          active
                            ? "bg-[var(--bg-selected)] font-medium text-[var(--brand)]"
                            : "text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]",
                        )}
                      >
                        <Icon size={16} aria-hidden className="shrink-0" />
                        {!collapsed && <span className="truncate">{label}</span>}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </div>

      <button
        type="button"
        onClick={onToggle}
        aria-label={collapsed ? "Expandir navegação" : "Recolher navegação"}
        className="flex h-9 items-center gap-2.5 border-t px-3 text-caption text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]"
      >
        {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        {!collapsed && <span>Recolher</span>}
      </button>
    </nav>
  );
}
