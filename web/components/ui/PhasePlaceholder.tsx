import type { LucideIcon } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { PageHeader } from "@/components/shell/PageHeader";
import { EmptyState } from "./EmptyState";

/**
 * Página de catálogo cuja entidade ainda não existe. Diz o que a entidade É
 * (o conceito) e em que fase chega — em vez de uma tela vazia sem explicação.
 */
export function PhasePlaceholder({
  title,
  icon,
  concept,
  phase,
}: {
  title: string;
  icon: LucideIcon;
  concept: string;
  phase: string;
}) {
  return (
    <AppShell>
      <PageHeader title={title} />
      <EmptyState
        icon={icon}
        title={`${title} chegam na fase ${phase}`}
        description={concept}
      />
    </AppShell>
  );
}
