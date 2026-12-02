import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Rotinas" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Rotinas"
      icon={entityIcons.routine}
      phase="F5"
      concept="Uma rotina une um alvo (agente ou workflow), um gatilho (cron, webhook ou evento interno) e uma política de execução com retry, timeout e controle de concorrência. É como o Hub trabalha sem ninguém pedir."
    />
  );
}
